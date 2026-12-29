"""Look for successful retests of a rolling high, with a measure of depth and duration."""

import numpy as np


def repair(p, horizon, days):
    # Dollar distance recovered since the worst drawdown in the last month.
    peak = p.rolling(horizon).max()
    risk = p.pct_change(fill_method=None).rolling(63).std().shift(1)
    draw = np.log(peak / p)
    depth = draw.rolling(days).max()
    # Credit only recoveries with gains in actual price. A rolling high expiring
    # is insufficient to claim progress. Ignore shallow, routine moves.
    bounce = np.log(p / p.rolling(days).min())
    healed = np.minimum(bounce, depth - draw).clip(lower=0)
    strong = (healed / (risk * np.sqrt(days))).clip(0, 1)
    failed = (draw / (risk * np.sqrt(days))).clip(0, 1)
    return (strong - failed).rolling(5).mean()


def family(p, w):
    growth = ["SMH", "QQQ"]
    for n, h in [(21, 10), (63, 21)]:
        s = repair(p, n, h)
        prefix = f"recover_{n}_"
        g = s[growth].min(axis=1)
        other = s[["XLP", "XLV", "XLE"]].median(axis=1)
        out = w.copy()
        out.SMH += (0.95 - w.sum(axis=1)).clip(0, 0.2) * g.clip(0, 1)
        yield prefix + "idle", out
        out = w.copy()
        swap = 0.5 * w.UUP * (s.GLD - s.UUP).clip(0, 1)
        out.GLD += swap
        out.UUP -= swap
        yield prefix + "gold", out
        out = w.copy()
        swap = 0.25 * w.UUP * (g - s.UUP).clip(0, 1)
        out.SMH += swap
        out.UUP -= swap
        yield prefix + "growth", out
        out = w.copy()
        cut = 0.35 * (other - g).clip(0, 1)
        out[growth] = w[growth].mul(1 - cut, axis=0)
        out.GLD += w[growth].sum(axis=1) * cut * (s.GLD > 0)
        yield prefix + "cut", out
        out = w.copy()
        edge = (s.SMH - s.QQQ).clip(-1, 1)
        swap = 0.50 * (w.QQQ * edge.clip(lower=0) + w.SMH * edge.clip(upper=0))
        out.SMH += swap
        out.QQQ -= swap
        yield prefix + "tilt", out
