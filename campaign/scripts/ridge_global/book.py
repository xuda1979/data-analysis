"""Simultaneous, separate cash accounts. No leverage, cross-financing or interest."""

from decimal import Decimal

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from .panel import ASSETS, CLOCK, DECISIONS


def prepare(prices, events):
    if list(prices) != ASSETS or not prices.loc[DECISIONS[0] :].index.equals(DECISIONS):
        raise ValueError("Wrong order or clock")
    etf.validate(prices)
    marks = prices.loc[DECISIONS].to_numpy()
    income = np.zeros((len(CLOCK), len(ASSETS)))
    due = [[] for _ in CLOCK]
    for d, group in events.items():
        i = CLOCK.get_loc(d)
        for s, pay, v in group:
            j = ASSETS.index(s)
            if pay < d or income[i, j] != 0 or not 0 < v < np.inf:
                raise ValueError("Invalid distribution")
            income[i, j] = v
            due[i].append((j, CLOCK.searchsorted(pay, side="right")))
    units = np.ones_like(income, dtype=np.int64)
    units[CLOCK < etf.SPLIT, 0] = 2
    before = marks[2:-1]
    limits = np.floor(before * units * 1.03 * 100) / (100 * units)
    pennies = np.array(
        [
            [int(Decimal(str(price)) * 103 * int(unit)) for price, unit in zip(row, f, strict=True)]
            for row, f in zip(before, units, strict=True)
        ]
    ) / (100 * units)
    return marks, income, due, units, limits, pennies


def _execute(limit, buys, cash, factor, wish, close, fee):
    reserve = (buys * limit).sum(axis=1) * (1 + fee)
    fraction = np.minimum(1.0, cash / np.where(reserve > 0, reserve, 1.0))
    submitted = np.floor(buys / factor * fraction[:, None]).astype(np.int64) * factor + wish.clip(
        max=0
    )
    return submitted, np.where((submitted > 0) & (close >= limit), 0, submitted)


def run(prepared, books, *, lag=1, bps=7, capital=100000.0):
    if lag not in (1, 2, 3) or not 0 < capital < np.inf or not 0 < bps < 10000 or not books:
        raise ValueError("Invalid settings")
    for v in books.values():
        if list(v) != ASSETS or not v.index.equals(DECISIONS):
            raise ValueError("Invalid target clock")
    targets = np.stack([v.to_numpy()[3 - lag : -lag] for v in books.values()], axis=1)
    if (
        not np.isfinite(targets).all()
        or targets.min() < 0
        or targets.sum(axis=2).max() > 0.95 + 1e-12
    ):
        raise ValueError("Budget or position violation")
    marks, income, due, units, limits, pennies = prepared
    n, b, k = targets.shape
    fee = bps / 10000
    bands = np.array([0.0 if name == "reference" else 0.08 for name in books])
    shares = np.zeros((b, k), dtype=np.int64)
    cash = np.full(b, capital, dtype=float)
    nav = cash.copy()
    scheduled = np.zeros((n + 5, b))
    unpaid = np.zeros(b)
    daily = np.empty((n, b, 7))
    submits = np.zeros((n, b, k), dtype=np.int64)
    fills = np.zeros_like(submits)
    rounding = np.zeros(b, dtype=np.int64)
    foreign = np.zeros((n, b))
    largest = np.zeros(b)
    for i, day in enumerate(CLOCK):
        prev, close = marks[i + 2 : i + 4]
        factor = units[i]
        cash += scheduled[i]
        unpaid -= scheduled[i]
        for j, settle in due[i]:
            amount = shares[:, j] * income[i, j]
            scheduled[settle] += amount
            unpaid += amount
        wish = (
            np.floor(targets[i] * nav[:, None] / prev / factor).astype(np.int64) * factor - shares
        )
        wish[(np.abs(wish) * prev).sum(axis=1) < bands * nav] = 0
        if i == n - 1:
            wish = -shares
        buys = wish.clip(min=0)

        request, trade = _execute(limits[i], buys, cash, factor, wish, close, fee)
        if np.any(limits[i] != pennies[i]):
            precise, actual = _execute(pennies[i], buys, cash, factor, wish, close, fee)
            if not np.array_equal(precise, request) or not np.array_equal(actual, trade):
                # A one-cent SMH reserve difference changed a TLT order in the
                # second study. Only this reviewed instance is permitted. Use
                # exact limits throughout, including in the independent ledger.
                for j, k in np.argwhere((precise != request) | (actual != trade)):
                    key = (
                        day,
                        list(books)[j],
                        ASSETS[k],
                        lag,
                        bps,
                        capital,
                        request[j, k],
                        precise[j, k],
                        trade[j, k],
                        actual[j, k],
                    )
                    if key != (
                        pd.Timestamp("2022-03-10"),
                        "transmission_42_cash_own",
                        "TLT",
                        2,
                        7,
                        100000.0,
                        31,
                        30,
                        31,
                        30,
                    ):
                        raise ValueError(f"Unreviewed limit discrepancy {key}")
            request, trade = precise, actual
            rounding += ((request > 0) & (limits[i] != pennies[i])).sum(axis=1)
        submits[i] = request // factor
        fills[i] = trade // factor
        value = trade * close
        cash -= value.clip(min=0).sum(axis=1) * (1 + fee)
        sales = -value.clip(max=0).sum(axis=1) * (1 - fee)
        wait = (
            4 if day < pd.Timestamp("2017-09-05") else 3 if day < pd.Timestamp("2024-05-28") else 2
        )
        scheduled[i + wait] += sales
        unpaid += sales
        shares += trade
        assets = shares * close
        gross = assets.sum(axis=1)
        wealth = cash + unpaid + gross
        volume = np.abs(value).sum(axis=1)
        if (
            cash.min() < -1e-7
            or shares.min() < 0
            or not np.isfinite(wealth).all()
            or wealth.min() <= 0
            or np.any(gross > wealth + 1e-7)
        ):
            raise ValueError("Unfunded portfolio")
        daily[i] = np.column_stack(
            (
                wealth / nav - 1,
                volume / nav,
                volume * fee,
                cash,
                gross / wealth,
                (request != 0).sum(axis=1),
                (trade != 0).sum(axis=1),
            )
        )
        foreign[i] = assets[:, 5:-1].sum(axis=1) / wealth
        largest = np.maximum(largest, np.abs(value[:, 5:-1]).max(axis=1))
        nav = wealth
    if shares.any():
        raise ValueError("Missing liquidation")
    return daily, submits, fills, rounding, foreign, largest
