"""Compare the subsequent payoff to buying on a target change versus waiting."""

import numpy as np


def advantage(p, w, horizon):
    # Event at s, first possible purchase s+1, delayed purchase s+1+h.
    # A positive vote means the earlier action paid its round trip costs.
    r = p[w.columns].pct_change(fill_method=None)
    old = w.diff().shift(horizon + 1)
    scale = r.rolling(63).std().shift(horizon + 1) * np.sqrt(horizon)
    payoff = p[w.columns].pct_change(horizon, fill_method=None)
    mark = (np.sign(old) * payoff - 0.0014) / scale
    strength = (old.abs() / 0.08).clip(0, 1)
    edge = (mark.clip(-1, 1) * strength).rolling(252).sum()
    return (edge / (10 + strength.rolling(252).sum())).rolling(5).mean()


def family(p, w):
    for n in (5, 21):
        s = advantage(p, w, n)
        # Interpolate the complete book to keep every transfer self-financing.
        active = w.diff().abs()
        penalty = (-4 * s).clip(0, 1)
        for label, cols in (("growth", ["SMH", "QQQ"]), ("all", list(w))):
            cost = (penalty[cols] * active[cols]).sum(axis=1)
            alpha = (cost / (0.04 + active.sum(axis=1))).clip(0, 0.5)
            yield f"wait_{label}_{n}", w + (w.shift() - w).mul(alpha, axis=0)
        for a, b in (("SMH", "QQQ"), ("GLD", "UUP")):
            # Adjust within the pair based on which historical position
            # changes most often benefited from prompt implementation.
            spread = (s[a] - s[b]).clip(-0.25, 0.25)
            move = spread.clip(lower=0) * w[b] + spread.clip(upper=0) * w[a]
            out = w.copy()
            out[a] += move
            out[b] -= move
            yield f"wait_{a.lower()}_{n}", out
