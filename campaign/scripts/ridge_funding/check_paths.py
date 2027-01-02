"""Independent adverse-path label, refit and portfolio reconstruction."""

import numpy as np

from ..ridge_global.panel import CLOCK, DECISIONS
from ..ridge_transfer.check_features import _inputs
from ..ridge_transfer.verify import _refit
from .check import _panel, _weights

HORIZON = 42
NAMES = ("depth", "surrender", "delay")
TOL = 1e-12


def _labels(close, cash, vol):
    # Advance every possible entry one day at a time. Track P&L per share
    # before scaling by the original purchase cost including fees.
    paid = close[:-HORIZON]
    received = np.zeros_like(paid)
    peak = np.zeros_like(paid)
    worst = np.zeros_like(paid)
    drop = np.zeros_like(paid)
    deficit = np.zeros_like(paid)
    for age in range(1, HORIZON + 1):
        days = slice(age, age + len(paid))
        mark = close[days]
        received += cash[days]
        pnl = mark - paid + received - 0.0014 * (mark + paid)
        worst = np.minimum(worst, pnl)
        drop = np.minimum(drop, pnl - peak)
        peak = np.maximum(peak, pnl)
        deficit += np.minimum(0.0, pnl)
    out = {}
    origins = np.arange(62, len(close) - HORIZON - 2)
    for key, penalty in zip(NAMES, (worst, drop, deficit / HORIZON), strict=True):
        realized = penalty / (paid * 1.0014)
        mix = (realized[origins + 1] + realized[origins + 2]) / 2
        y = np.full_like(close, np.nan)
        y[origins] = np.clip(mix / (vol[origins - 62] * np.sqrt(HORIZON)), -3.0, 0.0)
        out[key] = y
    return out


def _match(a, b, key, allow_missing=False):
    if a.shape != b.shape:
        raise ValueError("Unexpected shape for " + key)
    np.testing.assert_allclose(a, b, rtol=0, atol=TOL, err_msg=key, equal_nan=allow_missing)
    return float(np.nanmax(np.abs(a - b)))


def _fit(x, y, scores, features, target):
    if set(x) != set(features) or set(y) != set(NAMES) or set(scores) != set(NAMES):
        raise ValueError("Incomplete feature or penalty family")
    features_error = {}
    design = {}
    for key, matrix in features.items():
        features_error[key] = _match(x[key][126:], matrix, key)
        # Pad only the unused prefix. Any premature fit fails in _refit.
        design[key] = np.pad(matrix, ((126, 0), (0, 0), (0, 0)), constant_values=np.nan)
    labels_error, scores_error, counts, expected = {}, {}, {}, {}
    for key in NAMES:
        labels_error[key] = _match(y[key], target[key], key, allow_missing=True)
        fitted = {}
        for mode in ("price", "state"):
            fitted[mode], counts[key + "_" + mode] = _refit(design[mode], target[key], HORIZON)
        expected[key] = fitted["state"] - fitted["price"]
        np.testing.assert_array_equal(scores[key][:504], 0.0)
        scores_error[key] = _match(scores[key], expected[key], key)
    return expected, {
        "max_feature_error": max(features_error.values()),
        "max_label_error": max(labels_error.values()),
        "max_score_error": max(scores_error.values()),
        "paired_refits": sum(counts.values()) // 2,
        "first_fit": str(CLOCK[504].date()),
        "last_fit": str(CLOCK[504::21][-1].date()),
        "last_mature_origin": str(CLOCK[-HORIZON - 3].date()),
        "unavailable_tail": HORIZON + 2,
    }


def _move(base, prediction, sell_only):
    score = [*prediction.T, np.zeros(len(prediction))]
    active = base[3:]
    sources = [*active[:, :5].T, np.maximum(0.95 - active.sum(axis=1), 0.0)]
    transfers = np.zeros_like(sources)
    for src, amount in enumerate(sources):
        wishes = {}
        for dst in [5] if sell_only else range(6):
            if dst != src:
                wishes[dst] = np.clip(6 * (score[dst] - score[src]) - 0.10, 0.0, 1.0)
        budget = amount * 0.20 / np.maximum(1.0, sum(wishes.values()))
        for dst, demand in wishes.items():
            transfers[src] -= demand * budget
            transfers[dst] += demand * budget
    np.testing.assert_allclose(transfers.sum(axis=0), 0.0, atol=1e-14, rtol=0.0)
    result = base.copy()
    result[3:, :5] += transfers[:5].T
    return result


def _defense(marks, cash, raw):
    # Reconstruct filtered portfolios jointly. Retain the exact growth
    # allocation each day and shrink only non-growth funds to meet the cap.
    weights = np.stack(list(raw.values()))
    for i, actions in enumerate(cash):
        previous = weights[:, i + 2]
        units = previous / marks[i]
        marked = units * marks[i + 1]
        cash_part = 1.0 - previous.sum(axis=1) + units @ actions
        passive = marked[:, 2:] / (cash_part + marked.sum(axis=1))[:, None]
        today = weights[:, i + 3]
        goal = today[:, 2:]
        diff = goal - passive
        bounded = passive + np.sign(diff) * np.maximum(abs(diff) - 0.015, 0.0)
        bounded[goal == 0.0] = 0.0
        left = np.maximum(0.95 - today[:, :2].sum(axis=1), 0.0)
        demand = bounded.sum(axis=1)
        tight = demand > left
        bounded[tight] *= (left[tight] / demand[tight])[:, None]
        today[:, 2:] = bounded
    return {k + "_defense": w for k, w in zip(raw, weights, strict=True)}


def verify(p, events, bases, x, y, scores, trials):
    """Use separate price and state features, path P&L, and ridge fits."""
    if set(bases) != {"reference", "retest", "increment", "metal", "event"} or len(trials) != 26:
        raise ValueError("Incomplete path design")
    marks, cash, _ = _panel(p, events)
    w = _weights(bases["retest"])[2:, :5]
    features, vol = _inputs(CLOCK, marks[:, :5], w, cash[:, :5])
    target = _labels(marks[1:, :5], cash[:, :5], vol)
    forecast, audit = _fit(x, y, scores, features, target)
    parents = {key: _weights(bases[key]) for key in ("increment", "event")}
    raw = {
        f"{parent}_{label}_{mode}": _move(base, pred, mode == "sell")
        for parent, base in parents.items()
        for label, pred in forecast.items()
        for mode in ("shift", "sell")
    }
    expected = {k + "_raw": value for k, value in raw.items()}
    expected.update(_defense(marks, cash, parents | raw))
    if set(trials) != set(expected):
        raise ValueError("Unexpected path targets")
    errors = {}
    for name, reference in expected.items():
        actual = _weights(trials[name])
        np.testing.assert_array_equal(actual[:3], reference[:3], err_msg=name)
        errors[name] = _match(actual, reference, name)
    return {
        **audit,
        "proposals": len(errors),
        "decisions_per_rule": len(DECISIONS),
        "max_abs_error": max(errors.values()),
    }
