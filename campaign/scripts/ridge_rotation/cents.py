"""Check whether exact penny limits alter the registered orders or fills."""

from decimal import Decimal
from hashlib import sha256

import numpy as np
import pandas as pd

ASSETS = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
END = pd.Timestamp("2026-12-24")
# Hash of the normalized original eight-column price history including warmup.
HISTORY = "a900a23b37233c6c444d9a87c6bc7a8c722778fc4302d98eef94a2c7c5052f80"


def _window(prices, dates, liquidate):
    history = prices.loc[:END]
    raw = history.to_csv(index_label="date", float_format="%.17g", lineterminator="\n")
    if sha256(raw.encode()).hexdigest() != HISTORY:
        raise ValueError("Expected the registered price history")
    live = prices.index[len(history) :]
    if not len(live):
        if not dates.equals(history.loc["2017-01-03":].index):
            raise ValueError("Expected the full development window")
        return
    holidays = pd.to_datetime(
        [
            "2027-" + day
            for day in [
                "01-01",
                "01-18",
                "02-15",
                "03-26",
                "05-31",
                "06-18",
                "07-05",
                "09-06",
                "11-25",
                "12-24",
            ]
        ]
    )
    calendar = pd.bdate_range("2026-12-28", "2027-12-28").difference(holidays)
    hour = 13 if live[-1] == pd.Timestamp("2027-11-26") else 16
    close = (live[-1] + pd.Timedelta(hours=hour)).tz_localize("America/New_York")
    if (
        not dates.equals(live)
        or not live.equals(calendar[: len(live)])
        or close > pd.Timestamp.now(tz="UTC")
        or liquidate != (len(live) == 252)
    ):
        raise ValueError("Expected a completed consecutive forward window")


def verify_limits(
    prices, targets, daily, orders, *, band=0.08, lag=1, bps=7, capital=100000.0, liquidate=True
):
    """Replay the penny calculation after provider checks and independent ledger audit.

    The original ledger supplies prior NAV and the change in unpaid claims.
    Each day's share counts and cash releases are rebuilt until the first
    discrepancy. A different submitted limit alone is reported separately.
    """
    dates = prices.index
    if (
        not dates.equals(targets.index)
        or list(targets) != ASSETS
        or lag not in (1, 2)
        or not 0 <= bps < 10000
        or not 0 <= band <= 1
        or not 0 < capital < np.inf
        or not np.isfinite(prices).all().all()
        or (prices <= 0).any().any()
    ):
        raise ValueError("Invalid inputs or order parameters")
    _window(prices, daily.index, liquidate)
    offset = dates.get_loc(daily.index[0])
    marks = prices[ASSETS].to_numpy()
    weights = targets.shift(lag).loc[daily.index].to_numpy()
    if (
        not np.isfinite(weights).all()
        or (weights < 0).any()
        or (weights.sum(axis=1) > 1 + 1e-12).any()
    ):
        raise ValueError("Invalid target")
    log = iter(orders.itertuples(index=False))
    fee = bps / 10000
    cash, nav, claims = capital, capital, 0.0
    held = np.zeros(len(ASSETS), dtype=np.int64)
    release = np.zeros(len(daily) + 4)
    changed = count = fills = 0
    for i, row in enumerate(daily.itertuples()):
        j, day = offset + i, row.Index
        prior, close = marks[j - 1], marks[j]
        cash += release[i] + (claims + row.ex_income - row.receivable)
        claims = row.receivable
        units = np.array([2 if day < pd.Timestamp("2023-05-05") else 1, 1, 1, 1, 1])
        change = np.floor(weights[i] * nav / prior / units).astype(np.int64) * units - held
        if np.abs(change) @ prior < band * nav:
            change[:] = 0
        if liquidate and i == len(daily) - 1:
            change = -held

        # Work on actual exchange shares, then convert to split-adjusted units.
        cents = np.array([int(Decimal(str(p)) * 103 * int(u)) for p, u in zip(prior, units)])
        limits = cents / (100 * units)
        original = np.floor(prior * units * 1.03 * 100) / 100
        buys = change.clip(min=0)
        reserve = (buys @ limits) * (1 + fee)
        if reserve > cash:
            buys = np.floor(buys / units * (cash / reserve)).astype(np.int64) * units
        submit = buys + change.clip(max=0)
        fill = np.where((submit > 0) & (close >= limits), 0, submit)
        for k in np.flatnonzero(submit):
            order = next(log, None)
            if (
                order is None
                or order.date != day
                or order.signal != dates[j - lag]
                or order.instrument != ASSETS[k]
                or order.shares_ordered != submit[k] / units[k]
                or order.shares_filled != fill[k] / units[k]
                or order.auction_mark != close[k] * units[k]
                or order.buy_limit != (original[k] if submit[k] > 0 else 0.0)
            ):
                raise ValueError(f"Order or fill discrepancy on {day.date()} for {ASSETS[k]}")
            changed += int(submit[k] > 0 and order.buy_limit != cents[k] / 100)
            count += 1
            fills += int(fill[k] != 0)
        held += fill
        cash -= (fill * close).clip(min=0).sum() * (1 + fee)
        delay = 2 + int(day < pd.Timestamp("2024-05-28")) + int(day < pd.Timestamp("2017-09-05"))
        release[i + delay] += -(fill * close).clip(max=0).sum() * (1 - fee)
        if not np.isclose(cash, row.cash, atol=1e-6, rtol=0) or not np.array_equal(
            held, [getattr(row, s) for s in ASSETS]
        ):
            raise ValueError(f"Settlement or position discrepancy on {day.date()}")
        nav = row.nav
    if next(log, None) is not None:
        raise ValueError("Unexpected extra orders")
    return {"sessions": len(daily), "orders": count, "fills": fills, "changed_buy_limits": changed}
