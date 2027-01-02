"""Rebuild signed-area overlays from log levels and straight-line chords."""

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view


def recompute(p, w, name):
    """Reconstruct one rotation on every close, keeping prior warmup unchanged."""
    tag, driver, width = name.split("_")
    if tag != "area" or width not in ("21", "63") or not p.index.equals(w.index):
        raise ValueError("Invalid signed-area rule or misaligned dates")
    n = int(width)
    levels = np.log(p)
    sector = (levels.XLP + levels.XLV) / 2
    series, a, b = {
        "energy": (levels.XLE - sector, "SMH", "QQQ"),
        "rates": (levels.TLT - levels.UUP, "SMH", "QQQ"),
        "flight": (sector - (levels.SMH + levels.QQQ) / 2, "GLD", "UUP"),
        "dollar": (levels.UUP - sector, "GLD", "TLT"),
    }[driver]

    def residual(values):
        path = sliding_window_view(values, n + 1)
        chord = (path[:, -1:] - path[:, :1]) * np.linspace(0, 1, n + 1)
        return (path - path[:, :1]) - chord

    def size(x):
        return np.linalg.norm(x, axis=1)

    x = series.to_numpy()
    u, v = residual(x), residual((levels[a] - levels[b]).to_numpy())
    signed = (u[:, :-1] * v[:, 1:] - u[:, 1:] * v[:, :-1]).sum(axis=1)
    u, v = u[:, 1:], v[:, 1:]
    bound = size(u[:, :-1]) * size(np.diff(v)) + size(v[:, :-1]) * size(np.diff(u))
    area = np.divide(signed, bound, out=np.zeros_like(signed), where=bound > 0)
    # The earliest 63 complete polygons end at n + 62. Reserve five fresh moves.
    first = n + 62 + 5
    history = sliding_window_view(area[:-5], 63).mean(axis=1)
    changes = np.diff(x[first - 68 : -5])
    scale = sliding_window_view(changes, 63).std(axis=1, ddof=1) * np.sqrt(5)
    move = x[first:] - x[first - 5 : -5]
    shock = np.divide(move, scale, out=np.zeros_like(move), where=scale > 0)
    strength = np.clip(4 * history * np.clip(shock, -1, 1), -1, 1)
    fraction = np.zeros(len(w))
    fraction[first + 4 :] = sliding_window_view(strength, 5).mean(axis=1) / 4

    result = w.copy()
    transfer = np.maximum(fraction, 0) * w[b] + np.minimum(fraction, 0) * w[a]
    result[a] += transfer
    result[b] -= transfer
    return result
