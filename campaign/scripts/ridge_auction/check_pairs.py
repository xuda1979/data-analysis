"""Independent close-window and opening-range checks for two families."""

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows


def _dispersion(prices, n):
    def premium(gross):
        # Arithmetic mean minus geometric mean equals half the squared
        # distance between the square roots of two gross returns.
        x, y = np.sqrt(gross.T)
        return np.log1p((x - y) ** 2 / (2 * x * y))

    daily = windows(premium(prices[1:] / prices[:-1]), n).sum(axis=-1)
    gross = prices[n:] / prices[:-n]
    endpoint = premium(gross)
    scale = daily + endpoint + 0.0014
    sign = np.sign(gross[:, 0] - gross[:, 1])
    value = sign * (endpoint - daily) * np.sqrt(endpoint / scale) / scale
    return windows(value, 10).mean(axis=-1)


def _outside(bars, n):
    op, hi, lo = (frame[["SMH", "XLV", "XLP"]].to_numpy() for frame in bars[:3])
    prev_low, prev_high = lo[20:-1], hi[20:-1]
    unit = windows((hi - lo)[:-1], 21, axis=0).mean(axis=-1)
    # Signed distance outside the old range, then distance of the nearest
    # intraday extreme to that range. Overlapping ranges have zero survival.
    edge = np.clip(op[21:], prev_low, prev_high)
    opened = op[21:] - edge
    nearest = np.where(opened > 0, lo[21:], hi[21:])
    side = np.sign(opened)
    kept = side * np.maximum(side * (nearest - edge), 0)

    def total(x):
        return windows(np.clip(x / unit, -2, 2), n, axis=0).sum(axis=-1)

    scores = total(kept - (opened - kept)) / (2 + total(np.abs(opened)))
    contrast = scores[:, 0] - scores[:, 1:].mean(axis=1)
    return windows(np.clip(contrast, -1, 1), 5).mean(axis=-1)


def recompute(p, w, bars, name):
    """Rebuild one transfer, preserving full alignment including warmup."""
    group, *args, length = name.split("_")
    n = int(length)
    if n not in (42, 126) or not w.index.equals(p.index):
        raise ValueError("Unexpected window or alignment")
    out = w.copy()
    if group == "disp":
        a, b = (x.upper() for x in args)
        raw = _dispersion(p[[a, b]].to_numpy(), n) / 4
    elif group == "range":
        if not all(x.index.equals(w.index) for x in bars):
            raise ValueError("Misaligned range data")
        a, b = "SMH", "QQQ"
        raw = _outside(bars, n) / 2
    else:
        raise ValueError(name)
    rate = np.pad(raw, (len(w) - len(raw), 0), constant_values=np.nan)
    if group == "disp" or args == ["switch"]:
        transfer = rate * np.where(rate > 0, w[b], w[a])
        out[a] += transfer
        out[b] -= transfer
    elif args == ["add"]:
        out[a] += np.maximum(2 * rate, 0) * np.clip(0.95 - w.sum(axis=1), 0, 0.2)
    elif args in (["cash"], ["gold"]):
        sold = w[[a, b]].to_numpy() * np.maximum(-rate[:, None], 0)
        out[[a, b]] -= sold
        if args == ["gold"]:
            out.GLD += sold.sum(axis=1)
    else:
        raise ValueError(name)
    return out
