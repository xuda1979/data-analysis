"""Learn which assets cushion the peak-to-trough loss of the mix at the training origin."""

from itertools import product

import numpy as np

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
    returns, scale = paths.holding_paths(p, events)
    net = np.pad(returns, ((0, 0), (0, 0), (1, 0)))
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


def proposals(p, events, event, surrender, scores):
    r = resources.returns(p, events)
    d, u, s = scores["loss"], scores["gain"], surrender
    forecasts = dict(
        zip(SIGNALS, [d, (d + u) / 2, (s + d) / 2, s + d, s + (d + u) / 2, s], strict=True)
    )
    for key, (signal, method, band) in zip(NAMES, DESIGN, strict=True):
        score = forecasts[signal]
        raw = paths.switch(event, score, "split" if method == "split" else "shift")
        width = 0.015 if band == "wide" else 0.0075
        yield key, raw if band == "raw" else paths.defense(raw, p, r, width)
