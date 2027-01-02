"""Rebuild spot signals by calendar lookup and delay them on the US session clock."""

from collections import deque
from datetime import timedelta
from math import copysign, fsum, isfinite, log, sqrt

import numpy as np
import pandas as pd

from .panel import ASSETS, CLOCK, DECISIONS

FIELDS = ["Bitstamp_BTC", "Gemini_BTC", "Bitstamp_ETH", "Gemini_ETH"]
MODES = ("common", "relative", "reversal")
TOL = 1e-12


def _quotes(marks):
    dates = pd.date_range("2017-08-17", "2026-06-02")
    if not marks.index.equals(dates) or list(marks) != FIELDS:
        raise ValueError("Invalid spot panel")
    quotes = {}
    for day, *vals in marks.itertuples(index=True, name=None):
        if any(not isfinite(x) or x <= 0 for x in vals):
            continue
        btc, eth = vals[:2], vals[2:]
        if max(btc) / min(btc) <= 1.005 and max(eth) / min(eth) <= 1.005:
            quotes[day.date()] = vals
    return quotes


def _score(changes, days):
    lo, hi = min(changes), max(changes)
    if lo <= 0 <= hi:
        return 0.0
    weakest = lo if lo > 0 else hi
    strength = (abs(weakest) / sqrt(days) - 0.02) / 0.06
    return copysign(max(0.0, min(1.0, strength)), weakest)


def _signals(quotes, days):
    averages = {mode: np.zeros(len(DECISIONS)) for mode in MODES}
    queues = {mode: deque(maxlen=5) for mode in MODES}
    usable = 0
    for i, stamp in enumerate(CLOCK, start=3):
        today = stamp.date()
        before = today - timedelta(days=days)
        changes = {}
        if before in quotes and today in quotes:
            usable += 1
            move = [log(x / y) for x, y in zip(quotes[today], quotes[before], strict=True)]
            changes["common"] = move
            changes["relative"] = [move[2] - move[0], move[3] - move[1]]
            changes["reversal"] = [-r for r in move]
        for mode in MODES:
            # A missing endpoint contributes no event, while old events age out normally.
            queues[mode].append(_score(changes[mode], days) if changes else 0.0)
            averages[mode][i] = fsum(queues[mode]) / 5
    return averages, usable


def _apply(weights, signal, action):
    target = weights.copy()
    for i in np.flatnonzero(signal):
        x, y = weights[i, :2]
        if x + y == 0:
            continue
        strength = 0.30 * signal[i]
        if strength < 0:
            target[i, :2] *= 1 + strength
        elif action == "both":
            idle = max(0.0, 0.95 - fsum(weights[i]))
            target[i, :2] += idle * strength * (weights[i, :2] / (x + y))
    return target


def verify(marks, parents, trials):
    """Verify both horizons, three signals, two actions and three parent portfolios."""
    if set(parents) != {"retest", "increment", "metal"} or len(trials) != 36:
        raise ValueError("Incomplete spot trial family")
    quotes = _quotes(marks)
    errors, usable = {}, {}
    for h in (1, 7):
        signals, usable[str(h)] = _signals(quotes, h)
        for name, frame in parents.items():
            if list(frame) != ASSETS or not frame.index.equals(DECISIONS):
                raise ValueError(f"Incorrect parent panel {name}")
            base = frame.to_numpy(dtype=float)
            for mode, signal in signals.items():
                for action in ("cut", "both"):
                    key = f"{name}_{mode}_{h}_{action}"
                    trial = trials[key]
                    if list(trial) != ASSETS or not trial.index.equals(DECISIONS):
                        raise ValueError(f"Unexpected target panel {key}")
                    actual = trial.to_numpy(dtype=float)
                    if (
                        not np.isfinite(actual).all()
                        or (actual < 0).any()
                        or (actual.sum(axis=1) > 0.95 + TOL).any()
                    ):
                        raise ValueError(f"Invalid holdings {key}")
                    expected = _apply(base, signal, action)
                    np.testing.assert_array_equal(actual[:, 2:], base[:, 2:], err_msg=key)
                    np.testing.assert_array_equal(actual[:3], base[:3], err_msg=key)
                    np.testing.assert_allclose(actual, expected, atol=TOL, rtol=0, err_msg=key)
                    errors[key] = float(np.max(np.abs(actual - expected)))
    if set(errors) != set(trials):
        raise ValueError("Unexpected spot rules")
    return {
        "target_rows": len(DECISIONS) * len(errors),
        "max_weight_error": max(errors.values()),
        "usable_dates": usable,
        "by_rule": errors,
    }
