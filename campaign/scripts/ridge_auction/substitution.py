"""Pair dispersion from the gap between daily and cumulative price relatives."""

import numpy as np


def gap(spread):
    """Log arithmetic/geometric mean ratio for two positive gross returns."""
    # For log return difference x, this is log(cosh(x/2)).
    return np.log1p(2 * np.sinh(spread / 4) ** 2)


def tilt(relative, n):
    """Follow persistent divergence, fade a residual move after recent reversals."""
    end_move = relative.diff(n)
    terminal = gap(end_move)
    daily = gap(relative.diff()).rolling(n).sum().clip(lower=0)
    # Price-only feature. The 14 bp regularizer dampens weak dispersion and
    # stays fixed in all execution tests. The simulator charges actual costs.
    scale = terminal + daily + 0.0014
    contrast = (terminal - daily) / scale
    direction = np.sign(end_move) * np.sqrt(terminal / scale)
    return (direction * contrast).rolling(10).mean()


def family(p, w):
    """Two lookbacks and four pairs, each funded entirely by its donor ETF."""
    for a, b in (("SMH", "QQQ"), ("GLD", "UUP"), ("TLT", "GLD"), ("SMH", "GLD")):
        relative = np.log(p[a]) - np.log(p[b])
        for n in (42, 126):
            fraction = 0.25 * tilt(relative, n).clip(-1, 1)
            delta = w[b] * fraction.clip(lower=0) + w[a] * fraction.clip(upper=0)
            out = w.copy()
            out[a] += delta
            out[b] -= delta
            yield f"disp_{a.lower()}_{b.lower()}_{n}", out
