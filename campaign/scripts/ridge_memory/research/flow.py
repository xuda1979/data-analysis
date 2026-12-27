"""Forecast persistence after cross-asset agreement or disagreement."""

import numpy as np
import pandas as pd

EQ = ["SMH", "QQQ"]


def features(p):
    # Nonlinear signed participation and concentration. A move with few
    # contributors has different persistence from a broad move of equal size.
    r = p.pct_change(fill_method=None)
    z = r / r.rolling(63).std().shift(1)
    g = z[EQ].mean(axis=1)
    sectors = z[["XLP", "XLV", "XLE"]].mean(axis=1)
    flows = pd.concat([g, sectors, g - sectors, z.GLD - z.UUP, z.TLT, z.SMH - z.QQQ], axis=1)
    out = []
    for k in (5, 21, 63):
        total = flows.rolling(k).sum()
        power = flows.pow(2).rolling(k).sum().pow(0.5)
        persistence = (total / power).clip(-3, 3)
        out.extend([persistence, persistence.abs(), (flows.abs().rolling(k).max() / power)])
    return pd.concat(out, axis=1).to_numpy()


def forecasts(p, x, horizon):
    # A fixed price-only training label entering at next close. No label
    # from the registered evaluation can enter a fit.
    funds = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
    history = p.loc[:"2026-12-24", funds]
    gain = history.shift(-1 - horizon) / history.shift(-1) - 1
    vol = history.pct_change(fill_method=None).rolling(63).std()
    y = (gain / (vol * np.sqrt(horizon))).clip(-4, 4).to_numpy()
    result = np.zeros((len(p), 5))
    last = None
    for i in range(1500, len(p)):
        quarter = min(p.index[i], pd.Timestamp("2026-12-24")).to_period("Q")
        if quarter != last:
            last = quarter
            end = i - horizon - 1
            train = x[end - 1260 : end]
            label = y[end - 1260 : end]
            mu, sd = train.mean(0), train.std(0)
            a = (train - mu) / sd
            beta = np.linalg.solve(
                a.T @ a + 1260 * np.eye(a.shape[1]), a.T @ (label - label.mean(0))
            )
        result[i] = ((x[i] - mu) / sd) @ beta
    return pd.DataFrame(result, index=p.index, columns=funds).rolling(5).mean()


def variants(p, events, rotation):
    x = features(p)
    fast, slow = (forecasts(p, x, h) for h in (5, 21))
    for label, forecast in (("fast", fast), ("slow", slow), ("both", (fast + slow) * 0.5)):
        score = forecast.clip(-0.4, 0.4)
        scaled = rotation * (1 + score)
        b = scaled.mul(rotation.sum(axis=1) / scaled.sum(axis=1).replace(0, 1), axis=0)
        yield f"flow_{label}_tilt", b
        room = (0.95 - rotation.sum(axis=1)).clip(lower=0)
        add = (score[EQ] * 3).clip(0, 1).mul(0.5 * room, axis=0)
        b = rotation.copy()
        b[EQ] += add
        yield f"flow_{label}_spare", b
        q = score[EQ].mean(axis=1) - score[["UUP", "GLD"]].mean(axis=1)
        b = rotation.copy()
        change = (q * 2).clip(-0.25, 0.25)
        for src, dst, fraction in [(EQ, ["UUP", "GLD"], -change), (["UUP", "GLD"], EQ, change)]:
            amount = rotation[src].mul(fraction.clip(lower=0), axis=0)
            b[src] -= amount
            b[dst] = b[dst].add(0.5 * amount.sum(axis=1), axis=0)
        yield f"flow_{label}_rotate", b
