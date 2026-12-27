"""All 60 exploratory variants, in development order, including rejected signals."""

import numpy as np
import pandas as pd

EQ = ["SMH", "QQQ"]
DEF = ["GLD", "TLT", "UUP"]


def hedges(p, events, guard):
    """Eight distinct, fixed development rules for Guard. Cash distributions enter the ledger."""
    r = p.pct_change(fill_method=None)
    eq = (r.QQQ + r.SMH) / 2
    sigma = r.rolling(63).std()
    strength = p.pct_change(63, fill_method=None) / (sigma * np.sqrt(63))

    # A positive score means that the fund benefited during declines of SMH/QQQ.
    def protection(market):
        driver = -market.clip(upper=0.0)
        num = r[DEF].mul(driver, axis=0).rolling(63).sum()
        den = r[DEF].pow(2).rolling(63).sum().pow(0.5)
        return num.div(den).div(driver.pow(2).rolling(63).sum().pow(0.5), axis=0)

    hedge = protection(eq)
    # Surprise is the gold move that remains after removing its normal dollar sensitivity.
    hedge_beta = (
        r.GLD.shift(21).rolling(126).cov(r.UUP.shift(21)) / r.UUP.shift(21).rolling(126).var()
    )
    surprise = (r.GLD.rolling(21).sum() - hedge_beta * r.UUP.rolling(21).sum()) / (
        sigma.GLD * np.sqrt(21)
    )
    safe = strength.GLD.gt(0.0)

    def rotate(source, dest, fraction):
        w = guard.copy()
        change = w[source] * fraction.clip(0.0, 1.0).rolling(5).mean() * 0.5
        w[source] -= change
        w[dest] += change
        return w

    yield "hedge_gold_residual", rotate("UUP", "GLD", surprise * safe)
    yield (
        "hedge_dollar_escape",
        rotate("GLD", "UUP", (-surprise) * (strength.UUP > 0) * (hedge.GLD < 0)),
    )
    # Overcoming a rising dollar while protecting against equity losses.
    gold = strength.GLD.clip(0, 1) * strength.UUP.gt(0)
    yield "hedge_gold_decouple", rotate("UUP", "GLD", gold)
    yield "hedge_gold_downside", rotate("UUP", "GLD", (hedge.GLD - hedge.UUP) * 3 * safe)
    yield "hedge_gold_bond", rotate("TLT", "GLD", (hedge.GLD - hedge.TLT) * 3 * safe)

    # Shift a quarter of the defensive basket into a positive-trend observed refuge.
    def refuge(scores):
        z = scores.where(strength[DEF] > 0).clip(lower=0)
        share = (
            z.div(z.sum(axis=1).replace(0, 1), axis=0).where(z.notna(), 0).rolling(5).mean() * 0.25
        )
        w = guard.copy()
        w[DEF] = guard[DEF].mul(1 - share.sum(axis=1), axis=0) + share.mul(
            guard[DEF].sum(axis=1), axis=0
        )
        return w

    yield "hedge_refuge", refuge(hedge)
    yield "hedge_dual_refuge", refuge((hedge + protection(r.TLT)) / 2)
    # Deploy small unused allocations only under gold-specific strength and equity hedge behavior.
    w = guard.copy()
    room = (0.95 - guard.sum(axis=1)).clip(0, 0.15)
    w.GLD += room * (surprise.clip(0, 1.0) * safe * (hedge.GLD > 0)).rolling(5).mean()
    yield "hedge_gold_spare", w


