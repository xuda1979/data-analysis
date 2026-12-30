"""Condition current exposures on earlier shocks, without using account outcomes."""

from itertools import product

import numpy as np
import pandas as pd

from ..ridge_resources import rule as resources

BASES = ["reference", "retest", "increment", "metal", "event"]
PARENTS = ("increment", "event")
REGIONS = (("EWG", "EWP", "EWL", "EWU"), ("EWT", "EWY", "EWS", "FXI"), ("EWZ", "EWW"))
SAFE = ["GLD", "TLT", "UUP"]
GROWTH = ["SMH", "QQQ"]
DESIGN = list(product(PARENTS, (63, 252), ("own", "world"), ("cash", "hedge")))
NAMES = [k + "_cost" for k in PARENTS] + [
    f"{k}_{n}_{path}_{choice}_{mode}"
    for k, n, path, choice in DESIGN
    for mode in ("direct", "cost")
]


def anchor(target, p, r):
    """A notional drift signal only. Cash and receivables get zero return."""
    q = target.to_numpy(copy=True)
    growth = p.pct_change(fill_method=None).loc[r.index].to_numpy()
    for j, (move, earned) in enumerate(zip(growth, r.to_numpy(), strict=True), len(q) - len(r)):
        last = q[j - 1]
        drift = last * (1 + move) / (1 + last @ earned)
        w = np.where(q[j] == 0, 0.0, np.clip(drift, q[j] - 0.015, q[j] + 0.015))
        q[j] = w * (0.95 / max(w.sum(), 0.95))
    return pd.DataFrame(q, index=target.index, columns=target.columns)


def adjust(r, target, n, path, choice):
    weeks = r.rolling(5).sum().iloc[4:]
    active = weeks.index[n - 1 :]
    out = target.copy()
    if not len(active):
        return out
    window = np.lib.stride_tricks.sliding_window_view
    paths = window(weeks.to_numpy(), n, axis=0)
    w = target.loc[active]
    if path == "own":
        rank = np.einsum("ijs,ij->is", paths, w.to_numpy())
    else:
        regions = np.stack([weeks[list(group)].mean(axis=1) for group in REGIONS])
        rank = window(np.median(regions, axis=0), n)
    ix = np.argsort(rank, axis=1, kind="stable")[:, : (n + 9) // 10]
    avg = np.take_along_axis(paths, ix[:, None, :], axis=2).mean(axis=2)
    loss = -(avg * w.to_numpy()).sum(axis=1)
    fraction = np.minimum(0.5, 1 - 0.03 / np.maximum(loss, 0.03))
    cut = w[GROWTH].mul(fraction, axis=0)
    out.loc[active, GROWTH] = w[GROWTH] - cut
    if choice == "hedge":
        scores = pd.DataFrame(avg, index=active, columns=w.columns)[SAFE]
        ok = (scores > 0) & (r[SAFE].rolling(63).sum().loc[active] > 0)
        winners = scores.where(ok).rank(axis=1, ascending=False, method="first") == 1
        out.loc[active, SAFE] = w[SAFE] + winners.mul(cut.sum(axis=1).clip(upper=0.10), axis=0)
    return out


def proposals(p, events, bases):
    r = resources.returns(p, events)
    for key in PARENTS:
        yield key + "_cost", anchor(bases[key], p, r)
    for key, n, path, choice in DESIGN:
        raw = adjust(r, bases[key], n, path, choice)
        prefix = f"{key}_{n}_{path}_{choice}_"
        yield prefix + "direct", raw
        yield prefix + "cost", anchor(raw, p, r)
