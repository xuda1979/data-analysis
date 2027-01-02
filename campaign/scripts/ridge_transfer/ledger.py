"""Independent physical-share audit of the five-ETF development accounts."""

import ctypes
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

ASSETS = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
ENDS = {2509: pd.Timestamp("2026-12-24"), 2427: pd.Timestamp("2026-08-28")}


@lru_cache(maxsize=1)
def _compile():
    with TemporaryDirectory() as folder:
        lib = Path(folder) / "order.so"
        subprocess.run(
            [
                "g++",
                "-std=c++17",
                "-O2",
                "-ffp-contract=off",
                "-fPIC",
                "-shared",
                str(Path(__file__).with_name("order.cpp")),
                "-o",
                str(lib),
            ],
            check=True,
        )
        call = ctypes.CDLL(str(lib)).physical
    arr = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
    idx = np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS")
    shares = np.ctypeslib.ndpointer(np.int64, flags="C_CONTIGUOUS")
    integer = ctypes.c_int
    scalar = ctypes.c_double
    call.restype = integer
    call.argtypes = [
        integer,
        arr,
        arr,
        arr,
        idx,
        idx,
        integer,
        scalar,
        scalar,
        scalar,
        integer,
        integer,
        arr,
        shares,
        shares,
    ]
    return call


def _ordered(x):
    return (
        isinstance(x.index, pd.DatetimeIndex)
        and not x.index.hasnans
        and x.index.is_monotonic_increasing
        and x.index.is_unique
        and x.columns.is_unique
    )


class Ledger:
    def __init__(self, p, e, clock):
        n = len(clock)
        if (
            not isinstance(clock, pd.DatetimeIndex)
            or n not in ENDS
            or clock[0] != pd.Timestamp("2017-01-03")
            or clock[-1] != ENDS[n]
            or not _ordered(p)
            or not p.index[-n:].equals(clock)
            or len(p) < n + 3
            or (clock.dayofweek >= 5).any()
            or (clock.to_series().diff().dt.days > 5).any()
        ):
            raise ValueError("Invalid development grid")
        self.n = n
        self.decisions = p.index[-n - 3 :]
        if self.decisions[0] != pd.Timestamp("2016-12-28"):
            raise ValueError("Missing prior sessions")
        marks = p[ASSETS].to_numpy(dtype=np.float64)
        if not np.isfinite(marks).all() or (marks <= 0).any():
            raise ValueError("Invalid marks")
        self.prices = np.ascontiguousarray(marks[-n - 1 :])
        self.income = np.zeros((n, len(ASSETS)))
        self.paid = np.zeros_like(self.income, dtype=np.int32)
        for day, rows in e.items():
            if pd.isna(day):
                raise ValueError("Invalid ex-date")
            if day < clock[0] or day > clock[-1]:
                continue
            if day not in clock:
                raise ValueError("Ex-date off clock")
            i = clock.get_loc(day)
            for symbol, pay, amount in rows:
                j = ASSETS.index(symbol)
                if pd.isna(pay) or pay < day or not 0 < amount < np.inf or self.income[i, j] != 0:
                    raise ValueError("Invalid or duplicate distribution")
                self.income[i, j] = amount
                self.paid[i, j] = clock.searchsorted(pay, side="right")
        self.wait = np.array(
            2 + (clock < "2017-09-05").astype(int) + (clock < "2024-05-28").astype(int),
            dtype=np.int32,
        )
        self.split = clock.get_loc(pd.Timestamp("2023-05-05"))
        self.call = _compile()

    def run(self, t, *, lag=1, bps=7, capital=100000.0, band=0.08, partial=False, defer=False):
        if (
            not _ordered(t)
            or list(t) != ASSETS
            or not t.loc[self.decisions[0] : self.decisions[-1]].index.equals(self.decisions)
            or not isinstance(lag, (int, np.integer))
            or lag not in (1, 2, 3)
            or not 0 <= bps < 10000
            or not 0 < capital < np.inf
            or not 0 <= band <= 1
            or not isinstance(partial, (bool, np.bool_))
            or not isinstance(defer, (bool, np.bool_))
        ):
            raise ValueError("Invalid trading assumptions or target grid")
        w = np.ascontiguousarray(t.loc[self.decisions[3 - lag : -lag]].to_numpy(dtype=np.float64))
        if (
            w.shape != self.income.shape
            or not np.isfinite(w).all()
            or (w < 0).any()
            or (w.sum(axis=1) > 0.95 + 1e-12).any()
        ):
            raise ValueError("Invalid target")
        daily = np.empty((self.n, 7))
        submitted = np.empty_like(self.income, dtype=np.int64)
        filled = np.empty_like(submitted)
        rc = self.call(
            self.n,
            self.prices,
            w,
            self.income,
            self.paid,
            self.wait,
            self.split,
            bps / 10000,
            band,
            capital,
            int(partial),
            int(defer),
            daily,
            submitted,
            filled,
        )
        if rc:
            raise ValueError(f"Physical ledger failed with status {rc}")
        return daily, submitted, filled