def sector(p, events, guard):
    """Research extensions. Sector observations only enter as of the closing print."""
    sectors = ["XLP", "XLV", "XLE"]
    growth = ["SMH", "QQQ"]
    r = p.pct_change(fill_method=None)
    majority = r[sectors].median(axis=1)
    vol = r.rolling(63).std().shift()
    z = r / vol
    weak = majority.lt(0)
    budget = (0.95 - guard.sum(axis=1)).clip(0, 0.15)
    for days in [21, 63]:
        # Ignore magnitudes. A chip up-day while most sectors fall counts
        # as a positive surprise, with one win and one loss as a prior.
        wins = ((r.SMH > 0) & weak).rolling(days).sum()
        count = weak.rolling(days).sum()
        edge = ((2 * wins - count) / (count + 2)).rolling(5).mean()
        advance = (edge * 3).clip(0, 1)
        fade = (-edge * 3).clip(0, 1)
        b = guard.copy()
        b.SMH += advance * budget
        yield f"cohesion_resilient_{days}", b

        # When chips are consistently weak on falling-sector days, move
        # part of the chip exposure into the broader Nasdaq basket.
        b = guard.copy()
        move = 0.25 * (fade * b.SMH - advance * b.QQQ)
        b.SMH -= move
        b.QQQ += move
        yield f"cohesion_broaden_{days}", b

        # Difference in volatility-scaled daily wins across the two
        # technology funds. Transfer relatively toward the steady winner.
        q = (z.SMH > z.QQQ).astype(float)
        gap = ((2 * q - 1).rolling(days).mean() * 3).clip(-1, 1).rolling(5).mean()
        b = guard.copy()
        move = 0.25 * (gap.clip(lower=0) * b.QQQ + gap.clip(upper=0) * b.SMH)
        b.SMH += move
        b.QQQ -= move
        yield f"cohesion_lead_{days}", b

        # Underperformance in growth against every sector flags a rotation.
        # Compare both ETFs against all three sectors to reduce single-name noise.
        down = z[growth].max(axis=1) < z[sectors].min(axis=1)
        up = z[growth].min(axis=1) > z[sectors].max(axis=1)
        imbalance = (down.astype(float) - up.astype(float)).rolling(days).mean()
        cut = 0.25 * (5 * imbalance).clip(0, 1).rolling(5).mean()
        b = guard.copy()
        freed = b[growth].sum(axis=1) * cut
        b[growth] = b[growth].mul(1 - cut, axis=0)
        b.GLD += freed * (p.GLD > p.GLD.shift(63))
        yield f"cohesion_rotate_{days}", b


def rebalance(p, w, alpha, fast):
    # Passive return since yesterday's allocation is observable at today's close.
    # Drift the old mix before trading a fraction of the remaining difference.
    start = p.index.get_loc("2010-01-04")
    x = w.to_numpy().copy()
    r = p[w.columns].pct_change(fill_method=None).to_numpy()
    for i in range(start + 1, len(x)):
        held = x[i - 1] * (1 + r[i]) / (1 + x[i - 1] @ r[i])
        diff = x[i] - held
        if fast == "exits":
            held += np.where(diff < 0, diff, alpha * diff)
        elif fast == "urgent":
            held += diff * (1 if abs(diff[:2].sum()) > 0.10 else alpha)
        elif fast == "defensive":
            # Track desired growth exactly while stabilizing hedge composition.
            held[:2] = x[i, :2]
            held[2:] += alpha * diff[2:]
            cost = held[2:].sum()
            if cost > 0:
                held[2:] *= x[i, 2:].sum() / cost
        else:
            held += alpha * diff
        x[i] = held * min(1.0, 0.95 / max(1e-12, held.sum()))
    return pd.DataFrame(x, index=p.index, columns=w.columns)


def adaptive(p, events, guard):
    for mode in ("both", "exits", "urgent", "defensive"):
        for alpha in (0.5, 0.75):
            yield f"drift_{mode}_{int(100 * alpha)}", rebalance(p, guard, alpha, mode)
    # Compare contributions from rising and falling sessions at two horizons.
    # Measures exposure to losses when the other fund is also declining.
    r = p[EQ].pct_change(fill_method=None)
    rel = r.SMH - r.QQQ
    level = r.mean(axis=1)
    for span in (21, 63):
        up = level > 0
        down = level < 0
        gap = rel.rolling(span).std() * np.sqrt(span)
        for label, score in [
            ("up", rel.where(up, 0)),
            ("down", rel.where(down, 0)),
            ("both", rel),
            ("asym", rel.where(down, 0) - rel.where(up, 0)),
        ]:
            strength = (score.rolling(span).sum() / gap).clip(-1, 1).rolling(5).mean()
            change = 0.5 * (guard.QQQ * strength.clip(lower=0) + guard.SMH * strength.clip(upper=0))
            b = guard.copy()
            b.SMH += change
            b.QQQ -= change
            yield f"capture_{label}_{span}", b


