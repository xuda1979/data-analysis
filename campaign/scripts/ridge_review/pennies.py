"""Additional exact-cent check for split-free sessions under T+1 settlement."""

from decimal import Decimal

import numpy as np

ASSETS = ["SMH", "QQQ", "GLD", "TLT", "UUP"]


def verify(p, w, daily, orders, *, band, lag=1, bps=7, capital=100000.0, liquidate=False):
    """Return the number of changed buy limits. Fail on any size or fill change.

    The caller checks the calendar, corporate actions and full ledger separately.
    Only previous NAV and the change in outstanding income come from that ledger.
    """
    if (
        not p.index.equals(w.index)
        or list(w) != ASSETS
        or not 1 <= len(daily) <= 252
        or lag not in (1, 2)
        or not 0 <= band <= 1
        or not 0 <= bps < 10000
        or not 0 < capital < np.inf
    ):
        raise ValueError("Unexpected order settings or dates")
    start = p.index.get_loc(daily.index[0])
    if start < lag or not daily.index.equals(p.index[start : start + len(daily)]):
        raise ValueError("Unaligned execution dates")
    prices = p[ASSETS].to_numpy()
    goals = w.to_numpy()
    log = iter(orders.itertuples(index=False))
    fee = Decimal(str(bps)) / 10000
    bank = Decimal(str(capital))
    release = [Decimal(0)] * (len(daily) + 2)
    nav, outstanding, changed = capital, Decimal(0), 0
    held = [0] * len(ASSETS)
    for i, row in enumerate(daily.itertuples()):
        j = start + i
        before, close = prices[j - 1], prices[j]
        unpaid = Decimal(str(row.receivable))
        bank += release[i] + outstanding + Decimal(str(row.ex_income)) - unpaid
        outstanding = unpaid
        goal = goals[j - lag]
        change = [int(nav * x / a) - h for x, a, h in zip(goal, before, held)]
        if liquidate and i == len(daily) - 1:
            change = [-h for h in held]
        elif sum(abs(q) * a for q, a in zip(change, before)) < band * nav:
            change = [0] * len(held)

        limits = [Decimal(int(Decimal(str(a)) * 103)) / 100 for a in before]
        reserve = (1 + fee) * sum(max(0, q) * cap for q, cap in zip(change, limits))
        if reserve > bank:
            change = [int(q * bank / reserve) if q > 0 else q for q in change]
        for k, q in enumerate(change):
            if q == 0:
                continue
            price = Decimal(str(close[k]))
            fill = q if q < 0 or price < limits[k] else 0
            order = next(log, None)
            if (
                order is None
                or order.date != row.Index
                or order.signal != p.index[j - lag]
                or order.instrument != ASSETS[k]
                or order.shares_ordered != q
                or order.shares_filled != fill
                or order.auction_mark != close[k]
                or order.buy_limit != (int(before[k] * 1.03 * 100) / 100 if q > 0 else 0)
            ):
                raise ValueError(f"Order or fill discrepancy on {row.Index} for {ASSETS[k]}")
            if q > 0:
                changed += int(Decimal(str(order.buy_limit)) != limits[k])
                bank -= fill * price * (1 + fee)
            else:
                release[i + 2] -= fill * price * (1 - fee)
            held[k] += fill
        if abs(float(bank) - row.cash) > 1e-6 or held != [getattr(row, a) for a in ASSETS]:
            raise ValueError(f"Cash or position discrepancy on {row.Index}")
        nav = row.nav
    if next(log, None) is not None:
        raise ValueError("Unexpected extra orders")
    return changed
