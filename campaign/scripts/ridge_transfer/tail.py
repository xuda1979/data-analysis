"""Bound each holding's contribution to losses on historically adverse dates."""

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from .. import champion_etf as etf

PARENTS = ("retest", "short", "long", "blend")
NAMES = [
    f"{parent}_{n}_{k}_{policy}"
    for parent in PARENTS
    for n in (63, 252)
    for k in (1, 5)
    for policy in ("reserve", "hedge")
]


def sources(books):
    short, long = books["state_10_liquid"], books["state_42_liquid"]
    return {"retest": books["retest"], "short": short, "long": long, "blend": 0.5 * (short + long)}


def proposals(p, e, parents):
    x = p.loc["2016-12-30":, etf.TRADED]
    cash = x * 0.0
    for day, group in e.items():
        if day in x.index:
            for sym, _, paid in group:
                cash.at[day, sym] += paid

    def gain(k):
        return (x.diff(k) + cash.rolling(k).sum()) / x.shift(k)

    positive = gain(63).iloc[1:, 2:].to_numpy() > 0
    for k in (1, 5):
        returns = gain(k).iloc[k:].to_numpy()
        for n in (63, 252):
            history = sliding_window_view(returns, n, axis=0)
            dates = x.index[n + k - 1 :]
            for tag, base in parents.items():
                w = base.loc[dates].to_numpy()
                outcomes = np.einsum("tdn,td->tn", history, w)
                idx = np.argsort(outcomes, axis=1, kind="stable")[:, : (n + 9) // 10]
                loss = -np.take_along_axis(history, idx[:, None, :], axis=2).mean(axis=2)
                cut = 0.5 * np.clip(loss.clip(min=0) * w / (0.01 * np.sqrt(k)) - 1, 0, 1)
                reduction = pd.DataFrame(cut).rolling(5).mean().to_numpy()[4:] * w[4:]
                reduced = w[4:] - reduction
                rank = np.where(
                    positive[-len(reduced) :] & (loss[4:, 2:] < 0), loss[4:, 2:], np.inf
                )
                if not np.isfinite(reduced).all():
                    raise ValueError("Invalid risk estimates")
                add = np.zeros_like(reduced)
                ok = np.isfinite(rank).any(axis=1)
                add[ok, rank[ok].argmin(axis=1) + 2] = reduction[ok].sum(axis=1)
                for policy, allocation in (("reserve", reduced), ("hedge", reduced + add)):
                    t = base.copy()
                    t.loc[dates[4:]] = allocation
                    yield f"{tag}_{n}_{k}_{policy}", t
