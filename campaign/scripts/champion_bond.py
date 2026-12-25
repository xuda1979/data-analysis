"""Audit GOAL100 a6r7, a constant-duration two-year Treasury return proxy.

DGS2 is a yield series. This linear approximation omits convexity and actual
bond rolls. The 4.5% borrowing assumption is the campaign financing rate.
All carry and financing accrue per observation on the existing 252-day basis.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DGS2 = ROOT / "tools/quant/hedge_fund_strats/data_fred_new/DGS2.csv"
FROZEN = ROOT / "campaign/agents/E1_20yspan/sleeves/E1_a6r7_bond2y_trend_1990.csv"
FEE = 6.4e-4
FINANCE = 0.045


def _yields():
    data = pd.read_csv(DGS2, index_col="date", parse_dates=True)["value"]
    if (not isinstance(data.index, pd.DatetimeIndex) or not data.index.is_unique
            or not data.index.is_monotonic_increasing or not np.isfinite(data).all()):
        raise ValueError("Expected finite DGS2 yields with strictly increasing dates")
    # This source is in percentage points. The first mark fixes the rebalance cadence.
    return data.loc["1990-01-02":"2026-08-27"] / 100.0


def _unit(mark, info_lag):
    """Sample the 378-observation trend every 42 marks and hold from next row."""
    signal = (mark.rolling(378).mean() > 0).astype(float).shift(info_lag, fill_value=0)
    targets = signal.iloc[::42].reindex(mark.index).ffill()
    return targets.shift(1).iloc[1:]


def _scale(net, info_lag):
    sigma = net.expanding(60).std().shift(1 + info_lag)
    return (0.12 / np.sqrt(252) / sigma).clip(0, 5).fillna(0)


def bond_replay_errors():
    """Replicate the historical end-yield carry, 6 bp fees and free leverage."""
    y = _yields()
    mark = (-1.9 * y.diff() + y / 252).iloc[1:]
    unit = _unit(mark, 0)
    net = unit * mark.loc[unit.index] - 0.0006 * unit.diff().abs().fillna(0)
    replay = net * _scale(net, 0)
    saved = pd.read_csv(FROZEN, index_col="date", parse_dates=True)["ret"]
    if not replay.index.equals(saved.index) or not np.isfinite(saved).all():
        raise ValueError("Invalid sealed a6r7 history")
    error = float((replay - saved).abs().max())
    if not error < 1e-12:
        raise ValueError(f"a6r7 sealed replay failed ({error:.3g})")
    return {"a6r7": error}


def _ledger(yields, info_lag):
    # The entry yield accrues carry. The exit yield determines the price move.
    mark = (-1.9 * yields.diff() + yields.shift(1) / 252).iloc[1:]
    unit = _unit(mark, info_lag)
    move = mark.loc[unit.index]
    base = unit * move - FEE * unit.diff().abs().fillna(0)
    exposure = unit * _scale(base, info_lag)
    cost = FEE * exposure.diff().abs().fillna(0)
    # The sleeve borrows even when the outer capital weights sum to one.
    financing = (exposure - 1).clip(lower=0) * FINANCE / 252
    net = exposure * move - cost - financing
    return pd.DataFrame({"exposure": exposure, "cost": cost, "financing": financing, "ret": net})


def corrected_bond(info_lag=1):
    """Net returns by exit date. Lag counts observed quotes before entry."""
    if isinstance(info_lag, bool) or not isinstance(info_lag, (int, np.integer)) or info_lag < 0:
        raise ValueError("info_lag must be a nonnegative integer")
    y = _yields()
    if len(y) < 378 + info_lag + 2:
        raise ValueError("Insufficient a6r7 history")
    return {"a6r7": _ledger(y, info_lag)["ret"]}
