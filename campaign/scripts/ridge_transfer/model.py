"""Fit one shared value model to five eligible ETF holdings at a time."""

import numpy as np
import pandas as pd

from .. import champion_etf as etf

NAMES = etf.TRADED
FIRST = pd.Timestamp("2017-01-03")
MODES = ("within", "across", "liquid")


def observations(p, e, base, h):
    """A label at t ends at t+h+2. Returns include earned, unreinvested income."""
    prices = p.loc[FIRST:, NAMES]
    w = base.loc[prices.index, NAMES]
    cash = prices * 0.0
    for day, actions in e.items():
        if day in prices.index:
            for ticker, _, amount in actions:
                cash.at[day, ticker] += amount
    r = (p[NAMES].diff().loc[prices.index] + cash) / p[NAMES].shift().loc[prices.index]
    vol = r.rolling(63).std().clip(lower=0.0025)

    def gain(n):
        return (prices.diff(n) + cash.rolling(n).sum()) / prices.shift(n)

    def z(n):
        return (gain(n) / (np.sqrt(n) * vol)).clip(-3, 3)

    # How much of each move came on days shared with the incumbent portfolio?
    previous = base[NAMES].shift().loc[w.index]
    market = (previous * r).sum(axis=1)
    relative = r.sub(market, axis=0)
    downside = relative.where(market.lt(0), 0.0, axis=0).rolling(21).sum() / (vol * np.sqrt(21))
    technical = [
        z(5),
        z(21),
        z(63),
        z(126),
        np.log(r.rolling(10).std().clip(lower=0.001) / vol),
        downside.clip(-3, 3),
        r.rolling(63).corr(market),
    ]
    # When incumbent allocations move, compare their own behavior against the other assets.
    state = technical + [
        w,
        w - w.rolling(63).mean(),
        w.diff(5),
        w.diff(21),
        w * z(21),
        w.diff(5) * z(5),
        w * downside.clip(-3, 3),
    ]
    # Civil dates only. No future holiday or actual month-end observation is used.
    date = prices.index
    d = date.day.to_numpy()
    boundary = (d <= 5) | (d >= (date.days_in_month.to_numpy() - 5))
    endquarter = (date.month.to_numpy() % 3 == 0) & (d >= 20)
    expiry = (d >= 13) & (d <= 19)
    # Calendar effects are interacted with preceding displacements, not future flows.
    flow = state + [
        f.mul(flag, axis=0)
        for flag in (boundary, endquarter, expiry)
        for f in (w, z(21), z(5), w.diff(5))
    ]
    features = {
        k: np.stack([a.to_numpy() for a in vals], axis=2)
        for k, vals in (("price", technical), ("state", state), ("flow", flow))
    }
    # Two prospective purchase delays. Charge the stress round-trip fee.
    cost = 0.0014
    gross = prices * (1 - cost) + cash.rolling(h).sum()
    net = gross / (prices.shift(h) * (1 + cost)) - 1
    y = ((net.shift(-h - 1) + net.shift(-h - 2)) / (2 * np.sqrt(h) * vol)).clip(-3, 3)
    return features, y.to_numpy()


def predict(x, y, h):
    n, k, m = x.shape
    if not np.isfinite(x[126:]).all() or not np.isfinite(y[126 : n - h - 2]).all():
        raise ValueError("Incomplete predictor or label")
    prediction = np.zeros((n, k))
    for i in range(504, n, 21):
        end = i - h - 2
        sample = slice(max(126, end - 1008), end)
        design = x[sample].reshape(-1, m)
        out = y[sample].reshape(-1)
        mu = design.mean(axis=0)
        scale = np.maximum(design.std(axis=0), 0.05)
        train = (design - mu) / scale
        beta = np.linalg.solve(
            train.T @ train + 0.2 * len(out) * np.eye(m), train.T @ (out - out.mean())
        )
        prediction[i : i + 21] = ((x[i : i + 21] - mu) / scale) @ beta
    return pd.DataFrame(prediction).rolling(5, min_periods=1).mean().to_numpy()


def transfers(target, pred, mode):
    if mode not in MODES:
        raise ValueError(mode)
    if mode == "liquid":
        target = np.column_stack([target, np.maximum(0.95 - target.sum(axis=1), 0.0)])
        pred = np.column_stack([pred, np.zeros(len(pred))])
    edges = np.clip(3 * (pred[:, None, :] - pred[:, :, None]) - 0.1, 0, 1)
    if mode == "within":
        edges[:, :2, 2:] = edges[:, 2:, :2] = 0
    movement = 0.4 * target[:, :, None] * edges / np.maximum(1.0, edges.sum(axis=2, keepdims=True))
    return (target + movement.sum(axis=1) - movement.sum(axis=2))[:, :5]


def proposals(p, e, base):
    for h in (10, 42):
        features, y = observations(p, e, base, h)
        for family, x in features.items():
            signal = predict(x, y, h)
            for mode in MODES:
                w = base.copy()
                w.loc[FIRST:] = transfers(base.loc[FIRST:].to_numpy(), signal, mode)
                yield f"{family}_{h}_{mode}", w
