"""Cross-region trading activity after conditioning on the size of the price move."""

import numpy as np
import pandas as pd

GROUPS = (["EWG", "EWP", "EWL", "EWU"], ["EWT", "EWY", "EWS", "FXI"], ["EWZ", "EWW"])
NAMES = [ticker for region in GROUPS for ticker in region]
GROWTH = ["SMH", "QQQ"]


def _weight(y, x, n):
    # Partial both explanatory variables and the response against their means.
    first = np.r_[True, x.index.month[1:] != x.index.month[:-1]]
    d = pd.DataFrame(
        np.repeat(first[:, None], len(NAMES), axis=1), index=x.index, columns=NAMES, dtype=float
    )

    def mean(a):
        return a.rolling(n).mean().shift(1)

    def cov(a, b):
        return mean(a * b) - mean(a) * mean(b)

    xx, xd, dd = cov(x, x), cov(x, d), cov(d, d)
    xy, dy = cov(x, y), cov(d, y)
    det = xx * dd - xd * xd
    a = (xy * dd - dy * xd) / det
    b = (dy * xx - xy * xd) / det
    residual = y - mean(y) - a * (x - mean(x)) - b * (d - mean(d))
    variance = cov(y, y) - a * xy - b * dy
    return (residual / np.sqrt(variance) - 1).clip(0, 1)


def _broad(votes):
    return pd.concat([votes[g].mean(axis=1, skipna=False) for g in GROUPS], axis=1).median(
        axis=1, skipna=False
    )


def _ready(series, n, length, dates):
    recent = series.rolling(length).mean().shift(1).iloc[n + length :]
    if not np.isfinite(recent).all():
        raise ValueError("Missing matured signal")
    return (4 * recent).clip(0, 1).reindex(dates, fill_value=0.0)


def proposals(p, v, base, e):
    """Use the joined domestic and international action map from ridge_global.panel."""
    if not p.index.equals(v.index) or not p.index.is_monotonic_increasing or not p.index.is_unique:
        raise ValueError("Unaligned prices or trading activity")
    x = p[NAMES + GROWTH]
    ix = x.loc["2017-01-03":].index
    if not x.loc["2016-12-28":].index.equals(base.index) or not ix.equals(base.index[3:]):
        raise ValueError("Incorrect recommendation dates")
    cash = pd.DataFrame(0.0, index=ix, columns=x.columns)
    for d, rows in e.items():
        if d in ix:
            for s, _, value in rows:
                if s in cash:
                    cash.at[d, s] += value
    r = (x.diff().loc[ix] + cash) / x.shift(1).loc[ix]
    r["growth"] = r[GROWTH].mean(axis=1)
    activity = np.log(p.loc[ix, NAMES] * v.loc[ix, NAMES])
    if not np.isfinite(r).all().all() or not np.isfinite(activity).all().all():
        raise ValueError("Missing signal input")
    room = (0.95 - base.sum(axis=1)).clip(0, 0.10)
    for n in (63, 126):
        scaled = r / r.rolling(n).std().shift(1)
        activity_weight = _weight(activity, r[NAMES].abs(), n)
        for variant in ("volume", "price", "placebo"):
            signed = -scaled if variant == "placebo" else scaled
            z, u = signed[NAMES], signed.growth
            weight = 0.075 if variant == "price" else activity_weight
            stress = _broad(z.rsub(u.clip(upper=0), axis=0).clip(0, 1) * weight)
            absorption = _broad(z.sub(u, axis=0).clip(0, 1).mul((-u).clip(0, 1), axis=0) * weight)
            for length in (5, 21):
                cut = _ready(stress, n, length, base.index) / 2
                spare = room * _ready(absorption, n, length, base.index) / 2
                for side in ("stress", "both"):
                    target = base.copy()
                    target[GROWTH] = base[GROWTH].mul(1 - cut, axis=0)
                    if side == "both":
                        target[GROWTH] = target[GROWTH].add(spare, axis=0)
                    yield f"{variant}_{n}_{length}_{side}", target
