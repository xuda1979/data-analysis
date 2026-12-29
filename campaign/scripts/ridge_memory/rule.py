"""Transfer existing Rotation allocations using the survival of large moves."""

import numpy as np

GROWTH = ["SMH", "QQQ"]
SECTORS = ["XLP", "XLV", "XLE"]


def memory(p, age_limit=10, threshold=1.0, smooth=5):
    """After a large change, stop counting it at its first full reversal."""
    prior = p.shift(1)
    ret = p.pct_change(fill_method=None)
    z = ret / ret.rolling(63).std().shift(1)
    score = np.sign(z) * (z.abs() - threshold).clip(0, 1)
    state = 0
    for age in range(1, age_limit + 1):
        origin = prior.shift(age)
        jump = p.shift(age) - origin
        alive = ((jump > 0) & (p.rolling(age).min() > origin)) | (
            (jump < 0) & (p.rolling(age).max() < origin)
        )
        remaining = ((p - origin) / jump.where(jump != 0, 1)).clip(0, 1)
        state += score.shift(age) * alive * remaining
    return state.rolling(smooth).mean()


def targets(p, rotation):
    """Form next-session targets. No fitting, distribution forecast or future data."""
    return _positions(p, rotation)


def _positions(
    p,
    rotation,
    *,
    age_limit=10,
    threshold=1.0,
    smooth=5,
    brake=0.50,
    gold_share=0.50,
    chip_share=0.25,
    budget=0.20,
):
    """The research diagnostics perturb one setting at a time outside the frozen runner."""
    w = rotation.copy()
    hit = p > p.rolling(63).max().shift(1)
    count = hit.rolling(21).sum()
    gold = ((count.GLD - count.UUP) / 5).clip(0, 1).rolling(5).mean()
    growth = ((count[GROWTH].min(axis=1) - count.UUP) / 5).clip(0, 1).rolling(5).mean()
    gld = gold_share * w.UUP * gold
    w.UUP -= gld
    w.GLD += gld
    chips = chip_share * w.UUP * growth
    w.UUP -= chips
    w.SMH += chips

    edge = memory(p[GROWTH + SECTORS], age_limit, threshold, smooth)
    disadvantage = edge[SECTORS].mean(axis=1) - edge[GROWTH].mean(axis=1)
    cut = brake * disadvantage.clip(0, 1)
    released = w[GROWTH].sum(axis=1) * cut
    w[GROWTH] = w[GROWTH].mul(1 - cut, axis=0)
    w.GLD += released * (p.GLD > p.GLD.shift(63))
    # Only the original idle budget is eligible. A cut cannot fund an immediate re-entry.
    spare = (0.95 - rotation.sum(axis=1)).clip(0, budget)
    w[GROWTH] += edge[GROWTH].clip(0, 1).mul(0.5 * spare, axis=0)
    return w
