"""Return on joint losses and follow-through on global advances."""

import numpy as np
import pandas as pd

from .panel import ASSETS, CLOCK, COUNTRY, EXTRA

HORIZONS = (63, 126)
SCOPES = ("real", "world")
SIGNALS = ("trend", "hedge", "relay")
FUNDING = ("spare", "replace")
PARENTS = ("retest", "increment")
NAMES = [
    f"{b}_{s}_{k}_{n}_{f}"
    for n in HORIZONS
    for k in SIGNALS
    for s in SCOPES
    for b in PARENTS
    for f in FUNDING
]


def returns(p, events):
    prices = p.loc["2016-12-30":, ASSETS]
    income = prices * 0.0
    for ex, group in events.items():
        for symbol, _, amount in group:
            income.at[ex, symbol] += amount
    r = ((prices.diff() + income) / prices.shift()).iloc[1:]
    if not r.index.equals(CLOCK[: len(r)]) or not np.isfinite(r).all().all():
        raise ValueError("Unexpected return dates")
    return r


def scores(r, n):
    assets = r[EXTRA]
    sigma = assets.rolling(n).std()
    strength = assets.rolling(n).mean() * np.sqrt(n) / sigma
    losses = (r.SMH + r.QQQ < 0) & (r.GLD + r.TLT < 0)
    follows = r[COUNTRY].mean(axis=1).shift() > 0

    def evidence(mask, length):
        count = mask.rolling(length).sum()
        earned = assets.mul(mask, axis=0).rolling(length).sum()
        return (earned.div(np.sqrt(count.clip(lower=1)), axis=0) / sigma).where(
            count.ge(5), 0.0, axis=0
        )

    return sigma, {
        "trend": strength,
        "hedge": (strength + evidence(losses, n)) / 2,
        "relay": (strength + evidence(follows, n - 1)) / 2,
    }


def proposals(p, v, events, parents):
    r = returns(p, events)
    depth = (p[EXTRA] * v[EXTRA]).rolling(21).median().shift().loc[r.index]
    required = pd.Series(20e6, index=EXTRA)
    required["GSG"] = 5e6
    for n in HORIZONS:
        sigma, metrics = scores(r, n)
        ok = depth.ge(required, axis="columns") & metrics["trend"].gt(0)
        for kind, metric in metrics.items():
            for scope in SCOPES:
                pool = EXTRA if scope == "world" else EXTRA[:2]
                forecast = metric[pool].where(ok[pool] & metric[pool].gt(0))
                top = forecast.rank(axis=1, ascending=False, method="first").le(2)
                target = (
                    (forecast / 2).clip(upper=1).where(top, 0.0)
                    * (0.01 / sigma[pool]).clip(upper=1)
                    * 0.075
                )
                target.iloc[: n - 1] = 0
                # Only the target, never a missing price, persists between decisions.
                baskets = target.iloc[::5].to_numpy().repeat(5, axis=0)[: len(r)]
                total = baskets.sum(axis=1)
                for parent in PARENTS:
                    w = parents[parent]
                    current = w.loc[r.index].to_numpy()
                    for fund in FUNDING:
                        out = w.reindex(columns=ASSETS, fill_value=0.0)
                        if fund == "replace":
                            out.loc[r.index, list(w)] = current * (1 - total[:, None] / 0.95)
                            out.loc[r.index, pool] = baskets
                        else:
                            idle = (0.95 - current.sum(axis=1)).clip(0)
                            scale = np.divide(
                                idle, total, out=np.ones_like(total), where=total > idle
                            )
                            out.loc[r.index, pool] = baskets * scale[:, None]
                        yield f"{parent}_{scope}_{kind}_{n}_{fund}", out
