"""Independent order and P&L replay. No simulator or strategy imports."""
from math import floor, fsum, sqrt

import numpy as np
import pandas as pd

ASSETS = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
SPLIT_DAY = pd.Timestamp("2023-05-05")


def _forecast(history, book):
    """Rebuild one decision from a trailing price slice ending at signal time."""
    current = history[-1]
    above = current > history[-200:].mean(axis=0)
    returns = history[-21:] / history[-22:-1] - 1
    volatility = returns.std(axis=0, ddof=1) * sqrt(252)

    def scale(k, budget, cap=1.):
        return min(cap, budget / volatility[k]) if volatility[k] else cap

    def lows(k):
        return sum(history[j, k] == history[j-20:j+1, k].min()
                   for j in range(len(history)-3, len(history))) / 3

    def brake(k):
        flags = 0
        for j in range(len(history)-3, len(history)):
            x = history[:j+1, k]
            damage = x[-1] / max(x[-42:]) - 1 < (-.04 if k == 2 else -.12)
            if x[-1] < fsum(x[-50:]) / 50 and (damage or x[-1] < fsum(x[-200:]) / 200):
                flags += 1
        return 1 - flags / 4

    weights = np.zeros(len(ASSETS))
    base = book == "reference"
    mix = (2/3, 1/3) if base else (.75, .25)
    for k, fraction in enumerate(mix):
        weights[k] = fraction * above[k] * scale(k, .2, .8)
        if not base:
            weights[k] += fraction * .6 * lows(k) * scale(k, .25)
            weights[k] *= brake(k)
    weights[2] = min(.6, max(0., 1 - sum(weights))) * scale(2, .16)
    if not base:
        weights[2] *= brake(2)
    weights[4] = above[4] * min(.4 if base else .6, max(0., 1 - sum(weights)))
    if base:
        for k, fraction in enumerate(mix):
            weights[k] += fraction * .4 * lows(k) * scale(k, .25)
    weights = .95 * weights / max(1., sum(weights))
    if book == "dollar":
        # Compute the new overlay separately from the vectorized allocation.
        spare = max(0., .95 - sum(weights))
        pressure = 0.
        for offset in range(10):
            window = history[len(history)-22-offset:len(history)-offset]
            sigma = (window[1:] / window[:-1] - 1).std(axis=0, ddof=1)
            score = (window[-1] / window[0] - 1) / (sigma * sqrt(21))
            pressure += max(0., min(score[4], 2.)) / 40
            if offset < 3:
                k = 0 if score[0] >= score[1] else 1
                if score[k] > 0:
                    weights[k] += spare * min(1., .25 / (sigma[k] * sqrt(252))) / 3
        weights[4] += pressure * sum(weights[:3])
        weights[:3] *= 1 - pressure
    return weights


def _check(actual, expected, label, tolerance):
    np.testing.assert_allclose(actual, expected, rtol=0, atol=tolerance,
                               equal_nan=False, err_msg=label)