def combined(p, events, guard):
    growth = ["SMH", "QQQ"]
    refuge = dict(hedges(p, events, guard))["hedge_gold_downside"]
    tr = dict(sector(p, events, refuge))["cohesion_rotate_63"]
    yield "refuge_rotation", tr
    r = p[growth].pct_change(fill_method=None)
    sigma = r.rolling(63).std()
    rel = r.SMH - r.QQQ
    # A higher spread on down days than up days favors SMH.
    asym = rel.where(r.mean(axis=1) < 0, 0) - rel.where(r.mean(axis=1) > 0, 0)
    for span in (21, 63):
        z = (
            (asym.rolling(span).sum() / (rel.rolling(span).std() * np.sqrt(span)))
            .clip(-1, 1)
            .rolling(5)
            .mean()
        )
        for label, base in [("refuge", refuge), ("pair", tr)]:
            move = base.QQQ * z.clip(lower=0) + base.SMH * z.clip(upper=0)
            for fraction in (0.125, 0.25):
                b = base.copy()
                b.SMH += fraction * move
                b.QQQ -= fraction * move
                yield f"{label}_tilt_{span}_{int(fraction * 1000)}", b
            # Restore part of the lost volatility budget from idle capital.
            b = base.copy()
            b.SMH += 0.5 * move
            b.QQQ -= 0.5 * move
            need = (-0.5 * move * ((sigma.SMH / sigma.QQQ).clip(1, 2) - 1)).clip(lower=0)
            spare = (0.95 - b.sum(axis=1)).clip(0, 0.15)
            b.QQQ += need.clip(upper=spare)
            yield f"{label}_budget_{span}", b


def concentration(p, events, guard):
    base = next(combined(p, events, guard))[1]
    r = p[["SMH", "QQQ"]].pct_change(fill_method=None)
    m = r.mean(axis=1)
    spread = r.SMH - r.QQQ

    # Fraction of a quarter's loss energy in the last month, against a 1/3 baseline.
    def surge(x):
        q = x.pow(2)
        return (3 * q.rolling(21).sum() / q.rolling(63).sum() - 1).clip(0, 1)

    loss = surge(m.clip(upper=0))
    discord = surge(spread)
    # Cost of loading up on SMH during a drawdown in growth.
    under = p.QQQ / p.QQQ.rolling(63).max() - 1
    damage = (-under / (m.rolling(63).std() * np.sqrt(21))).clip(0, 1)
    bear = (p.QQQ < p.QQQ.rolling(63).mean()).astype(float)
    weak = (m.rolling(21).mean() < 0).astype(float)
    for tag, signal in [
        ("loss", loss),
        ("discord", discord),
        ("damage", damage),
        ("bear", bear),
        ("weak", weak),
        ("joint", discord * loss),
    ]:
        # Convert a quarter of existing SMH to QQQ at full alarm.
        weight = signal.rolling(5).mean() * 0.25
        for direction in ["broaden", "balance"]:
            x = base.copy()
            transfer = base.SMH * weight
            if direction == "balance":
                transfer -= base.QQQ * (0.25 - weight) * 0.5
            x.SMH -= transfer
            x.QQQ += transfer
            yield f"concentration_{tag}_{direction}", x


def mixes(p, events, guard):
    trials = dict(combined(p, events, guard))
    full = trials["refuge_rotation"]
    partial = trials["pair_tilt_63_125"]
    reduced = trials["pair_tilt_63_250"]
    # Equal allocation of the two target portfolios.
    yield "half_tilt", (full + partial) * 0.5
    # Use the 63-session downside participation signal only to the extent
    # that growth accounts for a majority of capital or consumes a risk budget.
    eq = ["SMH", "QQQ"]
    r = p[eq].pct_change(fill_method=None)
    fraction = (2 * full[eq].sum(axis=1) - 1).clip(0.0, 1.0)
    sigma = (full[eq] * r.rolling(21).std()).sum(axis=1) * 252**0.5
    pressure = ((sigma - 0.10) / 0.10).clip(0.0, 1.0)
    yield "growth_budget", full + (reduced - full).mul(fraction, axis=0)
    yield "risk_budget", full + (reduced - full).mul(pressure, axis=0)


def family(prices, events, guard):
    for generate in (hedges, sector, adaptive, combined, concentration, mixes):
        yield from generate(prices, events, guard)
