"""Third development ledger. Integer physical shares, exact prices, fees and cash.

This audit intentionally accepts only the 18-column funding panel. Source marks
have at most seven decimals, fees have four additional places. A second pass
measures sensitivity to cent marks in physical units on unchanged target dates.
It never alters a source file or an accepted simulation.
"""

import csv
import hashlib
import math
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import mean, stdev

import numpy as np

from .. import champion_etf as etf
from ..ridge_resources import book

SCALE = 10**7
PENNY = SCALE // 100
MONEY = SCALE * 10000
SYMBOLS = [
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
    "SLV",
    "GSG",
]
HISTORY = "ce81b40ea8ab0f4584c21e358293d5607051b7948ad4ce1a001bd502e6110473"
SPLIT = date(2023, 5, 5)
CASES = {"standard": (7, 1), "double_fee": (14, 1), "extra_delay": (7, 2), "combined": (14, 2)}


def _ticks(v):
    d = Decimal(str(v)) * SCALE
    if not d.is_finite() or d <= 0 or d != int(d):
        raise ValueError("Invalid or higher precision observation")
    return int(d)


def _inputs(p, events):
    signature = "\n".join(x.isoformat() for x in p.index.date).encode("ascii")
    if (
        list(p) != SYMBOLS
        or len(p) != 2931
        or hashlib.sha256(signature).hexdigest() != HISTORY
        or not p.index.equals(p.index.normalize())
        or p.index.tz is not None
    ):
        raise ValueError("Unexpected funding archive")
    dates = p.index.date[-2427:].tolist()
    close = []
    largest = 0
    for day, row in zip(
        p.index.date[-2428:], p.iloc[-2428:].itertuples(index=False, name=None), strict=True
    ):
        values = list(map(_ticks, row))
        if day < SPLIT:
            values[0] *= 2
        for price in values:
            remainder = price % PENNY
            largest = max(largest, min(remainder, PENNY - remainder))
        close.append(values)
    if largest > 300:
        raise ValueError("Observed price farther than 0.003 cent from a physical cent")
    actions = [[] for _ in dates]
    ix = {d: i for i, d in enumerate(dates)}
    for day, rows in events.items():
        i = ix[day.date()]
        for ticker, pay, v in rows:
            if pay < day or any(j == SYMBOLS.index(ticker) for j, _, _ in actions[i]):
                raise ValueError("Duplicate payment or impossible entitlement")
            pay_index = bisect_right(dates, pay.date())
            factor = 2 if ticker == "SMH" and day.date() < SPLIT else 1
            actions[i].append((SYMBOLS.index(ticker), pay_index, _ticks(v) * factor))
    if sum(map(len, actions)) != 450:
        raise ValueError("Unexpected development distribution count")
    return dates, close, actions, largest


def _rates(dates):
    values = {}
    with (etf.ROOT / "research/data/panel/DGS3MO.csv").open() as f:
        for row in csv.DictReader(f):
            d = date.fromisoformat(row["observation_date"])
            if d > dates[-1] - timedelta(days=2):
                break
            if row["DGS3MO"] not in ("", "."):
                if d in values:
                    raise ValueError("Duplicate Treasury date")
                values[d] = float(row["DGS3MO"])
    rates = []
    for i, d in enumerate(dates):
        days = (d - dates[i - 1]).days if i else 1
        for lag in range(2, 10):
            k = d - timedelta(days=lag)
            if k in values:
                rates.append(values[k] * days / 36500)
                break
        else:
            raise ValueError("Incomplete Treasury horizon")
    return rates