def reconcile(prices, targets, start, stop, events, daily, orders, *, band, bps=7.,
              lag=1, capital=100000., liquidate=True, book=None):
    """Check simulator DataFrames against a cash and physical-share ledger.

    For a named book independently recompute signals. With book=None,
    audit execution for caller-supplied targets. All inputs must be date-aligned.
    A mismatch raises. The return value contains only aggregate diagnostics.
    """
    if book not in (None, "v2", "reference", "dollar"):
        raise ValueError("Unknown book")
    if (book in ("v2", "dollar") and band != .08) or (book == "reference" and band != 0):
        raise ValueError("Unexpected rebalance threshold")
    dates = prices.index
    lo, hi = dates.get_loc(pd.Timestamp(start)), dates.get_loc(pd.Timestamp(stop))
    if (lag < 1 or lo < 252 + lag or hi < lo or not targets.index.equals(dates)
            or not daily.index.equals(dates[lo:hi+1])):
        raise ValueError("Check dates, warmup and signal lag")
    marks = prices[ASSETS].to_numpy()
    weights = targets[ASSETS].to_numpy()
    bank = equity = capital
    shares = [0] * len(ASSETS)
    sales, income, expected, submissions = [], [], [], []
    fee = bps / 10000
    for j in range(lo, hi+1):
        day = dates[j]
        # Actual shares double on the split. Historical adjusted units stay fixed.
        if day == SPLIT_DAY:
            shares[0] *= 2
        units = [2 if day < SPLIT_DAY else 1, 1, 1, 1, 1]
        lots = [100 if day <= pd.Timestamp("2011-12-20") else 1, 1, 1, 1, 1]
        previous = marks[j-1] * units
        close = marks[j] * units
        bank += sum(x for when, x in sales if j == when)
        bank += sum(x for when, x in income if day > when)
        sales = [(when, x) for when, x in sales if j < when]
        income = [(when, x) for when, x in income if day <= when]
        earned = 0.
        for name, pay, amount in events.get(day, ()):
            k = ASSETS.index(name)
            receipt = shares[k] * units[k] * amount
            income.append((pay, receipt))
            earned += receipt

        t = j - lag
        goal = weights[t]
        if book:
            goal = _forecast(marks[t-201:t+1], book)
            _check(weights[t], goal, f"Signal on {dates[t]}", 1e-10)
        if not np.isfinite(goal).all() or min(goal) < 0 or sum(goal) > 1 + 1e-12:
            raise ValueError(f"Invalid target on {dates[t]}")
        wish = [floor(w * equity / p / lot) * lot - held
                for w, p, lot, held in zip(goal, previous, lots, shares)]
        if liquidate and j == hi:
            wish = [-q for q in shares]
        elif sum(abs(q) * p for q, p in zip(wish, previous)) < equity * band:
            wish = [0] * len(ASSETS)
        limit = [floor(p * 1.03 * 100) / 100 for p in previous]
        reserve = (1 + fee) * sum(max(q, 0) * p for q, p in zip(wish, limit))
        if reserve > bank:
            wish = [floor(q / lot * (bank / reserve)) * lot if q > 0 else q
                    for q, lot in zip(wish, lots)]
        # P&L uses carried quantities and price changes, independent of cash NAV.
        change = fsum(q * (p - prev) for q, p, prev in zip(shares, close, previous))
        traded = 0.
        wait = 2 + int(day < pd.Timestamp("2024-05-28")) + int(day < pd.Timestamp("2017-09-05"))
        for k, q in enumerate(wish):
            if not q:
                continue
            fill = q if q < 0 or close[k] < limit[k] else 0
            value = fill * close[k]
            traded += abs(value)
            submissions.append((day, dates[t], ASSETS[k], q, limit[k] if q > 0 else 0.,
                                fill, close[k], abs(value) * fee))
            if fill < 0:
                sales.append((j + wait, -value * (1 - fee)))
            else:
                bank -= value * (1 + fee)
            shares[k] += fill
        pnl = change + earned - traded * fee
        nav = equity + pnl
        blocked = sum(x for _, x in sales)
        claims = sum(x for _, x in income)
        exposure = sum(q * p for q, p in zip(shares, close))
        _check(nav, bank + blocked + claims + exposure, f"Cash balance on {day}", 1e-6)
        if min(shares) < 0 or bank < -1e-7 or nav <= 0 or exposure > nav + 1e-7:
            raise ValueError(f"Unfunded position on {day}")
        expected.append((pnl / equity, nav, bank, blocked, claims, earned, traded * fee,
                         traded / equity, exposure / nav, *(np.array(shares) * units)))
        equity = nav

    fields = ["date", "signal", "instrument", "shares_ordered", "buy_limit",
              "shares_filled", "auction_mark", "cost"]
    log = pd.DataFrame(submissions, columns=fields)
    if len(log) != len(orders):
        raise ValueError(f"Expected {len(log)} orders, received {len(orders)}")
    for field in fields:
        if field in ("buy_limit", "auction_mark", "cost"):
            _check(orders[field].to_numpy(float), log[field].to_numpy(float), field, 1e-9)
        else:
            np.testing.assert_array_equal(orders[field], log[field], err_msg=field)
    fields = ["ret", "nav", "cash", "unsettled", "receivable", "ex_income", "cost",
              "turnover", "gross", *ASSETS]
    replay = pd.DataFrame(expected, columns=fields, index=daily.index)
    for field in fields:
        tol = 0 if field in ASSETS else 1e-12 if field in ("ret", "gross", "turnover") else 1e-6
        _check(daily[field], replay[field], field, tol)
    return {"sessions": len(daily), "orders": len(log), "fills": int(log.shares_filled.ne(0).sum()),
            "max_abs_return_error": float((daily.ret - replay.ret).abs().max()),
            "max_abs_nav_error": float((daily.nav - replay.nav).abs().max())}
