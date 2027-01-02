"""Cross-check a switch by dropping different blocks of its training history."""

import numpy as np
import pandas as pd

from . import model

RULES = ("weakest", "quartile", "vote")
NAMES = [f"{rule}_{tag}" for rule in RULES for tag in ("plain", "smooth")]
H = 42


def subsets(i):
    end = i - H - 2
    pool = np.arange(max(126, end - 1008), end)
    yield pool
    for drop in np.array_split(pool, 4):
        yield pool[(pool < drop[0] - H - 1) | (pool > drop[-1] + H + 1)]


def estimates(x, y):
    n, k, m = x.shape
    out = np.zeros((5, n, k))
    for i in range(504, n, 21):
        for j, rows in enumerate(subsets(i)):
            train = x[rows].reshape(-1, m)
            labels = y[rows].ravel()
            mu = train.mean(axis=0)
            scale = train.std(axis=0).clip(0.05)
            z = (train - mu) / scale
            beta = np.linalg.solve(
                z.T @ z + 0.2 * len(z) * np.eye(m), z.T @ (labels - labels.mean())
            )
            out[j, i : i + 21] = ((x[i : i + 21] - mu) / scale) @ beta
    if not np.isfinite(out).all():
        raise ValueError("Incomplete walk-forward forecast")
    return np.stack([pd.DataFrame(r).rolling(5, min_periods=1).mean().to_numpy() for r in out])


def proposals(p, e, base):
    xs, y = model.observations(p, e, base, H)
    forecast = estimates(xs["state"], y) - estimates(xs["price"], y)
    forecast = np.pad(forecast, ((0, 0), (0, 0), (0, 1)))
    spreads = forecast[:, :, None, :] - forecast[:, :, :, None]
    ranked = np.sort(spreads, axis=0)
    vote = spreads[0] * (spreads[1:] > 0.1 / 3).mean(axis=0)
    w = base.loc[model.FIRST :].to_numpy()
    budget = np.column_stack([w, (0.95 - w.sum(axis=1)).clip(0)])
    for rule, score in zip(RULES, [ranked[0], ranked[1], vote], strict=True):
        demand = np.clip(3 * score - 0.10, 0, 1)
        flow = 0.4 * budget[:, :, None] * demand / np.maximum(1, demand.sum(axis=2, keepdims=True))
        raw = (budget + flow.sum(axis=1) - flow.sum(axis=2))[:, :5]
        delta = pd.DataFrame(raw - w).rolling(5, min_periods=1).mean().to_numpy()
        smooth = np.maximum(0, w + delta)
        smooth /= np.maximum(1, smooth.sum(axis=1, keepdims=True) / 0.95)
        for tag, target in (("plain", raw), ("smooth", smooth)):
            t = base.copy()
            t.loc[model.FIRST :] = np.concatenate([w[:504], target[504:]])
            yield f"{rule}_{tag}", t
