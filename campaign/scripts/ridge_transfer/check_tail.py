"""Independent audit of all tail conditional risk targets on the development panel."""

from collections import deque
from math import ceil, sqrt

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows

ASSETS = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
PARENTS = ("retest", "short", "long", "blend")


def _returns(p, e):
    # Prior close at index zero, ex-date cash starts at index one.
    prices = p.loc["2016-12-30":, ASSETS]
    marks = prices.to_numpy(dtype=float)
    if (
        not p.index.is_unique
        or not p.index.is_monotonic_increasing
        or str(prices.index[0].date()) != "2016-12-30"
        or str(prices.index[1].date()) != "2017-01-03"
        or not np.isfinite(marks).all()
        or marks.min() <= 0
    ):
        raise ValueError("Invalid tail audit panel")
    dates = prices.index[1:]
    cash = np.zeros_like(marks[1:])
    for day, actions in e.items():
        if dates[0] <= day <= dates[-1]:
            i = dates.get_loc(day)
            for ticker, pay, amount in actions:
                if pay < day or not np.isfinite(amount) or amount <= 0:
                    raise ValueError("Invalid cash event")
                cash[i, ASSETS.index(ticker)] += amount
    returns = {}
    for k in (1, 5, 63):
        # Each row covers (start, end], even when several payments occur.
        earned = windows(cash, k, axis=0).sum(axis=-1)
        returns[k] = ((marks[k:] - marks[:-k]) + earned) / marks[:-k]
    return dates, returns


def _panels(weights, returns, n, k):
    # One close at a time, using Python's stable chronological sort.
    reserve, hedge = weights.copy(), weights.copy()
    recent = deque(maxlen=5)
    count = ceil(n / 10)
    scale = 0.01 * sqrt(k)
    for end in range(n, len(returns[k]) + 1):
        # The return at row zero ends on date k-1.
        i = end + k - 2
        sample = returns[k][end - n : end]
        outcomes = (sample @ weights[i]).tolist()
        tail = sorted(range(n), key=outcomes.__getitem__)[:count]
        c = -sample[tail].sum(axis=0) / count
        recent.append(
            [min(0.5, max(0.0, 0.5 * (cost * w / scale - 1))) for cost, w in zip(c, weights[i])]
        )
        if len(recent) < 5:
            continue
        removed = weights[i] * (np.sum(recent, axis=0) / 5)
        reserve[i] -= removed
        hedge[i] = reserve[i]
        # A strict improvement over zero preserves the specified tie order.
        best, protection = None, 0.0
        for j in (2, 3, 4):
            if returns[63][i - 62, j] > 0 and c[j] < protection:
                best, protection = j, c[j]
        if best is not None:
            hedge[i, best] += sum(removed)
    return {"reserve": reserve, "hedge": hedge}


def verify(p, e, parents, trials):
    """Check every development-session target with stable chronological tie breaks."""
    dates, returns = _returns(p, e)
    if set(parents) != set(PARENTS) or len(dates) <= 259:
        raise ValueError("Expected all four reference portfolios and complete histories")

    def panel(frame):
        if list(frame) != ASSETS or not frame.index.equals(p.index):
            raise ValueError("Unaligned target frame")
        a = frame.loc[dates].to_numpy(dtype=float)
        if not np.isfinite(a).all() or a.min() < -1e-12 or a.sum(axis=1).max() > 0.95 + 1e-12:
            raise ValueError("Nonfinite or infeasible allocation")
        return a

    errors = {}
    for name in PARENTS:
        w = panel(parents[name])
        for n in (63, 252):
            for k in (1, 5):
                for policy, expected in _panels(w, returns, n, k).items():
                    key = f"{name}_{n}_{k}_{policy}"
                    diff = np.abs(panel(trials[key]) - expected)
                    errors[key] = float(diff.max())
                    if not errors[key] < 1e-11:
                        i, j = np.unravel_index(diff.argmax(), diff.shape)
                        raise AssertionError(f"{key} {dates[i]} {ASSETS[j]} error {errors[key]}")
    if set(errors) != set(trials):
        raise ValueError("Unexpected tail policies")
    return {
        "rules": len(errors),
        "dates": len(dates),
        "target_rows": len(errors) * len(dates),
        "max_abs_error": max(errors.values()),
        "first_eligible": {
            f"{n}_{k}": str(dates[n + k + 2].date()) for n in (63, 252) for k in (1, 5)
        },
    }
