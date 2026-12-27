"""Replay open shock episodes with a queue of surviving moves per ETF."""

from collections import deque

import numpy as np


def path_scores(p):
    """Signed unhealed impulse, positive if gains have outlasted losses."""
    names = ["SMH", "QQQ", "XLP", "XLV", "XLE"]
    marks = p[names].to_numpy()
    active = [[] for _ in names]
    last = deque(maxlen=5)
    scores = np.full_like(marks, np.nan, dtype=float)
    for t in range(64, len(p)):
        # Estimate dispersion strictly before classifying the current move.
        trailing = marks[t - 63 : t] / marks[t - 64 : t - 1] - 1
        z = (marks[t] / marks[t - 1] - 1) / trailing.std(axis=0, ddof=1)
        state = np.zeros(len(names))
        for k in range(len(names)):
            survivors = []
            for day, level, jump, weight in active[k]:
                fraction = (marks[t, k] - level) / jump
                if day < t - 10 or fraction <= 0:
                    continue
                state[k] += weight * min(1.0, fraction)
                survivors.append((day, level, jump, weight))
            if abs(z[k]) > 1:
                prior = marks[t - 1, k]
                signed = np.sign(z[k]) * min(1.0, abs(z[k]) - 1)
                survivors.append((t, prior, marks[t, k] - prior, signed))
            active[k] = survivors
        last.append(state)
        if t >= 78:
            scores[t] = np.mean(last, axis=0)
    return scores


def verify(prices, rotation, candidate):
    """Rebuild running record counts, shock states and every portfolio transfer."""
    if (
        not prices.index.equals(candidate.index)
        or not rotation.index.equals(candidate.index)
        or list(rotation) != list(candidate)
        or list(candidate) != ["SMH", "QQQ", "GLD", "TLT", "UUP"]
    ):
        raise ValueError("Unexpected order or missing dates")
    start = prices.index.get_loc("2016-12-29")
    marks = prices[["SMH", "QQQ", "GLD", "UUP"]].to_numpy()
    expected = rotation.to_numpy()[start:].copy()
    scores = path_scores(prices)[start:]
    hits = deque(maxlen=21)
    recent = deque(maxlen=5)
    for t in range(start - 24, len(marks)):
        hits.append(marks[t] > marks[t - 63 : t].max(axis=0))
        if len(hits) == 21:
            a, b, c, d = np.sum(hits, axis=0)
            recent.append([np.clip(c - d, 0, 5) / 10, np.clip(min(a, b) - d, 0, 5) / 20])
        if t < start:
            continue
        row = expected[t - start]
        spare = min(0.20, max(0.0, 0.95 - sum(row)))
        gold, equity = np.mean(recent, axis=0)
        row[2] += row[4] * gold
        row[4] *= 1 - gold
        row[0] += row[4] * equity
        row[4] *= 1 - equity
        state = scores[t - start]
        cut = np.clip(sum(state[2:]) / 3 - sum(state[:2]) / 2, 0, 1) / 2
        if marks[t, 2] > marks[t - 63, 2]:
            row[2] += cut * (row[0] + row[1])
        for j in (0, 1):
            row[j] = row[j] * (1 - cut) + spare / 2 * min(1, max(0, state[j]))
    actual = candidate.to_numpy()[start:]
    if not np.isfinite(actual).all() or actual.min() < 0 or actual.sum(axis=1).max() > 0.95 + 1e-12:
        raise ValueError("Invalid allocation")
    np.testing.assert_allclose(actual, expected, atol=1e-11, rtol=0, equal_nan=False)
    return {
        "target_rows": len(actual),
        "max_absolute_error": float(np.abs(expected - actual).max()),
    }
