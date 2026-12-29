"""Price discovery that lasts past two closing auctions."""

import numpy as np

from ..ridge_auction import support

LEADERS = {
    "area": "area_dollar_63",
    "range": "range_gold_42",
    "retain": "retain_defense_3",
    "wait": "wait_all_21",
}
PARENT = "joint_63_split_cash"
GROWTH = ["SMH", "QQQ"]
MODES = ("insurance", "participate", "rotation", "reserve")


def auction(p, response, bars):
    """Fixed highest standard Sharpe diagnostic from the completed auction study."""
    return dict(support.proposals(p, response, bars, LEADERS))[PARENT]


def pressure(bars, anchor, window):
    """Credit an excursion only after the next two full sessions are observed."""
    op, high, low, close = bars
    mark = {"open": op, "close": close}[anchor]
    ceiling = high.shift(1)
    floor = low.shift(1)
    up = (mark - ceiling).clip(lower=0)
    down = (floor - mark).clip(lower=0)
    # A full return into yesterday's range removes the whole excursion.
    # For a close anchor, only subsequent lows/highs are eligible.
    count = 3 if anchor == "open" else 2
    raised = (low.rolling(count).min() - ceiling.shift(2)).clip(lower=0)
    lowered = (floor.shift(2) - high.rolling(count).max()).clip(lower=0)
    held = np.minimum(up.shift(2), raised) - np.minimum(down.shift(2), lowered)
    direction = (up - down).shift(2)
    unit = (high - low).rolling(21).mean().shift(3)
    size = (direction.abs() / unit).clip(upper=2)
    # A held dollar votes for the original direction. A lost dollar votes against it.
    fraction = (2 * held - direction) / direction.abs().where(direction != 0, 1)
    score = (size * fraction).rolling(window).sum() / (2 + size.rolling(window).sum())
    contrast = score.SMH - (score.XLP + score.XLV) / 2
    return contrast.clip(-1, 1).rolling(5).mean()


def overlay(w, edge, mode):
    out = w.copy()
    good = edge.clip(lower=0)
    bad = (-edge).clip(lower=0)
    if mode in ("insurance", "participate"):
        move = w[GROWTH].mul(0.35 * bad, axis=0)
        out[GROWTH] -= move
        out.GLD += move.sum(axis=1)
        if mode == "participate":
            out.SMH += (0.95 - w.sum(axis=1)).clip(0, 0.2) * good
    elif mode == "rotation":
        # Reassign growth within its sleeve. No change in total exposure.
        move = 0.5 * (good * w.QQQ - bad * w.SMH)
        out.SMH += move
        out.QQQ -= move
    elif mode == "reserve":
        # Release part of the dollar hedge or spare budget to the confirmed side.
        funded = 0.25 * w.UUP
        capacity = funded + (0.95 - w.sum(axis=1)).clip(0, 0.15)
        out.UUP -= funded * (good + bad)
        out.SMH += capacity * good
        out.GLD += capacity * bad
    else:
        raise ValueError(mode)
    return out


def proposals(p, response, bars):
    parents = {"base": response, "auction": auction(p, response, bars)}
    for anchor in ("open", "close"):
        for window in (42, 126):
            s = pressure(bars, anchor, window)
            for tag, parent in parents.items():
                for mode in MODES:
                    yield f"{tag}_{anchor}_{window}_{mode}", overlay(parent, s, mode)
