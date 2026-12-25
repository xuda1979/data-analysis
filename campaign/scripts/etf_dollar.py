"""Separate ETF candidate. Never modify the matched reference or V2."""

import numpy as np

from . import champion_forward


def targets(prices):
    """Evening targets for next session. Use split-adjusted closes only.

    Assign unused budget to positive, volatility-adjusted equity leadership.
    Rising UUP reduces the funded equity and gold positions pro rata.
    """
    w = champion_forward.targets(prices)
    equities = ["SMH", "QQQ"]
    exposed = [*equities, "GLD"]
    sigma = prices.pct_change(fill_method=None).rolling(21).std()
    strength = prices.pct_change(21, fill_method=None) / (sigma * np.sqrt(21))

    growth = strength[equities]
    lead = growth.gt(0) & growth.rank(axis=1, ascending=False, method="first").eq(1)
    fraction = (.25 / (sigma[equities] * np.sqrt(252))).clip(upper=1.)
    recovery = (lead * fraction).rolling(3).mean()
    room = (.95 - w.sum(axis=1)).clip(lower=0.)
    w[equities] += recovery.mul(room, axis=0)

    pressure = strength.UUP.clip(0., 2.).rolling(10).mean() / 4.
    w.UUP += w[exposed].sum(axis=1) * pressure
    w[exposed] = w[exposed].mul(1. - pressure, axis=0)
    return w
