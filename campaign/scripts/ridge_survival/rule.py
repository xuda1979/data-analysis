"""Persistent losses and allocation innovations. Prices enter at the decision close."""

from itertools import product

import numpy as np
import pandas as pd

from ..ridge_funding import paths
from ..ridge_global.rule import REGIONS
from ..ridge_resources import rule as resources
from ..ridge_resources.panel import CLOCK
from ..ridge_transfer import model

CONTROLS = ("policy", "equal", "world")
ESTIMATORS = ("spread", "residual")
LABELS = ("surrender", "lasting")
DESIGN = list(product(CONTROLS, ESTIMATORS, (*LABELS, "blend"), ("raw", "half")))
REPEAT = {
    "event_policy_spread_surrender_raw": "event_surrender_shift_raw",
    "event_policy_spread_surrender_half": "event_joint_single_full_half",
}
NAMES = ["event_" + "_".join(k) for k in DESIGN if "event_" + "_".join(k) not in REPEAT]


def responses(p, e):
    net, scale = paths.holding_paths(p, e)
    # A window starting on holding day 1 compares against the paid capital.
    peaks = np.maximum.accumulate(np.maximum(net, 0.0), axis=2)
    high = np.pad(peaks[:, :, :-10], ((0, 0), (0, 0), (1, 0)))
    best = np.lib.stride_tricks.sliding_window_view(net, 10, axis=2).max(axis=3)
    gap = np.minimum(0.0, (best - high).min(axis=2))
    length = len(CLOCK) - paths.H - 2
    y = np.full_like(scale, np.nan)
    y[:length] = np.clip((gap[1:-1] + gap[2:]) / (2 * scale[:length]), -3, 0)
    return {"surrender": paths.labels(p, e)["surrender"], "lasting": y}


def features(p, e, retest):
    events = {date: [row for row in g if row[0] in model.NAMES] for date, g in e.items()}
    x, _ = model.observations(p, events, retest, paths.H)
    out = {"policy": x["state"]}
    all_returns = resources.returns(p, e)
    r = all_returns[model.NAMES]
    regional = sum(all_returns[region].mean(axis=1) for region in REGIONS.values()) / len(REGIONS)
    vol = r.rolling(63).std().clip(lower=0.0025)
    for name, m in (("equal", r.mean(axis=1)), ("world", regional)):
        full = x["state"].copy()
        rel = r.sub(m, axis=0).where(m.lt(0), 0.0, axis=0)
        downside = (rel.rolling(21).sum() / (np.sqrt(21) * vol)).clip(-3, 3)
        full[:, :, 5] = downside.to_numpy()
        full[:, :, 6] = r.rolling(63).corr(m).to_numpy()
        full[:, :, 13] = full[:, :, 7] * full[:, :, 5]
        out[name] = full
    return out


def innovation(x, y):
    n, k, m = x.shape
    pred = np.zeros((n, k))
    for i in range(504, n, 21):
        end = i - paths.H - 2
        origins = slice(max(126, end - 1008), end)
        a = x[origins].reshape(-1, m)
        outcome = y[origins].reshape(-1)
        mu = a.mean(axis=0)
        sigma = np.maximum(a.std(axis=0), 0.05)
        common, state = np.split((a - mu) / sigma, 2, axis=-1)
        projection, _, rank, _ = np.linalg.lstsq(common, state, rcond=None)
        if rank != 7:
            raise ValueError("Rank deficient control panel")
        z = state - common @ projection
        beta = np.linalg.solve(z.T @ z + 0.2 * len(a) * np.eye(7), z.T @ (outcome - outcome.mean()))
        left, right = np.split((x[i : i + 21] - mu) / sigma, 2, axis=-1)
        pred[i : i + 21] = (right - left @ projection) @ beta
    return pd.DataFrame(pred).rolling(5, min_periods=1).mean().to_numpy()


def fit(x, y):
    scores = {}
    for key, full in x.items():
        if full.shape != (len(CLOCK), 5, 14) or not np.isfinite(full[126:]).all():
            raise ValueError("Incomplete predictors")
        for label, target in y.items():
            if (
                target.shape != (len(CLOCK), 5)
                or not np.isfinite(target[126:-44]).all()
                or not np.isnan(target[-44:]).all()
            ):
                raise ValueError("Wrong label support")
            scores[key, "spread", label] = model.predict(full, target, paths.H) - model.predict(
                full[:, :, :7], target, paths.H
            )
            scores[key, "residual", label] = innovation(full, target)
        for kind in ESTIMATORS:
            scores[key, kind, "blend"] = (
                scores[key, kind, "surrender"] + scores[key, kind, "lasting"]
            ) / 2
    return scores


def proposals(p, e, event, scores):
    r = resources.returns(p, e)
    for control, method, label, band in DESIGN:
        key = f"event_{control}_{method}_{label}_{band}"
        target = paths.switch(event, scores[control, method, label], "shift")
        yield key, target if band == "raw" else paths.defense(target, p, r, 0.0075)
