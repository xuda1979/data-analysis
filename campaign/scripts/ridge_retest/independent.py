"""Independent auction retest calculations using explicit adverse excursions."""

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows


def _edge(bars, anchor, length):
    op, high, low, close = (b[["SMH", "XLV", "XLP"]].to_numpy() for b in bars)
    # Events i=21,...,N-3 have both a complete scale and two later ranges.
    start = 21
    mark = {"open": op, "close": close}[anchor][start:-2]
    jump = mark - np.clip(mark, low[start - 1 : -3], high[start - 1 : -3])
    unit = windows((high - low)[:-3], start, axis=0).mean(axis=-1)
    # Walk the adverse move from the anchor. The close anchor excludes its own bar.
    adverse = np.zeros_like(mark)
    for lag in range(int(anchor == "close"), 3):
        ix = slice(start + lag, len(op) - 2 + lag)
        adverse = np.maximum(adverse, np.where(jump > 0, mark - low[ix], high[ix] - mark))
    retraced = np.sign(jump) * np.minimum(adverse, np.abs(jump))
    divisor = np.maximum(unit, np.abs(jump) / 2)

    def pool(values):
        return windows(values / divisor, length, axis=0).sum(axis=-1)

    votes = pool(jump - 2 * retraced) / (2 + pool(np.abs(jump)))
    gap = votes[:, 0] - votes[:, 1:].mean(axis=1)
    return windows(np.clip(gap, -1, 1), 5).mean(axis=1)


def recompute(bars, w, name):
    """Rebuild one label from its parent, preserving the two-session delay."""
    parent, anchor, length, mode = name.split("_")
    if parent not in ("base", "auction") or length not in ("42", "126"):
        raise ValueError(name)
    if not all(b.index.equals(w.index) for b in bars):
        raise ValueError("Unaligned session bars")
    cols = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
    edge = _edge(bars, anchor, int(length))
    # First score is known at event 21 + (length-1) + 2 sessions + 4 smoothing days.
    start = 26 + int(length)
    q = w[cols].to_numpy()[start:].copy()
    reserve = np.maximum(0, 0.95 - q.sum(axis=1))
    if mode in ("insurance", "participate"):
        cut = 0.35 * np.maximum(-edge, 0)
        q[:, 2] += cut * q[:, :2].sum(axis=1)
        q[:, :2] *= 1 - cut[:, None]
        if mode == "participate":
            q[:, 0] += np.minimum(0.20, reserve) * np.maximum(edge, 0)
    elif mode == "rotation":
        move = edge * np.where(edge > 0, q[:, 1], q[:, 0]) / 2
        q[:, 0] += move
        q[:, 1] -= move
    elif mode == "reserve":
        release = q[:, 4] * np.abs(edge) / 4
        q[:, 4] -= release
        recipient = np.where(edge > 0, 0, 2)
        q[np.arange(len(q)), recipient] += release + np.abs(edge) * np.minimum(reserve, 0.15)
    else:
        raise ValueError(name)
    out = w.copy()
    out.loc[w.index[start:], cols] = q
    return out
