"""Cross-check the development holdings and commodity funds in physical shares."""

import ctypes
import hashlib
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

RESOURCES = ["SLV", "GSG"]
ENERGY = ["USO", "UNG"]
OIL_REVERSE = "2020-04-29"
GAS_REVERSES = ("2018-01-05", "2024-01-24")
# SHA-256 of all 2,931 session dates (YYYY-MM-DD with LF separators).
HISTORY = "ce81b40ea8ab0f4584c21e358293d5607051b7948ad4ce1a001bd502e6110473"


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
        ctypes.c_int,
        arr,
        arr,
        arr,
        idx,
        idx,
        idx,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_double,
        arr,
        shares,
        shares,
    ]
    return call


class Physical:
    """Physical holdings. Export USO and UNG orders in lots, other orders in shares."""

    def __init__(self, price, events):
        self.order = list(price)
        extras = [s for s in RESOURCES if s in self.order]
        if (
            not extras
            or self.order not in (ORDER + extras, ORDER + RESOURCES + ENERGY)
            or not isinstance(price.index, pd.DatetimeIndex)
            or price.index.tz is not None
            or not price.index.equals(price.index.normalize())
            or not price.index.is_unique
            or not price.index.is_monotonic_increasing
            or len(price) != 2931
            or price.index[0] != pd.Timestamp("2015-01-02")
            or price.index[-1] != pd.Timestamp("2026-08-28")
        ):
            raise ValueError("Incorrect resource price panel")
        days = price.index.strftime("%Y-%m-%d").str.cat(sep="\n").encode("ascii")
        if hashlib.sha256(days).hexdigest() != HISTORY:
            raise ValueError("Session calendar mismatch")
        self.clock = price.loc["2016-12-28":].index
        self.dates = self.clock[3:]
        self.n = len(self.dates)
        if self.n != 2427 or self.dates[0] != pd.Timestamp("2017-01-03"):
            raise ValueError("Unexpected development clock")
        full = price.to_numpy(dtype=np.float64)
        if not np.isfinite(full).all() or (full <= 0).any():
            raise ValueError("Invalid prices")
        self.prices = full[-self.n - 1 :].copy(order="C")
        if self.order[-2:] == ENERGY:
            # The input records physical cents expressed in final split-adjusted units.
            prior_and_current = price.index[-self.n - 1 :]
            for j, rules in ((18, [(OIL_REVERSE, 8)]), (19, [(d, 4) for d in GAS_REVERSES])):
                pennies = self.prices[:, j] * 100.0
                for effective, ratio in rules:
                    pennies[prior_and_current < effective] /= ratio
                if (np.abs(pennies - np.rint(pennies)) > 1e-7).any():
                    raise ValueError("Expected physical cent marks for energy funds")
        self.inc = np.zeros((self.n, len(self.order)))
        self.pay = np.zeros_like(self.inc, dtype=np.int32)
        for day, rows in events.items():
            i = self.dates.get_loc(day)
            for symbol, pay, amount in rows:
                j = self.order.index(symbol)
                if (
                    symbol in ENERGY
                    or not np.isfinite(amount)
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
        self.splits = np.array(
            [
                self.dates.get_loc(pd.Timestamp(d))
                for d in ("2023-05-05", OIL_REVERSE, *GAS_REVERSES)
            ],
            dtype=np.int32,
        )
        self.split = int(self.splits[0])
        self.call = _compile()

    def run(self, target, band=0.08, bps=7, lag=1, capital=100000.0):
        if (
            list(target) != self.order
            or not target.index.equals(self.clock)
            or not isinstance(lag, (int, np.integer))
            or lag not in (1, 2, 3)
            or not 0 <= bps < 10000
            or not 0 <= band <= 1
            or not 0 < capital < np.inf
        ):
            raise ValueError("Unexpected target grid or trading assumptions")
        weights = target.to_numpy(dtype=np.float64)
        if (
            not np.isfinite(weights).all()
            or (weights < 0).any()
            or (weights.sum(axis=1) > 0.95 + 1e-12).any()
        ):
            raise ValueError("Invalid allocations")
        w = np.ascontiguousarray(weights[3 - lag : -lag])
        if w.shape != self.inc.shape:
            raise ValueError("Invalid lagged allocation shape")
        daily = np.empty((self.n, 7))
        submitted = np.empty_like(self.inc, dtype=np.int64)
        filled = np.empty_like(submitted)
        rc = self.call(
            self.n,
            len(self.order),
            self.prices,
            w,
            self.inc,
            self.pay,
            self.wait,
            self.splits,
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
