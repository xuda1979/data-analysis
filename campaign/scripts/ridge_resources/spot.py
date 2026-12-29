"""Spot market events inform US-listed holdings. No digital asset positions."""

import numpy as np
import pandas as pd

from .panel import CLOCK

PARENTS = ["retest", "increment", "metal"]
METHODS = ["common", "relative", "reversal"]
NAMES = [
    f"{b}_{name}_{h}_{action}"
    for h in (1, 7)
    for name in METHODS
    for b in PARENTS
    for action in ("cut", "both")
]


def signals(marks, h):
    # A disagreement or absence at either end invalidates the entire event.
    ok = marks.notna().all(axis=1)
    for coin in ("BTC", "ETH"):
        pair = marks.filter(like="_" + coin)
        ok &= pair.max(axis=1) <= 1.005 * pair.min(axis=1)
    change = np.log(marks / marks.shift(h))
    relative = (
        change[["Bitstamp_ETH", "Gemini_ETH"]].to_numpy()
        - change[["Bitstamp_BTC", "Gemini_BTC"]].to_numpy()
    )
    consistent = ok & ok.shift(h, fill_value=False)
    for name, frame in zip(
        METHODS, [change, pd.DataFrame(relative, index=marks.index), -change], strict=True
    ):
        agreed = frame.min(axis=1).clip(lower=0) + frame.max(axis=1).clip(upper=0)
        magnitude = ((abs(agreed) / np.sqrt(h) - 0.02) / 0.06).clip(0, 1)
        pulse = (np.sign(agreed) * magnitude).where(consistent, 0)
        yield name, pulse.reindex(CLOCK, fill_value=0.0).rolling(5, min_periods=1).sum() / 5


def proposals(marks, parents):
    for h in (1, 7):
        for name, score in signals(marks, h):
            for b in PARENTS:
                frame = parents[b]
                change = score.loc[frame.index[3:]]
                growth = frame.loc[change.index, ["SMH", "QQQ"]]
                pair = growth.sum(axis=1)
                spare = (0.95 - frame.loc[change.index].sum(axis=1)).clip(lower=0)
                added = spare.div(pair.where(pair > 0, 1)) * 0.30 * change.clip(lower=0)
                reduced = 1 + 0.30 * change.clip(upper=0)
                for action, sizing in (("cut", reduced), ("both", reduced + added)):
                    out = frame.copy()
                    out.loc[change.index, growth.columns] = growth.mul(sizing, axis=0)
                    yield f"{b}_{name}_{h}_{action}", out
