"""Relative leadership from the signed area of two detrended ETF paths."""

import numpy as np
import pandas as pd


def orientation(x, y, length):
    """Positive for counterclockwise rotation of (driver, log price ratio).

    Subtracting the two mean increments closes each path at its origin.
    Normalize the shoelace sum by its two Cauchy bounds. A degenerate
    path has zero orientation. Missing warmup returns stay undefined.
    """

    def bridge(s):
        steps = np.lib.stride_tricks.sliding_window_view(s.to_numpy(), length)
        steps = steps - steps.mean(axis=1, keepdims=True)
        return steps.cumsum(axis=1)[:, :-1], steps[:, 1:]

    def norm(a):
        return np.sqrt((a * a).sum(axis=1))

    u, du = bridge(x)
    v, dv = bridge(y)
    area = (u * dv - v * du).sum(axis=1)
    bound = norm(u) * norm(dv) + norm(v) * norm(du)
    ratio = area / np.where(bound == 0, 1.0, bound)
    return pd.Series(ratio, index=x.index[length - 1 :]).reindex(x.index).clip(-1, 1)


def family(p, w):
    """Tilt at most a quarter of the source holding, leaving cash unchanged."""
    if not p.index.equals(w.index) or not p.index.is_unique or not p.index.is_monotonic_increasing:
        raise ValueError("Expected aligned trading sessions")
    r = np.log(p).diff()
    defensive = (r.XLV + r.XLP) / 2
    growth = (r.SMH + r.QQQ) / 2
    for name, x, a, b in (
        ("energy", r.XLE - defensive, "SMH", "QQQ"),
        ("rates", r.TLT - r.UUP, "SMH", "QQQ"),
        ("flight", defensive - growth, "GLD", "UUP"),
        ("dollar", r.UUP - defensive, "GLD", "TLT"),
    ):
        # End the historical orientation estimate before the fresh five-day impulse.
        scale = x.rolling(63).std().shift(5) * np.sqrt(5)
        impulse = (x.rolling(5).sum() / scale.where(scale > 0)).clip(-1, 1)
        for length in (21, 63):
            history = orientation(x, r[a] - r[b], length).rolling(63).mean().shift(5)
            edge = (4 * history * impulse).clip(-1, 1).rolling(5).mean()
            source = w[b].where(edge > 0, w[a])
            transfer = (0.25 * edge * source).where(edge.notna(), 0.0)
            out = w.copy()
            out[a] += transfer
            out[b] -= transfer
            yield f"area_{name}_{length}", out
