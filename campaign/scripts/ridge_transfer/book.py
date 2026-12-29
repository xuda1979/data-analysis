"""Independent cash ledger. Carry split-adjusted units and sum account balances."""

from decimal import Decimal

import numpy as np
import pandas as pd

from .. import champion_etf as etf


def settings(name):
    return {
        "band": 0.0 if name == "reference" else 0.08,
        "partial": name in ("partial", "joint"),
        "defer": name in ("defer", "joint"),
    }


class Accounts:
    def __init__(self, p, e, dates):
        self.clock = dates
        self.signals = p.index[-len(dates) - 3 :]
        if not self.signals[3:].equals(dates) or self.signals[0] != pd.Timestamp("2016-12-28"):
            raise ValueError("Session history mismatch")
        self.closes = p[etf.TRADED].loc[self.signals[2:]].to_numpy()
        self.lots = np.ones((len(dates), 5), dtype=np.int64)
        self.lots[dates < etf.SPLIT, 0] = 2
        self.limits = (
            np.array(
                [
                    [int(103 * Decimal(str(v)) * int(n)) for v, n in zip(mark, lot, strict=True)]
                    for mark, lot in zip(self.closes[:-1], self.lots, strict=True)
                ]
            )
            / 100
        )
        self.dividends = [[] for day in dates]
        for d, events in e.items():
            for ticker, pay, value in events:
                if ticker in etf.TRADED:
                    self.dividends[dates.get_loc(d)].append(
                        (etf.TRADED.index(ticker), dates.searchsorted(pay, side="right"), value)
                    )

    def run(self, books, *, lag=1, bps=7, capital=100000.0):
        if lag not in (1, 2, 3) or not 0 < bps < 10000 or not 0 < capital < np.inf:
            raise ValueError("Invalid assumptions")
        for t in books.values():
            if list(t) != etf.TRADED or not t.index[-len(self.signals) :].equals(self.signals):
                raise ValueError("Invalid target grid")
        goals = np.stack(
            [w.loc[self.signals[3 - lag : -lag]].to_numpy() for w in books.values()], axis=1
        )
        if (
            not np.isfinite(goals).all()
            or goals.min() < 0
            or goals.sum(axis=2).max() > 0.95 + 1e-12
        ):
            raise ValueError("Exposure breach")
        n, m, k = goals.shape
        fee = bps / 10000
        threshold = np.array([settings(b)["band"] for b in books])
        partial = np.array([settings(b)["partial"] for b in books])
        defer = np.array([settings(b)["defer"] for b in books])
        deadline = np.full(m, -1)
        pos = np.zeros((m, k), dtype=np.int64)
        money = np.full(m, capital, dtype=float)
        nav = money.copy()
        sale = np.zeros((n + 5, m))
        payment = np.zeros_like(sale)
        earned = np.zeros(m)
        daily = np.empty((n, m, 7))
        submitted = np.empty((n, m, k), dtype=np.int64)
        filled = np.empty_like(submitted)
        pending = np.empty((n, m))
        delay_days = np.zeros(m, dtype=int)
        for i, day in enumerate(self.clock):
            money += sale[i] + payment[i]
            earned -= payment[i]
            for j, d, x in self.dividends[i]:
                income = x * pos[:, j]
                earned += income
                payment[d] += income
            lots = self.lots[i]
            prior = self.closes[i] * lots
            raw = np.floor(nav[:, None] * goals[i] / prior).astype(np.int64) - pos // lots
            raw[(np.abs(raw) * prior).sum(axis=1) < threshold * nav] = 0
            if i == n - 1:
                raw = -pos // lots
            protect = (raw < 0) & ((np.arange(k) < 2) | (goals[i] == 0))
            if 0 < i < n - 1 and partial.any():
                size = (np.abs(raw) * prior * ~protect).sum(axis=1)
                keep = np.maximum(0, 1 - 0.04 * nav / np.where(size > 0, size, 1.0))
                shrink = np.trunc(raw * keep[:, None]).astype(np.int64)
                raw = np.where((partial[:, None] & ~protect), shrink, raw)
            buys = raw.clip(min=0)
            cost = (buys * self.limits[i]).sum(axis=1) * (1 + fee)
            ratio = np.minimum(1, money.clip(min=0) / np.where(cost > 0, cost, 1))
            funded = np.floor(buys * ratio[:, None]).astype(np.int64)
            sent = raw - buys + funded
            earlier = sale[i + 1 : i + 5]
            if 0 < i < n - 1 and defer.any():
                eligible = (-sent).clip(min=0) * ~protect
                optional = (eligible * prior).sum(axis=1)
                shortage = ((buys - funded) * prior).sum(axis=1)
                allowed = defer & (deadline != i) & (optional > 0)
                part = np.minimum(shortage, earlier.sum(axis=0)) / np.where(
                    optional > 0, optional, 1.0
                )
                held = np.floor(eligible * np.clip(part * allowed, 0, 1)[:, None]).astype(np.int64)
                sent += held
                active = held.sum(axis=1) > 0
                delay_days += active
                reset = active & (deadline < i)
                deadline[reset] = i + 1 + np.argmax(earlier[:, reset] > 0, axis=0)
            if ((sent.clip(min=0) * self.limits[i]).sum(axis=1) * (1 + fee) > money + 1e-7).any():
                raise ValueError("Unfunded order")
            close = self.closes[i + 1]
            trade = np.where((sent > 0) & (close * lots >= self.limits[i]), 0, sent)
            submitted[i] = sent
            filled[i] = trade
            dollars = trade * lots * close
            money -= dollars.clip(min=0).sum(axis=1) * (1 + fee)
            wait = (
                4
                if day < pd.Timestamp("2017-09-05")
                else 3
                if day < pd.Timestamp("2024-05-28")
                else 2
            )
            sale[i + wait] += (-dollars).clip(min=0).sum(axis=1) * (1 - fee)
            pos += trade * lots
            securities = (pos * close).sum(axis=1)
            blocked = earlier.sum(axis=0)
            value = money + blocked + earned + securities
            activity = np.abs(dollars).sum(axis=1)
            if (
                not np.isfinite(value).all()
                or value.min() <= 0
                or money.min() < -1e-7
                or pos.min() < 0
                or (securities > value + 1e-7).any()
            ):
                raise ValueError("Invalid portfolio")
            daily[i] = np.column_stack(
                [
                    value / nav - 1,
                    activity / nav,
                    activity * fee,
                    money,
                    securities / value,
                    (sent != 0).sum(axis=1),
                    (trade != 0).sum(axis=1),
                ]
            )
            pending[i] = blocked / value
            nav = value
        if pos.any():
            raise ValueError("Unclosed positions")
        return daily, submitted, filled, pending.mean(axis=0), delay_days
