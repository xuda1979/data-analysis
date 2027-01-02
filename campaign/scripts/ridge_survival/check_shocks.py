"""Independent UTC-hour event and target audit. No order or return inputs."""

from math import copysign, fsum, hypot, log

import numpy as np
import pandas as pd

from ..ridge_funding.check import _weights
from ..ridge_funding.check_paths import _match
from ..ridge_global.panel import CLOCK, DECISIONS


def _usable(row):
    b, g, e, h = row
    return (
        min(b, g) > 0
        and min(e, h) > 0
        and max(b, g) / min(b, g) <= 1.005
        and max(e, h) / min(e, h) <= 1.005
    )


def _power(values):
    return hypot(*(v for v in values if v > 0)) - hypot(*(v for v in values if v < 0))


def _events(marks):
    ends = pd.date_range("2017-08-17 01:00", "2026-06-02 16:00", freq="h")
    if not marks.index.equals(ends) or list(marks) != [
        "Bitstamp_BTC",
        "Gemini_BTC",
        "Bitstamp_ETH",
        "Gemini_ETH",
    ]:
        raise ValueError("Incorrect UTC history")
    prices = marks.to_numpy(dtype=float)
    if np.isinf(prices).any() or (prices <= 0).any():
        raise ValueError("Invalid hourly mark")
    valid = np.array([np.isfinite(row).all() and _usable(row) for row in prices])
    changes = {}
    for i in np.flatnonzero(valid[1:] & valid[:-1]) + 1:
        values = [log(a / b) for a, b in zip(prices[i], prices[i - 1], strict=True)]
        changes[i] = min(values) if min(values) > 0 else max(values) if max(values) < 0 else 0.0
    days = ends[ends.hour == 16]
    result = np.zeros((len(days), 2))
    eligible = np.zeros(len(days), dtype=bool)
    for j, i in enumerate(ends.get_indexer(days)):
        early = [changes[t] for t in range(i - 23, i - 11) if t in changes]
        late = [changes[t] for t in range(i - 11, i + 1) if t in changes]
        if min(len(early), len(late)) < 8:
            continue
        eligible[j] = True
        result[j, 0] = _power(early + late) / 0.03
        first, last = _power(early), _power(late)
        if first * last < 0:
            result[j, 1] = copysign(min(abs(first), abs(last)) / 0.015, last)
    result = np.clip(result, -1.0, 1.0)
    calendar = days.normalize()
    common = calendar.isin(CLOCK)
    return (
        calendar,
        result,
        {
            "usable_marks": int(valid.sum()),
            "valid_hours": len(changes),
            "observed_days": len(days),
            "eligible_days": int(eligible.sum()),
            "possible_us_days": int(common.sum()),
            "eligible_us_days": int(eligible[common].sum()),
            "active_pressure_days": int(np.count_nonzero(result[:, 0])),
            "active_reversal_days": int(np.count_nonzero(result[:, 1])),
        },
    )


def _scores(calendar, events):
    out = {}
    positions = calendar.get_indexer(CLOCK)
    for column, kind in enumerate(("pressure", "reversal")):
        for length in (3, 7):
            score = np.zeros(len(CLOCK))
            for j in np.flatnonzero(positions >= 0):
                end = positions[j] + 1
                score[j] = fsum(events[max(0, end - length) : end, column]) / length
            out[kind, length] = score
    return out


def _targets(parent, score):
    # Start from the original parent in every arm. Reassign existing balances
    # directly in the joint version rather than chaining the two transforms.
    growth, defense = parent.copy(), parent.copy()
    for j, signal in enumerate(score, 3):
        if signal == 0:
            continue
        row = parent[j]
        quantity = 0.3 * abs(signal)
        source, dest = (4, 2) if signal > 0 else (2, 4)
        moved = row[source] * quantity
        defense[j, source] -= moved
        defense[j, dest] += moved
        total = row[0] + row[1]
        if total > 0:
            if signal > 0:
                extra = max(0.0, 0.95 - fsum(row)) * quantity
                growth[j, :2] += extra * (row[:2] / total)
            else:
                growth[j, :2] -= quantity * row[:2]
    joint = growth.copy()
    joint[:, 2:] = defense[:, 2:]
    return {"growth": growth, "defense": defense, "joint": joint}


def verify(marks, parents, scores, trials):
    """Reconstruct all UTC day events, US decision scores and 24 target paths."""
    calendar, events, audit = _events(marks)
    expected = _scores(calendar, events)
    if set(scores) != set(expected) or set(parents) != {"raw", "half"}:
        raise ValueError("Unexpected signal family")
    err, errors = [], {}
    for key, signal in expected.items():
        if not scores[key].index.equals(CLOCK):
            raise ValueError("Misaligned shock score")
        err.append(_match(scores[key].to_numpy(), signal, str(key)))
        kind, length = key
        for base, w in parents.items():
            parent = _weights(w)
            for use, reference in _targets(parent, signal).items():
                name = f"event_{base}_{kind}_{length}_{use}"
                if name not in trials:
                    raise ValueError("Missing shock proposal " + name)
                actual = _weights(trials[name])
                np.testing.assert_array_equal(actual[:3], parent[:3])
                errors[name] = _match(actual, reference, name)
    if len(errors) != 24 or set(errors) != set(trials):
        raise ValueError("Unexpected shock proposals")
    return {
        **audit,
        "proposals": len(errors),
        "decisions_per_rule": len(DECISIONS),
        "max_score_error": max(err),
        "max_abs_error": max(errors.values()),
    }
