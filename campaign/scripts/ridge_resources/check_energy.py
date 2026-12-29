"""Reconstruct energy allocations directly from individual decision dates."""

from math import fsum, sqrt
from statistics import median

import numpy as np
import pandas as pd

from .panel import ASSETS, CLOCK, DECISIONS, HISTORY

ENERGY = ["USO", "UNG"]
COLUMNS = ASSETS + ENERGY
SIGNALS = ("trend", "shock", "cover")
TOL = 1e-12


def _std(r):
    avg = fsum(r) / len(r)
    sigma = sqrt(fsum((x - avg) ** 2 for x in r) / (len(r) - 1))
    if not sigma > 0:
        raise ValueError("Degenerate window")
    return sigma


def _z(r):
    return fsum(r) / (_std(r) * sqrt(len(r)))


def _desired(p, v, n):
    goals = {s: np.zeros((len(DECISIONS), 2)) for s in SIGNALS}
    prices = {s: p[s].to_numpy(dtype=float) for s in ("SMH", "QQQ", "GLD", "TLT", *ENERGY)}
    dollars = {s: prices[s] * v[s].to_numpy(dtype=float) for s in ENERGY}
    for date in CLOCK[::5]:
        k = HISTORY.get_loc(date)
        start = DECISIONS.get_loc(date)
        returns = {
            s: (x[k - n + 1 : k + 1] - x[k - n : k]) / x[k - n : k] for s, x in prices.items()
        }
        risk = (returns["SMH"] + returns["QQQ"]) / 2
        safe = (returns["GLD"] + returns["TLT"]) / 2
        for j, s in enumerate(ENERGY):
            if median(dollars[s][k - 21 : k]) < 25_000_000:
                continue
            r = returns[s]
            trend = _z(r)
            if trend <= 0:
                continue
            scores = {
                "trend": trend,
                "shock": min(trend, _z(r - risk), _z(r - returns[ENERGY[1 - j]])),
                "cover": min(trend, _z(r - safe)),
            }
            cap = 0.05 * min(1.0, 0.015 / _std(r))
            for mode, score in scores.items():
                if score > 0:
                    goals[mode][start : start + 5, j] = cap * min(1.0, score / 2)
    return goals


def _fund(base, goal, policy):
    out = base.copy()
    for i in range(3, len(base)):
        requested = fsum(goal[i])
        if not requested:
            continue
        if policy == "idle":
            room = max(0.0, 0.95 - fsum(base[i]))
            out[i, -2:] = goal[i] * min(1.0, room / requested)
        else:
            out[i] *= 1.0 - requested / 0.95
            out[i, -2:] = goal[i]
    if policy == "rotate":
        out[3:] = (out[1:-2] + out[2:-1] + out[3:]) / 3
    return out


def _panel(frame, label):
    if list(frame) != COLUMNS or not frame.index.equals(DECISIONS):
        raise ValueError(f"Wrong columns or dates for {label}")
    w = frame.to_numpy(dtype=float)
    if not np.isfinite(w).all() or w.min() < -TOL or w.sum(axis=1).max() > 0.95 + TOL:
        raise ValueError(f"Invalid portfolio for {label}")
    return w


def verify(p, v, parents, trials):
    if list(p) != COLUMNS or not CLOCK.equals(DECISIONS[3:]):
        raise ValueError("Unexpected price columns or decision calendar")
    for df in p, v[ENERGY]:
        if not df.index.equals(HISTORY) or not np.isfinite(df).all().all() or (df <= 0).any().any():
            raise ValueError("Invalid price or volume data")
    if set(parents) != {"retest", "increment", "event"} or len(trials) != 36:
        raise ValueError("Incomplete energy comparison")
    errors = {}
    for n in (21, 63):
        goals = _desired(p, v, n)
        for name, parent in parents.items():
            w = _panel(parent, name)
            if w[:, -2:].any():
                raise ValueError("Energy exposure in control")
            for signal, goal in goals.items():
                for policy in ("idle", "rotate"):
                    key = f"{name}_{signal}_{n}_{policy}"
                    observed = _panel(trials[key], key)
                    pd.testing.assert_frame_equal(
                        trials[key].iloc[:3], parent.iloc[:3], check_exact=True
                    )
                    expected = _fund(w, goal, policy)
                    np.testing.assert_allclose(observed, expected, rtol=0, atol=TOL, err_msg=key)
                    errors[key] = float(np.max(np.abs(observed - expected)))
    if set(trials) != set(errors):
        raise ValueError("Energy trial names changed")
    return {
        "target_rows": len(CLOCK) * len(errors),
        "checked_sessions": len(CLOCK),
        "rebalance_dates": len(CLOCK[::5]),
        "max_weight_error": max(errors.values()),
        "by_rule": errors,
    }
