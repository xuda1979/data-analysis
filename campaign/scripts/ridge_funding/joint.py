"""Learn which assets cushion the peak-to-trough loss of the mix at the training origin."""

from itertools import product

import numpy as np
import pandas as pd

from ..ridge_resources import rule as resources
from ..ridge_resources.panel import CLOCK
from ..ridge_transfer import model
from . import paths

SIGNALS = ("down", "cycle", "blend", "both", "plus", "single")
DESIGN = [
    q
    for q in product(SIGNALS, ("full", "split"), ("raw", "half", "wide"))
    if q not in [("single", "full", "raw"), ("single", "full", "wide")]
]
NAMES = ["event_joint_" + "_".join(q) for q in DESIGN]
PREVIOUS = "event_surrender_shift_raw"


def leg(net, fixed):
    """Measure the change from the first running peak to the first worst valley."""
    mix = np.einsum("ijk,ij->ik", net, fixed)
    trough = np.argmin(mix - np.maximum.accumulate(mix, axis=1), axis=1)
    peak = np.argmax(np.where(np.arange(mix.shape[1]) <= trough[:, None], mix, -np.inf), axis=1)
    rows = np.arange(len(trough))
    return net[rows, :, trough] - net[rows, :, peak]


def labels(p, events, retest):
    k = paths.H
    v = resources.returns(p, events)[model.NAMES].rolling(63).std().clip(lower=0.0025)
    scale = v.to_numpy() * np.sqrt(k)
    marks = p.loc[CLOCK, model.NAMES]
    cash = marks * 0.0
    for date, actions in events.items():
        for asset, _, amount in actions:
            if asset in cash:
                cash.at[date, asset] = amount
    price = np.lib.stride_tricks.sliding_window_view(marks.to_numpy(), k + 1, axis=0)
    earned = np.lib.stride_tricks.sliding_window_view(cash.to_numpy(), k + 1, axis=0)[
        :, :, 1:
    ].cumsum(axis=2)
    net = np.zeros_like(price)
    net[:, :, 1:] = (price[:, :, 1:] * 0.9986 + earned) / (price[:, :, :1] * 1.0014) - 1
    stop = len(CLOCK) - k - 2
    fixed = retest.loc[CLOCK, model.NAMES].to_numpy()[:stop]
    out = {}
    for key, sign in (("loss", 1), ("gain", -1)):
        both = sum(sign * leg(sign * net[lag : lag + stop], fixed) for lag in (1, 2))
        y = np.full_like(scale, np.nan)
        y[:stop] = np.clip(both / (2 * scale[:stop]), -3, 3)
        out[key] = y
    return out


def forecasts(x, y):
    return {
        key: model.predict(x["state"], label, paths.H) - model.predict(x["price"], label, paths.H)
        for key, label in y.items()
    }


def grouped(target, score):
    w = target.loc[CLOCK].to_numpy()
    pool = np.column_stack([w[:, :5], np.maximum(0.95 - w.sum(axis=1), 0)])
    s = np.column_stack([score, np.zeros(len(w))])
    edge = np.clip(6 * (s[:, None, :] - s[:, :, None]) - 0.1, 0, 1)
    edge[:, :2, 2:5] = 0.0
    edge[:, 2:5, :2] = 0.0
    amount = 0.2 * pool[:, :, None] * edge / np.maximum(1.0, edge.sum(axis=2, keepdims=True))
    out = target.copy()
    out.loc[CLOCK, model.NAMES] = (pool + amount.sum(axis=1) - amount.sum(axis=2))[:, :5]
    return out


def half(raw, p, r):
    """Half-width defense band by projecting passive positions into the target band."""
    q = raw.to_numpy(copy=True)
    changes = p.pct_change(fill_method=None).loc[r.index].to_numpy()
    for j, (move, earned) in enumerate(zip(changes, r.to_numpy(), strict=True), 3):
        last = q[j - 1]
        passive = last[2:] * (1 + move[2:]) / (1 + last @ earned)
        wanted = q[j, 2:]
        other = np.where(wanted == 0, 0.0, np.clip(passive, wanted - 0.0075, wanted + 0.0075))
        available = max(0.95 - q[j, :2].sum(), 0.0)
        q[j, 2:] = other * min(1.0, available / max(1e-15, other.sum()))
    return pd.DataFrame(q, index=raw.index, columns=raw.columns)


def proposals(p, events, event, surrender, scores):
    r = resources.returns(p, events)
    d, u, s = scores["loss"], scores["gain"], surrender
    forecasts = dict(
        zip(SIGNALS, [d, (d + u) / 2, (s + d) / 2, s + d, s + (d + u) / 2, s], strict=True)
    )
    for key, (signal, method, band) in zip(NAMES, DESIGN, strict=True):
        score = forecasts[signal]
        raw = grouped(event, score) if method == "split" else paths.switch(event, score, "shift")
        filtered = {"wide": paths.defense, "half": half}
        yield key, raw if band == "raw" else filtered[band](raw, p, r)
