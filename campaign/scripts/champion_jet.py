"""Reconstruct the legacy 'diescrack' slot, which uses jet fuel and WTI."""
from pathlib import Path

import numpy as np
import pandas as pd

from .champion_oil import corrected_spread, FEE, FRED, END

CAMPAIGN = Path(__file__).resolve().parents[1]
JET = (CAMPAIGN / "work_backtest_oos/refresh_2026_10_16"
       / "eia_leaf_snapshot_pre/jet_gulf_spot_daily.csv")


def _quotes(end):
    def read(path):
        return pd.read_csv(path, index_col="date", parse_dates=True)["value"].loc["2008-01-01":end]
    return read(JET) * 42.0, read(FRED / "wti_full.csv")


def historical_jet(timing_only=False):
    # Only an archival replay may consult the quote beyond the vintage end.
    left, right = _quotes(END if timing_only else "2026-08-31")
    spread = (np.log(left) - np.log(right.where(right > 0))).dropna()
    roll = spread.rolling(40)
    z = (spread - roll.mean()) / roll.std().replace(0, np.nan)
    pos = (z < -2).astype(float) - (z > 2).astype(float)
    unit = pos * spread.diff().shift(-1) - FEE * pos.diff().abs().fillna(0)
    active = pos.ne(0) | pos.shift(1, fill_value=0).ne(0)
    scale = (0.08 / (unit.expanding(60).std() * np.sqrt(252))).clip(upper=3)
    if timing_only:
        scale = scale.shift(1)
    r = (unit * scale).fillna(0) - active * (0.005 / 252)
    if timing_only:
        r = r.shift(1)
    return r.loc["2008-03-28":END]


def corrected_jet(info_lag=1):
    return corrected_spread(*_quotes(END), 40, 2.0, 0.08, info_lag, borrow_rate=0.005)
