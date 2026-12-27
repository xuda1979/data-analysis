"""Reconstruct each transfer from raw trailing slices, separately from rule.py."""

import numpy as np


def verify(prices, guard, observed):
    if not (
        guard.index.equals(prices.index)
        and observed.index.equals(prices.index)
        and list(observed) == list(guard) == ["SMH", "QQQ", "GLD", "TLT", "UUP"]
    ):
        raise ValueError("Rotation inputs out of order")
    first = prices.index.get_loc("2016-12-29")
    p = prices[["SMH", "QQQ", "XLP", "XLV", "XLE", "GLD", "UUP"]].to_numpy()
    r = p[1:] / p[:-1] - 1
    start = first - 4 - 62
    relative = []
    signals = []
    for day in range(start, len(p)):
        z = r[day - 1, :5] / r[day - 64 : day - 1, :5].std(axis=0, ddof=1)
        relative.append(int(max(z[:2]) < min(z[2:])) - int(min(z[:2]) > max(z[2:])))
        if day < first - 4:
            continue
        equity = r[day - 63 : day, :2]
        joint = equity.mean(axis=1)
        diff = equity[:, 0] - equity[:, 1]
        tilt = -np.sign(joint) @ diff / (np.sqrt(63) * diff.std(ddof=1))
        losses = np.maximum(-joint, 0.0)
        gold, dollar = r[day - 63 : day, 5:].T
        normalized = gold / np.linalg.norm(gold) - dollar / np.linalg.norm(dollar)
        edge = normalized @ losses / np.linalg.norm(losses)
        safe = p[day, 5] > p[day - 63, 5]
        signals.append(
            (
                0.5 * safe * np.clip(3 * edge, 0, 1),
                0.25 * np.clip(5 * sum(relative[-63:]) / 63, 0, 1),
                np.clip(tilt, -1, 1) / 16,
            )
        )
    expected = guard.to_numpy()[first:].copy()
    for j, row in enumerate(expected):
        hedge, cut, tilt = np.mean(signals[j : j + 5], axis=0)
        row[2] += row[4] * hedge
        row[4] *= 1 - hedge
        if p[first + j, 5] > p[first + j - 63, 5]:
            row[2] += sum(row[:2]) * cut
        row[:2] *= 1 - cut
        amount = tilt * (row[1] if tilt > 0 else row[0])
        row[0] += amount
        row[1] -= amount
    actual = observed.to_numpy()[first:]
    if not np.isfinite(actual).all() or actual.min() < 0 or actual.sum(axis=1).max() > 0.95 + 1e-12:
        raise ValueError("Invalid Rotation allocation")
    np.testing.assert_allclose(actual, expected, atol=1e-11, rtol=0, equal_nan=False)
    return {"target_rows": len(actual), "max_absolute_error": float(abs(actual - expected).max())}
