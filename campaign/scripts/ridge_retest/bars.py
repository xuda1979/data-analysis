"""Validate two private OHLC feeds without changing the frozen history."""

import re

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs
from ..ridge.screen import AUX
from ..ridge.screen import bars as historical_bars
from ..ridge_review import canonical

FILES = ("bars.csv", "bars-check.csv")
FIELDS = ("open", "high", "low", "close")
COLUMNS = ["date", *(f"{s}_{field}" for s in AUX for field in FIELDS)]
DATES = etf_inputs.sessions("2026-12-28", "2027-12-31")
PRICE = re.compile(r"[0-9]+\.[0-9]{5}")


def _read(path, end):
    rows = canonical._rows(path, COLUMNS, end)
    dates = DATES[: len(rows)]
    if [r[0] for r in rows] != dates.strftime("%Y-%m-%d").tolist():
        raise ValueError(f"Missing or unexpected OHLC session in {path.name}")
    if any(not PRICE.fullmatch(v) for row in rows for v in row[1:]):
        raise ValueError(f"Expected five-decimal OHLC prices in {path.name}")
    values = np.array([r[1:] for r in rows], dtype=float).reshape(len(rows), len(AUX), 4)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError(f"Invalid OHLC mark in {path.name}")
    op, high, low, close = values.transpose(2, 0, 1)
    if ((low >= high) | (high < np.maximum(op, close)) | (low > np.minimum(op, close))).any():
        raise ValueError(f"Invalid OHLC range in {path.name}")
    return values


def _pair(root, end):
    if (root / FILES[0]).samefile(root / FILES[1]):
        raise ValueError("Separate evidence required for each OHLC source")
    primary, check = (_read(root / name, end) for name in FILES)
    if primary.shape != check.shape or (np.abs(primary - check) > 0.00500001).any():
        raise ValueError("Unresolved OHLC discrepancy")
    return primary, check


def hashes(root, end):
    """Hash complete normalized rows through a prior cutoff, allowing a validated suffix."""
    end = pd.Timestamp(end)
    if end == etf.LAST_TEST:
        return {}
    if end not in DATES[: len(_pair(root, DATES[-1])[0])]:
        raise ValueError("Missing OHLC checkpoint date")
    return {name: etf_inputs.prefix(root / name, "date", end) for name in FILES}


def load(root, p, live, checks):
    """Append corroborated ranges only on the supplied complete forward dates."""
    history = p.loc[: etf.LAST_TEST]
    if (
        not live.equals(DATES[: len(live)])
        or not history.index.equals(etf_inputs.sessions("2007-03-01", etf.LAST_TEST))
        or not p.index.equals(history.index.append(live))
    ):
        raise ValueError("Unexpected OHLC clock or price panel")
    series = historical_bars(history, root / "session.csv")
    if live.empty:
        return series
    values, check = _pair(root, live[-1])
    if len(values) != len(live) or not np.array_equal(values[:, :, 3], p.loc[live, AUX].to_numpy()):
        raise ValueError("Primary OHLC closes or sessions differ from the ETF panel")
    other = pd.read_csv(checks, parse_dates=["date"]).set_index("date")
    if not other.index.equals(live) or not np.array_equal(check[:, :, 3], other[AUX].to_numpy()):
        raise ValueError("Secondary OHLC closes or sessions differ from checks")
    return [
        pd.concat([old, pd.DataFrame(values[:, :, i], index=live, columns=AUX)])
        for i, old in enumerate(series)
    ]
