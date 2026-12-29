"""Evaluate the allocation-specific increment above a nested forecast."""

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from . import model

METHODS = ("difference", "agree", "average")
NAMES = [
    f"{method}_{h}_{risk}" for h in (10, 42) for method in METHODS for risk in ("free", "bounded")
]


def risk_panel(p, e):
    marks = p.loc["2016-12-30":, model.NAMES]
    cash = marks * 0.0
    for d, rows in e.items():
        if d in marks.index:
            for s, _, value in rows:
                cash.at[d, s] += value
    returns = ((marks.diff() + cash) / marks.shift()).iloc[1:].to_numpy()
    if not np.isfinite(returns).all():
        raise ValueError("Incomplete downside history")
    return sliding_window_view(returns, 63, axis=0)


def bound(history, base, proposed):
    def loss(q):
        pnl = np.einsum("tdn,td->tn", history, q[62:])
        return np.sqrt(np.mean(np.minimum(pnl, 0.0) ** 2, axis=1))

    a, b = loss(base), loss(proposed)
    ratio = np.divide(a, b, out=np.ones_like(b), where=b > a)
    result = proposed.copy()
    result[504:] *= ratio[504 - 62 :, None]
    return result


def proposals(p, e, base):
    history = risk_panel(p, e)
    w = base.loc[model.FIRST :].to_numpy()
    funds = np.column_stack((w, np.maximum(0.95 - w.sum(axis=1), 0.0)))
    for h in (10, 42):
        xs, y = model.observations(p, e, base, h)

        def spread(group, xs=xs, y=y, h=h):
            s = np.column_stack([model.predict(xs[group], y, h), np.zeros(len(w))])
            return s[:, None, :] - s[:, :, None]

        state = spread("state")
        diff = state - spread("price")
        for method, score in zip(
            METHODS, (diff, np.minimum(state, diff), (state + diff) / 2), strict=True
        ):
            demand = np.clip(3 * score - 0.10, 0, 1)
            flow = (
                0.4
                * funds[:, :, None]
                * demand
                / np.maximum(1.0, demand.sum(axis=2, keepdims=True))
            )
            free = (funds + flow.sum(axis=1) - flow.sum(axis=2))[:, :5]
            for tag, out in (("free", free), ("bounded", bound(history, w, free))):
                t = base.copy()
                t.loc[model.FIRST :] = out
                yield f"{method}_{h}_{tag}", t
