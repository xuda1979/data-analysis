"""Cross-check a locked global development book with signed physical shares."""

import ctypes
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

ORDER = [
    "SMH",
    "QQQ",
    "GLD",
    "TLT",
    "UUP",
    "EWG",
    "EWP",
    "EWL",
    "EWU",
    "EWT",
    "EWY",
    "EWS",
    "FXI",
    "EWZ",
    "EWW",
    "IEF",
]


def _compile():
    with TemporaryDirectory() as folder:
        lib = Path(folder) / "physical.so"
        subprocess.run(
            [
                "g++",
                "-std=c++17",
                "-O2",
                "-ffp-contract=off",
                "-fPIC",
                "-shared",
                str(Path(__file__).with_suffix(".cpp")),
                "-o",
                str(lib),
            ],
            check=True,
        )
        call = ctypes.CDLL(str(lib)).physical
    arr = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
    idx = np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS")
    shares = np.ctypeslib.ndpointer(np.int64, flags="C_CONTIGUOUS")
    call.restype = ctypes.c_int
    call.argtypes = [
        ctypes.c_int,
        arr,
        arr,
        arr,
        idx,
        idx,
        ctypes.c_int,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        arr,
        shares,
        shares,
    ]
    return call


class Physical:
    def __init__(self, price, events):
        if (
            list(price) != ORDER
            or not isinstance(price.index, pd.DatetimeIndex)
            or not price.index.is_unique
            or not price.index.is_monotonic_increasing
            or len(price) != 2931
            or price.index[0] != pd.Timestamp("2015-01-02")
            or price.index[-1] != pd.Timestamp("2026-08-28")
        ):
            raise ValueError("Incorrect global price panel")
        self.clock = price.loc["2016-12-28":].index
        self.dates = self.clock[3:]
        self.n = len(self.dates)
        if self.n != 2427 or self.dates[0] != pd.Timestamp("2017-01-03"):
            raise ValueError("Unexpected development clock")
        full = price.to_numpy(dtype=np.float64)
        if not np.isfinite(full).all() or (full <= 0).any():
            raise ValueError("Invalid prices")
        self.prices = np.ascontiguousarray(full[-self.n - 1 :])
        self.inc = np.zeros((self.n, len(ORDER)))
        self.pay = np.zeros_like(self.inc, dtype=np.int32)
        for day, rows in events.items():
            i = self.dates.get_loc(day)
            for symbol, pay, amount in rows:
                j = ORDER.index(symbol)
                if (
                    not np.isfinite(amount)
                    or amount <= 0
                    or pd.isna(pay)
                    or pay < day
                    or self.inc[i, j] != 0
                ):
                    raise ValueError("Invalid or duplicate distribution")
                self.inc[i, j] = amount
                self.pay[i, j] = self.dates.searchsorted(pay, side="right")
        self.wait = np.array(
            2 + (self.dates < "2017-09-05").astype(int) + (self.dates < "2024-05-28").astype(int),
            dtype=np.int32,
        )
        self.split = self.dates.get_loc(pd.Timestamp("2023-05-05"))
        self.call = _compile()

    def run(self, target, band=0.08, bps=7, lag=1, capital=100000.0):
        if (
            list(target) != ORDER
            or not target.index.equals(self.clock)
            or not isinstance(lag, (int, np.integer))
            or lag not in (1, 2, 3)
            or not 0 <= bps < 10000
            or not 0 <= band <= 1
            or not 0 < capital < np.inf
        ):
            raise ValueError("Unexpected target grid or trading assumptions")
        w = np.ascontiguousarray(target.to_numpy(dtype=np.float64)[3 - lag : -lag])
        if (
            w.shape != self.inc.shape
            or not np.isfinite(w).all()
            or (w < 0).any()
            or (w.sum(axis=1) > 0.9500000001).any()
        ):
            raise ValueError("Invalid allocations")
        daily = np.empty((self.n, 7))
        submitted = np.empty_like(self.inc, dtype=np.int64)
        filled = np.empty_like(submitted)
        rc = self.call(
            self.n,
            self.prices,
            w,
            self.inc,
            self.pay,
            self.wait,
            self.split,
            bps / 10000,
            band,
            capital,
            daily,
            submitted,
            filled,
        )
        if rc:
            raise ValueError(f"Physical audit failed with status {rc}")
        return daily, submitted, filled
