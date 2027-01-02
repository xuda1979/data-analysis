"""Reconstruct the six block-deletion targets without using the proposal code."""

import numpy as np
import pandas as pd

from .. import etf_inputs
from .model import observations
from .verify import ASSETS

START = 504
TOL = 1e-12


def _samples(day):
    # A response ends 44 sessions after its origin, strictly before this refit.
    last = day - 1 - 44
    origins = np.arange(max(126, last - 1007), last + 1)
    yield origins
    # Partition from left to right, giving any extra rows to the earliest blocks.
    size, extra = divmod(len(origins), 4)
    left = int(origins[0])
    for j in range(4):
        right = left + size + int(j < extra) - 1
        # Disjoint outcome windows require 44 sessions between origins.
        retained = origins[(origins <= left - 44) | (origins >= right + 44)]
        if not len(retained) or retained[-1] + 44 >= day:
            raise AssertionError("Invalid deletion window")
        yield retained
        left = right + 1
    if left != last + 1:
        raise AssertionError("Incomplete partition")


def _forecast(x, y, kept, period):
    # Recompute all moments on the retained ETF-origin pairs. Solve the
    # augmented least-squares system directly without the normal equations.
    dim = x.shape[-1]
    design = x[kept].reshape(-1, dim)
    response = y[kept].reshape(-1)
    center = design.mean(axis=0)
    scale = np.maximum(0.05, design.std(axis=0))
    rows = np.vstack(((design - center) / scale, np.eye(dim) * np.sqrt(len(response) / 5)))
    rhs = np.concatenate((response - response.mean(), np.zeros(dim)))
    coef, _, rank, _ = np.linalg.lstsq(rows, rhs, rcond=None)
    if rank != dim:
        raise AssertionError("Incomplete penalized fit")
    return np.einsum("ijk,k->ij", (x[period] - center) / scale, coef)


def _mean5(series):
    # Inputs are zero through the full warmup. Do not reset at refits.
    avg = np.zeros_like(series)
    for lag in range(5):
        avg[START:] += series[START - lag : len(series) - lag] / 5
    return avg


def _streams(xs, y):
    n = len(y)
    raw = np.zeros((n, 5, len(ASSETS) + 1))
    counts = []
    for day in range(START, n, 21):
        period = slice(day, min(day + 21, n))
        for j, kept in enumerate(_samples(day)):
            counts.append(len(kept))
            raw[period, j, :-1] = _forecast(xs["state"], y, kept, period) - _forecast(
                xs["price"], y, kept, period
            )
    if not np.isfinite(raw).all():
        raise ValueError("Nonfinite incremental forecasts")
    return _mean5(raw), counts


def _rebalance(w, pred, method):
    # The last entry uses the residual budget and a neutral forecast.
    balances = [*w.T, np.maximum(0, 0.95 - sum(w.T))]
    updated = np.array(balances, copy=True)
    for source, funds in enumerate(balances):
        demand = {}
        for dest in range(len(balances)):
            if source == dest:
                continue
            delta = pred[:, :, dest] - pred[:, :, source]
            if method == "vote":
                votes = np.count_nonzero(delta[:, 1:] > 0.1 / 3, axis=1)
                edge = delta[:, 0] * (votes / 4)
            else:
                ordered = np.sort(delta, axis=1)
                edge = ordered[:, 0 if method == "weakest" else 1]
            demand[dest] = np.clip(3 * edge - 0.1, 0, 1)
        # No source can redeploy the transfers it receives at this close.
        unit = 0.4 * funds / np.maximum(1, sum(demand.values()))
        for dest, weight in demand.items():
            moved = unit * weight
            updated[source] -= moved
            updated[dest] += moved
    np.testing.assert_allclose(updated.sum(axis=0), 0.95, atol=TOL, rtol=0)
    return updated[:-1].T


def verify(p, e, base, trials):
    """Check every warmup row and every target against the development protocol."""
    clock = etf_inputs.sessions("2017-01-03", "2026-12-24")
    if (
        list(base) != ASSETS
        or not p.index.equals(base.index)
        or not p.index.is_unique
        or not p.index.is_monotonic_increasing
        or not p.loc[clock[0] :].index.equals(clock)
    ):
        raise ValueError("Unaligned inputs or unexpected session clock")
    w = base.loc[clock].to_numpy(dtype=float)
    if not np.isfinite(w).all() or w.min() < -TOL or w.sum(axis=1).max() > 0.95 + TOL:
        raise ValueError("Invalid incumbent targets")
    xs, y = observations(p, e, base, 42)
    pred, counts = _streams(xs, y)
    errors = {}
    for method in ("weakest", "quartile", "vote"):
        plain = _rebalance(w, pred, method)
        smooth = np.maximum(0, w + _mean5(plain - w))
        gross = smooth.sum(axis=1)
        scale = np.flatnonzero(gross > 0.95)
        smooth[scale] *= (0.95 / gross[scale])[:, None]
        smooth[:START] = w[:START]
        for tag, expected in (("plain", plain), ("smooth", smooth)):
            key = f"{method}_{tag}"
            frame = trials[key]
            if list(frame) != ASSETS or not frame.index.equals(base.index):
                raise ValueError(f"Misaligned target panel {key}")
            pd.testing.assert_frame_equal(
                frame.loc[: clock[START - 1]], base.loc[: clock[START - 1]], check_exact=True
            )
            actual = frame.loc[clock].to_numpy(dtype=float)
            if (
                not np.isfinite(actual).all()
                or actual.min() < -TOL
                or actual.sum(axis=1).max() > 0.95 + TOL
            ):
                raise ValueError(f"Infeasible targets {key}")
            np.testing.assert_allclose(
                actual, expected, atol=TOL, rtol=0, equal_nan=False, err_msg=key
            )
            errors[key] = float(np.max(np.abs(actual - expected)))
    if set(trials) != set(errors):
        raise ValueError("Unexpected robust target panels")
    return {
        "rules": len(errors),
        "checked_sessions": len(clock),
        "target_rows": len(clock) * len(errors),
        "first_refit": str(clock[START].date()),
        "last_refit": str(clock[START::21][-1].date()),
        "refit_dates": len(clock[START::21]),
        "ridge_fits": 2 * len(counts),
        "min_training_origins": min(counts),
        "max_training_origins": max(counts),
        "max_weight_error": max(errors.values()),
        "by_rule": errors,
    }
