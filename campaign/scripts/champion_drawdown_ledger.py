"""Instrument-level reconciliation of the new drawdown research books."""
import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar


def blotter(name, daily, raw, units, rates, borrow):
    """Build mark, transaction and short-financing records from end-of-day units."""
    clock = daily.index
    holidays = USFederalHolidayCalendar().holidays(clock[0], clock[-1])
    previous = daily.nav.shift(1, fill_value=1.)
    frames = []
    for j, symbol in enumerate(raw):
        q = pd.Series(units[:, j], index=clock)
        open_units = q.shift(1, fill_value=0.)
        price = raw[symbol].dropna().reindex(clock, method="ffill")
        native = raw[symbol].dropna().index.intersection(clock)
        days = native.to_series().diff().dt.days.reindex(clock).fillna(0)
        first = price.shift(1, fill_value=price.iloc[0])
        volume = (q - open_units) * price / previous
        fee = volume.abs() * rates[:, j]
        rent = -open_units.clip(upper=0.) * first / previous * days * borrow / 365.
        pnl = open_units * (price - first) / previous
        common = pd.DataFrame({
            "book": name, "instrument": symbol,
            "sleeve": "calendar_proxy" if symbol == "DHHNGSP" else "etf",
            "price_source": "SPOT_PROXY" if symbol == "DHHNGSP" else "REAL",
            "price": price, "previous_mark": first, "current_mark": price,
            "holiday_trade": clock.isin(holidays).astype(int),
            "weight_from": open_units * first / previous, "weight_to": q * price / daily.nav,
            "qty_notional": 0., "cost_bps": 0., "borrow_charge": 0.,
            "cost_total": 0., "pnl_contrib": 0., "unit_change": 0.,
        }, index=clock)
        trade = common.assign(cost_stream="trade", qty_notional=volume.abs(),
                              side=np.where(volume > 0, "BUY", "SELL"), unit_change=q-open_units,
                              cost_total=fee, cost_bps=rates[:, j]*10000)
        mark = common.assign(cost_stream="mark", price=first, side="MARK", pnl_contrib=pnl)
        financing = common.assign(cost_stream="borrow", price=first, side="BORROW",
                                  cost_total=rent, borrow_charge=rent)
        frames.extend([trade[volume != 0], mark[open_units != 0], financing[rent != 0]])
    return pd.concat(frames).sort_index(kind="stable").rename_axis("date")


def reconcile(daily, rows):
    sums = rows.groupby(level=0)[["qty_notional", "cost_total", "borrow_charge", "pnl_contrib"]].sum()
    if not sums.index.isin(daily.index).all() or not np.isfinite(sums).all().all():
        raise ValueError("Invalid trade records")
    sums = sums.reindex(daily.index, fill_value=0.)
    errors = {
        "turnover": float((sums.qty_notional - daily.turnover).abs().max()),
        "borrow": float((sums.borrow_charge - daily.borrow).abs().max()),
        "cost": float((sums.cost_total - daily.fee - daily.borrow).abs().max()),
        "return": float((sums.pnl_contrib - sums.cost_total - daily.ret).abs().max()),
    }
    if max(errors.values()) >= 1e-12:
        raise ValueError(f"Unreconciled ledger {errors}")
    return errors
