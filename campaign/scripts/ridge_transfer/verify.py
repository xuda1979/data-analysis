"""Verify the regression and portfolio step of the development transfer study.

The input features and origin-indexed labels are supplied by observations().
No orders, portfolio returns or performance statistics are computed here.
"""

import numpy as np
import pandas as pd

from .. import etf_inputs

ASSETS = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
KINDS = ("price", "state", "flow")
MODES = ("within", "across", "liquid")
HORIZONS = (10, 42)


def _refit(x, y, horizon):
    """Solve the regularized least-squares problem without a Gram matrix."""
    n, m, dim = x.shape
    if (n, m) != y.shape or m != len(ASSETS) or not dim:
        raise ValueError("Unexpected observation dimensions")
    raw = np.zeros_like(y, dtype=np.float64)
    fits = 0
    for day in range(504, n, 21):
        # Last eligible outcome is the previous close. Walk backward from
        # that outcome to its origin, including two sessions before entry.
        last = day - 1 - horizon - 2
        first = max(126, last - 1007)
        origins = np.arange(first, last + 1)
        if not (1 <= len(origins) <= 1008 and origins[-1] + horizon + 2 == day - 1):
            raise AssertionError("Incorrect label cutoff")

        # Stack five symbols for each training origin with one grand intercept.
        training = x[origins].reshape(-1, dim)
        target = y[origins].reshape(-1)
        if not np.isfinite(training).all() or not np.isfinite(target).all():
            raise ValueError("Nonfinite observations in the fit")
        mu = training.mean(axis=0)
        scale = np.maximum(training.std(axis=0, ddof=0), 0.05)
        augmented = np.vstack(((training - mu) / scale, np.eye(dim) * np.sqrt(0.2 * len(target))))
        rhs = np.pad(target - target.mean(), (0, dim))
        coef, _, rank, _ = np.linalg.lstsq(augmented, rhs, rcond=None)
        if rank != dim:
            raise ValueError("Unexpected rank in penalized design")
        # The grand target level is deliberately absent from the forecasts.
        stop = min(day + 21, n)
        raw[day:stop] = np.einsum("ijk,k->ij", (x[day:stop] - mu) / scale, coef)
        fits += 1
    if not np.isfinite(raw).all():
        raise ValueError("Nonfinite predictions")
    # Explicit trailing slices keep the first four predictions diluted by
    # pre-launch zeros. Carry all predictions through the next refit.
    avg = np.zeros_like(raw)
    for lag in range(5):
        avg[lag:] += raw[: n - lag] / 5.0
    return avg, fits


def _rebalance(w, pred, mode):
    """Sum flows from the original balances before applying any of them."""
    if mode == "liquid":
        w = np.column_stack((w, 0.95 - w.sum(axis=1)))
        pred = np.column_stack((pred, np.zeros(len(pred))))
    groups = ((0, 1), (2, 3, 4)) if mode == "within" else (range(w.shape[1]),)
    transfers = np.zeros_like(w)
    for group in groups:
        for source in group:
            destinations = [dest for dest in group if dest != source]
            demand = [
                np.clip(3.0 * (pred[:, dest] - pred[:, source]) - 0.1, 0.0, 1.0)
                for dest in destinations
            ]
            available = 0.4 * w[:, source] / np.maximum(1.0, sum(demand))
            for dest, need in zip(destinations, demand, strict=True):
                flow = available * need
                transfers[:, source] -= flow
                transfers[:, dest] += flow
    np.testing.assert_allclose(transfers.sum(axis=1), 0, atol=1e-14, rtol=0)
    return (w + transfers)[:, : len(ASSETS)]


def verify(p, e, base, proposals):
    """Independently check all 18 proposal panels and return audit diagnostics."""
    from .model import observations

    clock = etf_inputs.sessions("2017-01-03", "2026-12-24")
    if (
        list(base) != ASSETS
        or not base.index.equals(p.index)
        or not p.index.is_unique
        or not p.index.is_monotonic_increasing
        or not base.loc[clock[0] :].index.equals(clock)
    ):
        raise ValueError("Expected the full aligned development panel")
    warmup = len(base) - len(clock)
    w = base.iloc[warmup:].to_numpy(dtype=float, copy=True)
    names = {f"{kind}_{h}_{mode}" for h in HORIZONS for kind in KINDS for mode in MODES}
    if set(proposals) != names:
        raise ValueError("Missing or unexpected transfer rules")
    errors = {}
    counts = {}
    for h in HORIZONS:
        xs, y = observations(p, e, base, h)
        y = np.asarray(y, dtype=np.float64)
        if y.shape != w.shape or set(xs) != set(KINDS):
            raise ValueError("Unexpected response panel or feature families")
        for kind in KINDS:
            pred, fits = _refit(np.asarray(xs[kind], dtype=np.float64), y, h)
            counts[f"{kind}_{h}"] = fits
            for mode in MODES:
                key = f"{kind}_{h}_{mode}"
                observed = proposals[key]
                if not observed.index.equals(p.index) or list(observed) != ASSETS:
                    raise ValueError(f"Misaligned proposal {key}")
                pd.testing.assert_frame_equal(
                    observed.iloc[:warmup], base.iloc[:warmup], check_exact=True
                )
                actual = observed.iloc[warmup:].to_numpy(dtype=float)
                if (
                    not np.isfinite(actual).all()
                    or actual.min() < -2e-12
                    or actual.sum(axis=1).max() > 0.95 + 2e-12
                ):
                    raise ValueError(f"Invalid transfer targets {key}")
                target = _rebalance(w, pred, mode)
                np.testing.assert_allclose(
                    actual, target, rtol=0.0, atol=2e-12, equal_nan=False, err_msg=key
                )
                errors[key] = float(np.max(np.abs(actual - target)))
    return {
        "checked_sessions": len(clock),
        "first_refit": str(clock[504].date()),
        "last_refit": str(clock[504::21][-1].date()),
        "refits": counts,
        "max_abs_weight_error": max(errors.values()),
        "by_rule": errors,
    }
