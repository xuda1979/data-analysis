"""One fixed secondary book. It uses Guard's targets and the same eight closes."""

import numpy as np

GROWTH = ["SMH", "QQQ"]
SECTORS = ["XLP", "XLV", "XLE"]


def targets(prices, guard):
    """Apply the two defensive transfers and half of the 12.5% participation tilt."""
    r = prices.pct_change(fill_method=None)
    growth = r[GROWTH].mean(axis=1)
    losses = (-growth).clip(lower=0)
    gold_up = prices.GLD > prices.GLD.shift(63)

    def protection(returns):
        # Downside cosine. The denominator includes all days for each hedge.
        num = (returns * losses).rolling(63).sum()
        den = np.sqrt(returns.pow(2).rolling(63).sum() * losses.pow(2).rolling(63).sum())
        return num / den

    score = (3 * (protection(r.GLD) - protection(r.UUP))).clip(0, 1)
    shift = 0.5 * (score * gold_up).rolling(5).mean() * guard.UUP
    w = guard.copy()
    w.UUP -= shift
    w.GLD += shift

    scaled = r / r.rolling(63).std().shift(1)
    lose = scaled[GROWTH].max(axis=1) < scaled[SECTORS].min(axis=1)
    win = scaled[GROWTH].min(axis=1) > scaled[SECTORS].max(axis=1)
    edge = (lose.astype(float) - win.astype(float)).rolling(63).mean()
    cut = 0.25 * (5 * edge).clip(0, 1).rolling(5).mean()
    w.GLD += w[GROWTH].sum(axis=1) * cut * gold_up
    w[GROWTH] = w[GROWTH].mul(1 - cut, axis=0)

    spread = r.SMH - r.QQQ
    signed = spread.where(growth < 0, 0.0) - spread.where(growth > 0, 0.0)
    tilt = signed.rolling(63).sum() / (spread.rolling(63).std() * np.sqrt(63))
    tilt = tilt.clip(-1, 1).rolling(5).mean()
    move = (w.QQQ * tilt.clip(lower=0) + w.SMH * tilt.clip(upper=0)) / 16
    w.SMH += move
    w.QQQ -= move
    return w
