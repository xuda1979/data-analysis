"""Rebuild all incremental targets from paired refits and ex-date scenarios."""

import numpy as np
import pandas as pd

from .. import etf_inputs
from .model import observations
from .verify import ASSETS, _refit

START = 504
TOL = 2e-12


def _changes(p, e, clock):
    # Use a prior close and credit income only to holders going into the ex-date.
    bars = p.loc["2016-12-30":, ASSETS]
    marks = bars.to_numpy(dtype=float)
    if (
        str(bars.index[0].date()) != "2016-12-30"
        or not bars.index[1:].equals(clock)
        or not np.isfinite(marks).all()
        or marks.min() <= 0
    ):
        raise ValueError("Incomplete downside scenario prices")
    gains = np.diff(marks, axis=0)
    count = 0
    for ex, actions in e.items():
        if clock[0] <= ex <= clock[-1]:
            row = clock.get_loc(ex)
            for symbol, payment, amount in actions:
                if not np.isfinite(amount) or amount <= 0 or payment < ex:
                    raise ValueError("Invalid cash distribution")
                gains[row, ASSETS.index(symbol)] += amount
                count += 1
    return gains / marks[:-1], count


def _downside(moves, weights):
    # Date t uses today's target for all 63 scenarios t, t-1, ..., t-62.
    squares = np.zeros(len(moves) - START)
    for lag in range(63):
        panel = moves[START - lag : len(moves) - lag]
        pnl = (panel * weights[START:]).sum(axis=1)
        negative = pnl < 0
        squares[negative] += pnl[negative] ** 2
    return np.sqrt(squares / 63)


def _transfer(w, state, price, method):
    # Convert forecasts to levels before differencing each ordered pair.
    zero = np.zeros(len(w))
    forecasts = [*state.T, zero]
    added = [*(state - price).T, zero]
    balances = [*w.T, np.maximum(0, 0.95 - sum(w.T))]
    result = np.array(balances, copy=True)
    for source, original in enumerate(balances):
        requests = {}
        for dest in range(len(balances)):
            if source == dest:
                continue
            increment = added[dest] - added[source]
            forecast = forecasts[dest] - forecasts[source]
            if method == "agree":
                score = np.minimum(increment, forecast)
            elif method == "average":
                score = (forecast + increment) / 2
            else:
                score = increment
            requests[dest] = np.clip(3 * score - 0.1, 0, 1)
        # Base funding never includes newly received transfers.
        demand = sum(requests.values())
        unit = 0.4 * original / np.maximum(1, demand)
        for dest, request in requests.items():
            moved = unit * request
            result[source] -= moved
            result[dest] += moved
    np.testing.assert_allclose(result.sum(axis=0), 0.95, rtol=0, atol=TOL)
    return result[:-1].T


def verify(p, e, base, trials):
    """Check all targets, untouched warmup, and the risk bound at every active close."""
    clock = etf_inputs.sessions("2017-01-03", "2026-12-24")
    if (
        not p.index.equals(base.index)
        or not p.index.is_unique
        or not p.index.is_monotonic_increasing
        or list(base) != ASSETS
    ):
        raise ValueError("Invalid reference portfolio or clock")
    moves, actions = _changes(p, e, clock)
    w = base.loc[clock].to_numpy(dtype=float)
    if not np.isfinite(w).all() or w.min() < -TOL or w.sum(axis=1).max() > 0.95 + TOL:
        raise ValueError("Invalid incumbent weight")
    limit = _downside(moves, w)
    errors, reduced, fits = {}, {}, {}
    excess = 0.0
    for h in (10, 42):
        xs, y = observations(p, e, base, h)
        state, fits[f"state_{h}"] = _refit(xs["state"], y, h)
        price, fits[f"price_{h}"] = _refit(xs["price"], y, h)
        for method in ("agree", "average", "difference"):
            key = f"{method}_{h}"
            free = _transfer(w, state, price, method)
            risk = _downside(moves, free)
            idx = np.flatnonzero(risk > limit)
            bounded = free.copy()
            bounded[START + idx] *= (limit[idx] / risk[idx])[:, None]
            reduced[key] = int(np.count_nonzero(risk > limit + TOL))
            for tag, expected in (("free", free), ("bounded", bounded)):
                rule = f"{key}_{tag}"
                frame = trials[rule]
                if not frame.index.equals(p.index) or list(frame) != ASSETS:
                    raise ValueError(f"Misaligned proposal {rule}")
                pd.testing.assert_frame_equal(
                    frame.loc[: clock[START - 1]], base.loc[: clock[START - 1]], check_exact=True
                )
                actual = frame.loc[clock].to_numpy(dtype=float)
                if (
                    not np.isfinite(actual).all()
                    or actual.min() < -TOL
                    or actual.sum(axis=1).max() > 0.95 + TOL
                ):
                    raise ValueError(f"Infeasible target {rule}")
                np.testing.assert_allclose(
                    actual, expected, rtol=0, atol=TOL, equal_nan=False, err_msg=rule
                )
                errors[rule] = float(np.max(np.abs(actual - expected)))
                if tag == "bounded":
                    violation = float(np.max(_downside(moves, actual) - limit))
                    if violation > TOL:
                        raise AssertionError(f"Downside limit exceeded in {rule}")
                    excess = max(excess, violation)
    if set(errors) != set(trials):
        raise ValueError("Unexpected incremental rules")
    return {
        "rules": len(errors),
        "checked_sessions": len(clock),
        "first_refit": str(clock[START].date()),
        "refits": fits,
        "cash_events": actions,
        "unbounded_days_above_limit_plus_tolerance": reduced,
        "max_excess_downside": excess,
        "max_abs_weight_error": max(errors.values()),
        "by_rule": errors,
    }
