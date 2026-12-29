"""Global ETFs on the US clock. All calculations end at the signal close."""

import numpy as np
import pandas as pd

REGIONS = {
    "europe": ["EWG", "EWP", "EWL", "EWU"],
    "asia": ["EWT", "EWY", "EWS", "FXI"],
    "latam": ["EWZ", "EWW"],
}
COUNTRY = [t for names in REGIONS.values() for t in names]
EXTRA = COUNTRY + ["IEF"]
RISK = ["SMH", "QQQ"]
FAMILIES = ("residual", "resilience", "transmission", "dislocation")
FIRST = pd.Timestamp("2016-12-28")


def innovations(r, x):
    """One-step deviations from a prior 126-session two-factor fit.

    Retain mean drift. Fit slopes using only past centered observations.
    """
    a, b = x

    def cov(y, z):
        return ((y * z).rolling(126).mean() - y.rolling(126).mean() * z.rolling(126).mean()).shift(
            1
        )

    aa, bb, ab = cov(a, a), cov(b, b), cov(a, b)
    den = aa * bb - ab * ab
    out = {}
    for s, v in r.items():
        av, bv = cov(a, v), cov(b, v)
        out[s] = v - a * (bb * av - ab * bv) / den - b * (aa * bv - ab * av) / den
    return pd.DataFrame(out)


def strength(r, n):
    return r.rolling(n).mean() / r.rolling(n).std() * np.sqrt(n)


def features(p, n):
    changes = p.pct_change(fill_method=None)
    r = changes[COUNTRY]
    us = changes[RISK].mean(axis=1)
    usd = changes.UUP
    shock = changes.XLE - us
    peer = pd.DataFrame({t: r[region].mean(axis=1) for region in REGIONS.values() for t in region})
    # Compare with the other two regions on a balanced regional basis.
    together = sum(r[cols].mean(axis=1) for cols in REGIONS.values())
    foreign = peer.rsub(together, axis="index") / 2
    local = innovations(r, (r.mean(axis=1), usd))
    relative = r - peer
    vol = r.rolling(63).std().shift(1)
    residual = strength(local, n)
    resilience = strength(r.sub(us, axis=0).where(us < 0, 0.0, axis=0), n)
    # Estimate cross-session catch-up with a full extra session of delay
    # between the observed shock and the return used as its consequence.
    impulse = foreign / foreign.rolling(63).std().shift(1)
    link = impulse.shift(2).rolling(n).corr(local)
    transmission = link * impulse.clip(-3, 3) * np.sqrt(n)
    event = (usd > usd.rolling(63).std().shift(1)) | (shock < -shock.rolling(63).std().shift(1))
    dislocation = strength((relative / vol).where(event, 0.0, axis=0), n)
    # Medium duration competes only for part of the existing long Treasury weight.
    rates = strength(changes.IEF - changes.TLT, n)
    bond = 0.5 * (rates / 2).clip(0, 1).rolling(5).mean()
    return dict(zip(FAMILIES, [residual, resilience, transmission, dislocation], strict=True)), bond


def allocate(p, volume, score, omit=None):
    valid = (p[COUNTRY] > p[COUNTRY].shift(63)) & (
        (p[COUNTRY] * volume).rolling(21).median() >= 2e6
    )
    # Each region receives one third of the maximum allocation. Retain less
    # when conviction is low or annualized volatility is above 20 percent.
    vol = p[COUNTRY].pct_change(fill_method=None).rolling(63).std() * np.sqrt(252)
    edge = score.rolling(5).mean().where(valid, 0).clip(lower=0)
    part = (edge / 2).clip(upper=1) * (0.20 / vol).clip(upper=1)
    weights = part * 0.0
    for region, names in REGIONS.items():
        if region == omit:
            continue
        best = edge[names].rank(axis=1, ascending=False, method="first") == 1
        weights[names] = part[names].where(best, 0) / 3
    return refresh(weights)


def refresh(w):
    v = w.loc[FIRST:]
    # Reuse the actual prior decision, never impute a market observation.
    return v.iloc[(np.arange(len(v)) // 5) * 5].set_axis(v.index)


def fund(base, legs, mode, bond):
    t = base.loc[FIRST:].copy()
    if mode == "cash":
        budget = (0.95 - t.sum(axis=1)).clip(0, 0.15)
    elif mode == "rotate":
        risk = t[RISK].sum(axis=1)
        budget = (risk * 0.30).clip(upper=0.15)
        fraction = legs.sum(axis=1) * budget / risk.where(risk > 0, 1)
        t[RISK] = t[RISK].mul(1 - fraction, axis=0)
    else:
        raise ValueError(mode)
    t[COUNTRY] = legs.mul(budget, axis=0)
    t["IEF"] = t.TLT * bond.loc[t.index]
    t.TLT -= t.IEF
    return t


def proposals(p, volume, base, omit=None):
    for n in (42, 126):
        scores, bond = features(p, n)
        for family, score in scores.items():
            legs = allocate(p, volume, score, omit)
            for mode in ("cash", "rotate"):
                for tag, switch in (("plain", bond * 0), ("duration", bond)):
                    yield f"{family}_{n}_{mode}_{tag}", fund(base, legs, mode, switch)


def diagnostics(p, base):
    zero = p[COUNTRY].loc[FIRST:] * 0.0
    for n in (42, 126):
        _, bond = features(p, n)
        yield f"duration_{n}", fund(base, zero, "cash", bond)
    momentum = (
        p[COUNTRY].pct_change(126, fill_method=None).rank(axis=1, ascending=False, method="first")
    )
    for name, portion in (("equal", zero + 0.1), ("momentum", refresh((momentum <= 3) / 3))):
        t = 0.85 * base.loc[FIRST:]
        t[COUNTRY] = (0.95 * 0.15) * portion
        t["IEF"] = 0.0
        yield name, t