def _account(market, goals, band, bps, lag, rounded=False, capital=100000):
    dates, marks, actions, _ = market
    if rounded:
        marks = [[(x + PENNY // 2) // PENNY * PENNY for x in row] for row in marks]
    n = len(dates)
    m = len(SYMBOLS)
    held = [0] * m
    cash = equity = capital * MONEY
    release = defaultdict(int)
    orders = np.zeros((n, m), dtype=np.int64)
    fills = np.zeros_like(orders)
    limits = np.zeros_like(orders)
    path = []
    income = ties = reservations = 0
    for i, d in enumerate(dates):
        cash += release.pop(i, 0)
        prev = marks[i]
        close = marks[i + 1]
        if d == SPLIT:
            if prev[0] % 2:
                raise ArithmeticError("Split precision")
            held[0] *= 2
            prev = [prev[0] // 2] + prev[1:]
        assets = 0
        pnl = 0
        for j, ready, units in actions[i]:
            earned = units * held[j]
            release[ready] += earned * 10000
            income += earned
            pnl += earned
        if i == n - 1:
            want = [-h for h in held]
        else:
            target = goals[i + 3 - lag]
            want = [
                a * equity // (b * prev[j] * 10000) - held[j] for j, (a, b) in enumerate(target)
            ]
            if (
                band
                and sum(abs(q) * px for q, px in zip(want, prev, strict=True)) * 10000 * 100
                < 8 * equity
            ):
                want = [0] * m
        caps = [px * 103 // SCALE * PENNY for px in prev]
        limits[i] = caps
        needed = sum(q * cap for q, cap in zip(want, caps, strict=True) if q > 0) * (10000 + bps)
        if needed > cash:
            reservations += 1
            want = [q * cash // needed if q > 0 else q for q in want]
        reserved = sum(q * cap for q, cap in zip(want, caps, strict=True) if q > 0) * (10000 + bps)
        if reserved > cash:
            raise ArithmeticError("Insufficient settled cash")
        sale_available = i + 4 - int(d >= date(2017, 9, 5)) - int(d >= date(2024, 5, 28))
        volume = sent = filled = 0
        for j, (q, px) in enumerate(zip(want, close, strict=True)):
            pnl += held[j] * (px - prev[j])
            if q:
                orders[i, j] = q
                sent += 1
                if q > 0 and px == caps[j]:
                    ties += 1
                if q < 0 or px < caps[j]:
                    held[j] += q
                    fills[i, j] = q
                    filled += 1
                    if q > 0:
                        cash -= px * q * (10000 + bps)
                    else:
                        release[sale_available] -= px * q * (10000 - bps)
                    volume += abs(q) * px
            assets += held[j] * px
        costs = volume * bps
        nav = cash + sum(release.values()) + assets * 10000
        if (
            nav != equity + pnl * 10000 - costs
            or cash < 0
            or nav <= 0
            or min(held) < 0
            or assets * 10000 > nav
            or (i == n - 1 and any(held))
        ):
            raise ArithmeticError(f"Accounting mismatch on {d}")
        path.append(
            (
                (nav - equity) / equity,
                volume * 10000 / equity,
                costs / MONEY,
                cash / MONEY,
                assets * 10000 / nav,
                sent,
                filled,
            )
        )
        equity = nav
    return (
        np.array(path),
        orders,
        fills,
        limits,
        {
            "income": income / SCALE,
            "at_limit_rejected": ties,
            "cash_scaled_days": reservations,
            "final_unsettled": sum(release.values()) / MONEY,
            "terminal_equity": equity / MONEY,
        },
    )


def _summary(path, dates, rates):
    returns = path[:, 0].tolist()
    excess = [v - r for v, r in zip(returns, rates, strict=True)]
    worst = 0.0
    peak = nav = 1.0
    for r in returns:
        nav *= 1 + r
        peak = max(nav, peak)
        worst = max(worst, 1 - nav / peak)
    return {
        "cagr": nav ** (365.25 / (dates[-1] - dates[0]).days) - 1,
        "excess_sharpe": math.sqrt(252) * mean(excess) / stdev(excess),
        "zero_sharpe": math.sqrt(252) * mean(returns) / stdev(returns),
        "drawdown": worst,
        "costs": math.fsum(path[:, 2]),
        "turnover_252": 252 * mean(path[:, 1]),
        "orders": int(path[:, 5].sum()),
        "fills": int(path[:, 6].sum()),
    }


def audit(data, books):
    """Check bounded batches so a full study does not hold millions of Python integers."""
    if not books:
        raise ValueError("At least one account required")
    names = list(books)
    report = {}
    for i in range(0, len(names), 6):
        part = _audit(data, {k: books[k] for k in names[i : i + 6]})
        if not report:
            report = part
        else:
            report["books"].update(part["books"])
    return report


def _audit(data, books):
    """Reconcile actual submitted and executed physical quantities in all four cases."""
    p, _, _, e, y = data
    market = _inputs(p, e)
    dates = market[0]
    rates = _rates(dates)
    np.testing.assert_allclose(rates, etf.cash_rates(p.index[-2427:], y), rtol=0, atol=1e-16)
    frozen = book.prepare(p, e)
    caps = np.rint(frozen[4] * frozen[3] * SCALE).astype(np.int64)
    report = {
        "max_physical_tick_residual_usd": market[3] / SCALE,
        "sessions": len(dates),
        "books": {},
    }
    if not books:
        raise ValueError("At least one account required")
    targets = {}
    for key, t in books.items():
        if list(t) != SYMBOLS or not t.index.equals(p.index[-2430:]):
            raise ValueError("Misaligned target dates or symbols")
        if (
            not np.isfinite(t).all().all()
            or (t < 0).any().any()
            or t.sum(axis=1).max() > 0.95 + 1e-12
        ):
            raise ValueError("Invalid target weights")
        targets[key] = [
            [a.as_integer_ratio() for a in row] for row in t.itertuples(index=False, name=None)
        ]
        report["books"][key] = {}
    for case, (bps, lag) in CASES.items():
        daily, orders, fills = book.run(frozen, books, lag=lag, bps=bps)
        for idx, (key, goals) in enumerate(targets.items()):
            raw = _account(market, goals, key != "reference", bps, lag)
            ledger, submitted, executed, limits, memo = raw
            np.testing.assert_array_equal(limits, caps)
            np.testing.assert_array_equal(orders[:, idx], submitted)
            np.testing.assert_array_equal(fills[:, idx], executed)
            for cols, tol in (([0, 1, 4], 1e-12), ([2, 3], 1e-6), ([5, 6], 0)):
                np.testing.assert_allclose(daily[:, idx, cols], ledger[:, cols], rtol=0, atol=tol)
            alternate = _account(market, goals, key != "reference", bps, lag, True)
            fixed, requests, filled, pennies, _ = alternate
            indices = np.argwhere(submitted != requests)
            case_report = {
                "exact": _summary(ledger, dates, rates) | memo,
                "max_abs_daily_error": float(abs(ledger[:, 0] - daily[:, idx, 0]).max()),
                "max_abs_cash_error": float(abs(ledger[:, 3] - daily[:, idx, 3]).max()),
                "physical_cent_sensitivity": _summary(fixed, dates, rates),
                "changed_limits": int((pennies != limits).sum()),
                "changed_submissions": len(indices),
                "changed_fills": int((filled != executed).sum()),
                "first_changed_order": None,
            }
            if len(indices):
                i, j = indices[0]
                case_report["first_changed_order"] = [str(dates[i]), SYMBOLS[j]]
            report["books"][key][case] = case_report
    return report
