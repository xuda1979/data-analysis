"""Learn the marginal information in temporary adverse paths for the five main ETFs."""

from itertools import product

import numpy as np
import pandas as pd

from ..ridge_resources import rule as resources
from ..ridge_resources.panel import CLOCK
from ..ridge_transfer import model
from . import rule

H = 42
LABELS = ("depth", "surrender", "delay")
DESIGN = list(product(rule.PARENTS, LABELS, ("shift", "sell")))
NAMES = [k + "_defense" for k in rule.PARENTS] + [
    f"{k}_{label}_{act}_{mode}" for k, label, act in DESIGN for mode in ("raw", "defense")
]


def holding_paths(p, events):
    """Net mark returns from entry+1 to entry+H. Add ex-dates strictly after entry."""
    r = resources.returns(p, events)[model.NAMES]
    scaled = r.rolling(63).std().clip(lower=0.0025).to_numpy() * np.sqrt(H)
    price = p.loc[CLOCK, model.NAMES]
    cash = price * 0.0
    for d, group in events.items():
        for ticker, _, amount in group:
            if ticker in cash:
                cash.loc[d, ticker] = amount

    def windows(x):
        return np.lib.stride_tricks.sliding_window_view(x.to_numpy(), H + 1, axis=0)

    marks = windows(price)
    earned = windows(cash)[:, :, 1:].cumsum(axis=2)
    net = (marks[:, :, 1:] * (1 - 0.0014) + earned) / (marks[:, :, :1] * (1 + 0.0014)) - 1
    return net, scaled


def labels(p, events):
    net, scaled = holding_paths(p, events)
    low = np.minimum(net, 0.0)
    peak = np.maximum.accumulate(np.maximum(net, 0.0), axis=2)
    out = {}
    for name, penalty in zip(
        LABELS, (low.min(axis=2), (net - peak).min(axis=2), low.mean(axis=2)), strict=True
    ):
        label = np.full_like(scaled, np.nan)
        label[: -H - 2] = np.clip((penalty[1:-1] + penalty[2:]) / (2 * scaled[: -H - 2]), -3, 0)
        out[name] = label
    return out


def forecasts(p, events, parent):
    e = {d: [a for a in group if a[0] in model.NAMES] for d, group in events.items()}
    x, _ = model.observations(p, e, parent, H)
    y = labels(p, events)
    scores = {
        key: model.predict(x["state"], target, H) - model.predict(x["price"], target, H)
        for key, target in y.items()
    }
    return x, y, scores


def defense(target, p, r, width=0.015):
    q = target.to_numpy(copy=True)
    changes = p.pct_change(fill_method=None).loc[r.index].to_numpy()
    for j, (move, earned) in enumerate(zip(changes, r.to_numpy(), strict=True), 3):
        last = q[j - 1]
        passive = last[2:] * (1 + move[2:]) / (1 + last @ earned)
        wanted = q[j, 2:]
        other = np.where(wanted == 0, 0.0, np.clip(passive, wanted - width, wanted + width))
        available = max(0.95 - q[j, :2].sum(), 0.0)
        q[j, 2:] = other * min(1.0, available / max(1e-15, other.sum()))
    return pd.DataFrame(q, index=target.index, columns=target.columns)


def switch(target, score, act):
    w = target.loc[CLOCK].to_numpy()
    pool = np.column_stack([w[:, :5], np.maximum(0.0, 0.95 - w.sum(axis=1))])
    s = np.column_stack([score, np.zeros(len(w))])
    edges = np.clip(6 * (s[:, None, :] - s[:, :, None]) - 0.1, 0.0, 1.0)
    if act == "sell":
        edges[:, :, :5] = 0.0
    elif act == "split":
        edges[:, :2, 2:5] = 0.0
        edges[:, 2:5, :2] = 0.0
    elif act != "shift":
        raise ValueError("Unknown funding rule")
    sent = 0.2 * pool[:, :, None] * edges / np.maximum(1.0, edges.sum(axis=2, keepdims=True))
    result = target.copy()
    result.loc[CLOCK, model.NAMES] = (pool + sent.sum(axis=1) - sent.sum(axis=2))[:, :5]
    return result


def proposals(p, events, bases, scores):
    r = resources.returns(p, events)
    for k in rule.PARENTS:
        yield k + "_defense", defense(bases[k], p, r)
    for k, label, act in DESIGN:
        raw = switch(bases[k], scores[label], act)
        tag = f"{k}_{label}_{act}_"
        yield tag + "raw", raw
        yield tag + "defense", defense(raw, p, r)
