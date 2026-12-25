"""Audit the two GOAL100 Henry Hub sleeves from the repository's DHHNGSP marks.

The corrected series are spot proxies. A lag in observations is a sensitivity
assumption, not evidence of publication times, executable fills or futures roll.
Only actual quotes form intervals, so a Friday trade can settle on Tuesday.
"""
from pathlib import Path

import numpy as np
import pandas as pd

AGENTS = Path(__file__).resolve().parents[1] / "agents"
RAW_GAS = AGENTS / "A3_xs_quality/r7_data/DHHNGSP.csv"
SLEEVES = {
    "C5ng": "E1_C5ng_weekday_prem.csv",
    "C5ngsum": "E1_C5ng_summer_weekday.csv",
}
FEE = 6.4e-4


def _prices():
    raw = pd.read_csv(RAW_GAS, index_col="observation_date", parse_dates=True)["DHHNGSP"]
    if not raw.index.is_unique or not raw.index.is_monotonic_increasing:
        raise ValueError("DHHNGSP dates must be strictly increasing")
    # Blank holiday records are not observations. The last sealed trade
    # (2026-08-24) uses the 2026-08-25 mark.
    prices = raw.loc[:"2026-08-25"].dropna().rename_axis("date")
    if prices.empty or not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("Invalid DHHNGSP price")
    return prices


def _signal(prices, name, info_lag):
    """Signed unit position at entry. The weekday and month are known in advance."""
    dates = prices.index
    pos = pd.Series(0.0, index=dates)
    pos[dates.dayofweek.isin([2, 3])] = -1.0
    pos[dates.dayofweek == 4] = 1.0
    if name == "C5ngsum":
        pos[~dates.month.isin(range(4, 11))] = 0.0
    move = np.log(prices).diff()
    shock = move.abs() > 2.5 * move.rolling(90).std().shift(1)
    return pos.mask(shock.shift(info_lag, fill_value=False), 0.0)


def _scale(net):
    return (0.10 / (net.expanding(60).std() * np.sqrt(252))).clip(upper=3.0)


def _gas_ledger(prices, name, info_lag):
    """Row t settles the position chosen at t−1 using prices through t−1−lag."""
    unit = _signal(prices, name, info_lag).shift(1)
    move = prices.pct_change(fill_method=None)
    # Estimate risk on the unscaled net path. Even at zero publication lag,
    # the volatility estimate excludes the interval being sized.
    unit_net = unit * move - FEE * (unit - unit.shift(1).fillna(0)).abs()
    scale = _scale(unit_net).shift(1 + info_lag)
    exposure = (unit * scale).dropna()
    # Charge entry from cash, exits, flips and changes in scale.
    cost = FEE * (exposure - exposure.shift(1, fill_value=0)).abs()
    net = exposure * move.loc[exposure.index] - cost
    return pd.DataFrame({"exposure": exposure, "cost": cost, "ret": net})


def corrected_gas(info_lag=1):
    """Return simple net returns by exit date. Lag counts quotes before entry."""
    if isinstance(info_lag, bool) or not isinstance(info_lag, (int, np.integer)) or info_lag < 0:
        raise ValueError("info_lag must be a nonnegative integer")
    prices = _prices()
    result = {n: _gas_ledger(prices, n, info_lag)["ret"] for n in SLEEVES}
    if any(s.empty or not np.isfinite(s).all() for s in result.values()):
        raise ValueError("Insufficient or invalid gas history")
    return result


def _legacy_unit(prices, name):
    # Keep the last quote in the index for the timing-only attribution.
    pos = _signal(prices, name, 0)
    return (pos * np.log(prices).diff().shift(-1)
            - 0.0006 * (pos - pos.shift(1, fill_value=0)).abs())


def timing_only_gas():
    """Isolate timing changes while retaining legacy log P&L, signal and fees."""
    prices = _prices()
    result = {}
    for name in SLEEVES:
        net = _legacy_unit(prices, name)
        # Exclude the current interval from sizing, then settle it on the
        # next observed date before merging other markets' calendars.
        result[name] = (net * _scale(net).shift(1)).shift(1).dropna().rename("ret")
    return result


def gas_replay_errors():
    """Verify the historical, biased recipe only. Never use it for corrected P&L."""
    prices = _prices()
    errors = {}
    for name, file in SLEEVES.items():
        # Legacy gas labels the next log return at entry, charges 6 bp on
        # unit turnover and lets that return affect its own risk multiplier.
        net = _legacy_unit(prices, name)
        replay = (net * _scale(net)).dropna()
        path = AGENTS / "E1_20yspan/sleeves" / file
        saved = pd.read_csv(path, index_col="date", parse_dates=True)["ret"].loc[:"2026-08-24"]
        if not replay.index.equals(saved.index) or not np.isfinite(saved).all():
            raise ValueError(f"{name} sealed dates or values are invalid")
        errors[name] = float((replay - saved).abs().max())
        if not errors[name] < 1e-12:
            raise ValueError(f"{name} sealed gas replay failed ({errors[name]:.3g})")
    return errors
