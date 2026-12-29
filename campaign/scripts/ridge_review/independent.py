"""Check both funded pair trades from raw price windows and Memory weights."""

import numpy as np


def verify(p, w, candidate):
    """Reconstruct the two signed transfers independently at every decision close."""
    funds = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
    if (
        not p.index.equals(candidate.index)
        or not p.index.equals(w.index)
        or not p.index.is_unique
        or not p.index.is_monotonic_increasing
        or list(w) != funds
        or list(candidate) != funds
    ):
        raise ValueError("Unexpected dates or portfolio columns")
    start = p.index.get_loc("2016-12-29")
    if start < 130:
        raise ValueError("Need 130 prior closes for the first transfer")
    actual = candidate.to_numpy()[start:]
    if not np.isfinite(actual).all() or actual.min() < 0 or actual.sum(axis=1).max() > 0.95 + 1e-12:
        raise ValueError("Invalid allocation")
    expected = w.to_numpy()[start:].copy()
    # Each score uses 63 votes, and each decision averages five scores.
    marks = p[["SMH", "QQQ", "GLD", "UUP", "XLP", "XLV", "XLE"]].to_numpy()
    z = np.empty((len(marks) - start + 66, 7))
    for j, t in enumerate(range(start - 66, len(marks))):
        history = marks[t - 63 : t] / marks[t - 64 : t - 1] - 1
        change = marks[t] / marks[t - 1] - 1
        z[j] = np.clip(change / history.std(axis=0, ddof=1), -3, 3)

    # Score pair differences directly, with four neutral observations.
    growth = (z[:, 0] + z[:, 1]) / 2
    sector = np.sort(z[:, 4:], axis=1)[:, 1]
    pressure = np.clip(-np.column_stack((growth, sector)) - 0.5, 0, 1)
    smh, qqq, gold, dollar = np.clip(z[:, :4], -1, 1).T
    votes = pressure * np.column_stack((gold - dollar, smh - qqq))
    gaps = np.empty((len(actual) + 4, 2))
    for i in range(len(gaps)):
        gaps[i] = votes[i : i + 63].sum(axis=0) / (4 + pressure[i : i + 63].sum(axis=0))

    for i, row in enumerate(expected):
        hedge, growth = gaps[i : i + 5].mean(axis=0)
        for dst, src, edge, cap in ((2, 4, hedge, 0.50), (0, 1, growth, 0.25)):
            size = min(cap, abs(edge)) * row[src if edge > 0 else dst]
            amount = size if edge > 0 else -size
            row[dst] += amount
            row[src] -= amount

    np.testing.assert_allclose(actual, expected, atol=1e-11, rtol=0, equal_nan=False)
    return {
        "target_rows": len(actual),
        "max_absolute_error": float(np.max(np.abs(actual - expected))),
    }
