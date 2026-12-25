"""GOAL100 cross-asset momentum. Only QAxasts can be reconstructed here.

The carryv2 archive books tomorrow's oil move alongside today's other legs.
Its required GLD series starts 2006-09-27. The available backup begins
2006-10-19, so we omit carryv2 instead of shifting the mixed series.

All dates below are observation dates. The legacy vintage cutoffs are inferred
from the archived stream. Reproduction does not establish historical release
times, availability of unrevised quotes, or executable VIX and spot positions.
"""
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tools/quant/hedge_fund_strats"
SAVED = ROOT / "campaign/agents/E1_20yspan/sleeves/E1_QAxasts_tsmom189__vt015.csv"
FEE = 6.4e-4


def _read(path, column):
    s = pd.read_csv(path, index_col="date", parse_dates=True)[column]
    if (s.empty or s.index.hasnans or not s.index.is_monotonic_increasing
            or not s.index.is_unique or not np.isfinite(s).all()):
        raise ValueError(f"Invalid QAxasts data in {path}")
    return s


def _panel():
    fred = DATA / "data_fred"
    new = DATA / "data_fred_new"
    vix = _read(new / "VIXCLS.csv", "value")
    y = _read(new / "DGS10.csv", "value")
    bond = y.shift(1) / 25200 - 8.5 * y.diff() / 100
    # Recover the original twelve_big calendar from dates alone. The archived
    # sleeve starts after 59 warmup rows of the 60-observation estimator.
    warmup = vix.loc["2006-09-20":"2006-12-12"].index
    dates = _read(SAVED, "ret").index
    if (len(warmup) != 59 or len(dates) != 4947
            or dates[0] != pd.Timestamp("2006-12-13")
            or dates[-1] != pd.Timestamp("2026-08-12")):
        raise ValueError("Unexpected QAxasts calendar")
    # Sign reversal is part of the original FX and VIX *signals*. Percentage
    # changes on those series equal those on the corresponding positive levels.
    panel = pd.DataFrame({
        "OIL": _read(fred / "wti_full.csv", "value").loc[:"2026-08-11"],
        "GOLD": _read(fred / "xau.csv", "value"),
        "BOND": 100 + bond.cumsum(),
        "FX": -_read(fred / "dxy.csv", "value").loc[:"2026-08-07"],
        "VIXS": -vix,
    })
    return panel.reindex(warmup.append(dates)).ffill()


def _targets(panel, info_lag):
    mean = panel.rolling(189, min_periods=94).mean()
    signal = np.sign(panel - mean).fillna(0) * 0.2
    # Retain Wednesday rebalancing. Delay the information, not the weekday.
    wed = signal.shift(info_lag).loc[panel.index.weekday == 2]
    return wed.reindex(panel.index).ffill().shift(1).fillna(0.0)


def _cost(weights):
    return FEE * (weights - weights.shift(1, fill_value=0.0)).abs().sum(axis=1)


def _scale(net):
    return (0.15 / (net.expanding(60).std() * np.sqrt(252))).clip(upper=3.0)


def _legacy(timing_only):
    panel = _panel()
    unit = _targets(panel, 0)
    unit_net = (unit * panel.pct_change(fill_method=None)).sum(axis=1) - _cost(unit)
    scale = _scale(unit_net)
    # Legacy returns already carry the exit date. Isolate the sizing bug.
    return (unit_net * (scale.shift(1) if timing_only else scale)).dropna()


def other_replay_errors():
    """Check the frozen historical recipe, including its same-return sizing."""
    archived = _read(SAVED, "ret")
    replay = _legacy(False)
    if not replay.index.equals(archived.index) or not np.isfinite(replay).all():
        raise ValueError("QAxasts replay date/value mismatch")
    error = float((replay - archived).abs().max())
    if error >= 1e-12:
        raise ValueError(f"QAxasts replay failed ({error:.3g})")
    return {"QAxasts": error}


def timing_only_other():
    return {"QAxasts": _legacy(True)}


def _qax_ledger(panel, info_lag):
    """Settle at t using Wednesday signals and sizing available by t−1−lag."""
    panel = panel.loc[panel.index.weekday < 5]  # omit stray 2009-07-26 Sunday
    unit = _targets(panel, info_lag)
    moves = panel.pct_change(fill_method=None)
    # Retain the move into negative WTI. A new notional cannot be established
    # on a nonpositive entry mark. In particular there is no second short gain
    # just because dividing the rebound by a negative price flips its sign.
    valid = panel.OIL.shift(1) > 0
    unit["OIL"] = unit.OIL.where(valid, 0.0)
    moves["OIL"] = moves.OIL.where(valid, 0.0)
    # The bond series is 100 plus summed *decimal* total returns. The change
    # already is the return proxy, not a price difference to divide by 100.
    moves["BOND"] = panel.BOND.diff()
    if (moves.isna() & unit.ne(0)).any().any():
        raise ValueError("Missing mark for active QAxasts position")
    pnl = (unit * moves).sum(axis=1)
    scale = _scale(pnl - _cost(unit)).shift(1 + info_lag)
    weights = unit.mul(scale, axis=0).dropna()
    cost = _cost(weights)
    net = (weights * moves.loc[weights.index]).sum(axis=1) - cost
    if net.empty or not np.isfinite(net).all():
        raise ValueError("Invalid or insufficient QAxasts history")
    return weights, cost, net


def corrected_other(info_lag=1):
    """Return the corrected proxy. Lag counts observations before entry."""
    if isinstance(info_lag, bool) or not isinstance(info_lag, (int, np.integer)) or info_lag < 0:
        raise ValueError("info_lag must be a nonnegative integer")
    return {"QAxasts": _qax_ledger(_panel(), info_lag)[2]}
