"""GOAL100 oil audit. Common spot observations are proxies, not executable futures.

The two historical reconstructions are for attribution only. The corrected path
uses arithmetic P&L on each leg and keeps the realized move into negative WTI.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FRED = ROOT / "tools/quant/hedge_fund_strats/data_fred"
SLEEVES = ROOT / "campaign/agents/chief/coord/CAMP_COST/sleeves"
OIL = {
    "brwt10": (10, "2000-01-01", "brwt10_2000__costfix.csv"),
    "brwt7": (7, "2008-01-01", "brwt7__costfix.csv"),
    "brwt5": (5, "2008-01-01", "brwt5__costfix.csv"),
}
END = "2026-08-28"
FEE = 6.4e-4


def _quotes(left, right):
    for leg in (left, right):
        if (not isinstance(leg.index, pd.DatetimeIndex) or leg.index.hasnans
                or not leg.index.is_unique or not leg.index.is_monotonic_increasing
                or not np.isfinite(leg).all()):
            raise ValueError("Expected finite prices with strictly increasing dates")
    return left.align(right, join="inner")


def _oil_prices(end):
    def read(name):
        return pd.read_csv(FRED / f"{name}.csv", index_col="date",
                           parse_dates=True)["value"].loc[:end]

    return _quotes(read("brent"), read("wti"))


def _direction(spread, lookback, threshold):
    window = spread.rolling(lookback)
    z = (spread - window.mean()) / window.std().replace(0, np.nan)
    return (z < -threshold).astype(float) - (z > threshold).astype(float)


def _scale(net, target):
    return (target / (net.expanding(60).std() * np.sqrt(252))).clip(upper=3.0)


def _spread_ledger(left, right, lookback, threshold, vol_target, info_lag, borrow_rate=0.0):
    """On exit row t, trade the signal known by t-1-lag at the t-1 marks.

    Both legs have the same absolute target notional. The multiplier applies
    to each leg, so gross exposure can reach 6x within a sleeve. Turnover is
    measured on the changes in scaled target notionals, including entry.
    """
    if isinstance(info_lag, bool) or not isinstance(info_lag, (int, np.integer)) or info_lag < 0:
        raise ValueError("info_lag must be a nonnegative integer")
    left, right = _quotes(left, right)
    positive = (left > 0) & (right > 0)
    # A nonpositive mark invalidates log signals for the whole lookback.
    # It cannot erase an existing position's payoff. Only new entries with
    # a nonpositive execution price are disallowed (no division by zero).
    spread = np.log(left.where(positive)) - np.log(right.where(positive))
    signal = _direction(spread, lookback, threshold)
    entry = signal.shift(info_lag, fill_value=0.0).where(positive, 0.0)
    unit = entry.shift(1)
    move = (left / left.where(positive).shift(1)
            - right / right.where(positive).shift(1)).fillna(0.0)

    # Estimate risk using only already settled unscaled observations.
    unit_net = unit * move - 2 * FEE * (unit - unit.shift(1).fillna(0.0)).abs()
    scale = _scale(unit_net, vol_target).shift(1 + info_lag)
    exposure = (unit * scale).dropna()
    cost = 2 * FEE * (exposure - exposure.shift(1, fill_value=0.0)).abs()
    borrow = exposure.abs() * (borrow_rate / 252)
    net = exposure * move.loc[exposure.index] - cost - borrow
    if net.empty or not np.isfinite(net).all():
        raise ValueError("Insufficient or invalid spread history")
    return pd.DataFrame({"exposure": exposure, "cost": cost, "borrow": borrow, "ret": net})


def corrected_spread(left, right, lookback, threshold, vol_target, info_lag, borrow_rate=0.0):
    """Realization-date series. Lag counts common observations before entry."""
    return _spread_ledger(left, right, lookback, threshold, vol_target, info_lag, borrow_rate)["ret"]


def corrected_oil(info_lag=1):
    left, right = _oil_prices(END)
    return {
        name: corrected_spread(left.loc[start:], right.loc[start:], lb, 1.0, 0.10, info_lag)
        for name, (lb, start, _) in OIL.items()
    }


def _historical_oil(timing_only, info_lag=0):
    # The last legacy label 2026-08-28 references the next joint observation
    # (2026-09-01). Never read that future quote for a corrected comparison.
    left, right = _oil_prices(END if timing_only else "2026-09-01")
    spread = (np.log(left.where(left > 0)) - np.log(right.where(right > 0))).dropna()
    result = {}
    for name, (lb, start, _) in OIL.items():
        s = spread.loc[start:]
        pos = _direction(s, lb, 1.0).shift(info_lag, fill_value=0.0)
        net = pos * s.diff().shift(-1) - FEE * pos.diff().abs()
        scale = _scale(net, 0.10)
        # Keep even the last quote in the index until exit relabeling.
        result[name] = ((net * scale.shift(1 + info_lag)).shift(1) if timing_only
                        else (net * scale).iloc[1:-1])
    return result


def timing_only_oil(info_lag=0):
    """Isolate prior sizing and exit labels. Retain all other legacy defects."""
    return {name: s.dropna() for name, s in _historical_oil(True, info_lag).items()}


def oil_replay_errors():
    """Verify the exact dated legacy rows, including the 59 blank warmup cells."""
    errors = {}
    for name, replay in _historical_oil(False).items():
        path = SLEEVES / OIL[name][2]
        saved = pd.read_csv(path, index_col="date", parse_dates=True)["ret"].loc[:END]
        if (not saved.index.equals(replay.index) or not saved.isna().equals(replay.isna())
                or not np.isfinite(saved.dropna()).all()):
            raise ValueError(f"{name} sealed dates or values are invalid")
        errors[name] = float((replay - saved).abs().max())
        if not errors[name] < 1e-12:
            raise ValueError(f"{name} sealed oil replay failed ({errors[name]:.3g})")
    return errors
