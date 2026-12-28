"""Extra stress tests and optional, reconciled sleeve-level attribution exports."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from .diversity import diversify
from .legs import leg_risks
from .replay import HERE, SPLIT, drift, inputs, net, sharpe, stats
from .reserve import reserve
from .run import GAS, OIL

BPS = 6.4


def final_book(c, fit, risk):
    return diversify(reserve(c, risk, floor=.50), c, fit)


def shifted_controls(r, fit, c, m, draws=200):
    """Translate whole risk schedules, conserving runs and approximate turnover.

    Use evaluation rows only. Permutations are diagnostic, never trading rules.
    Shift the joint sector budgets and calendar assignment. Preserve the
    actual within-block NAV drift and financing convention on every date.
    """
    ix = r.index >= SPLIT
    other = c.columns.difference(OIL + GAS)
    oil = m[OIL].sum(axis=1)
    schedule = np.column_stack([oil, m[GAS]])[ix]
    fixed = fit[other] / fit[other].sum()
    base = c[other].div(c[other].sum(axis=1), axis=0) * .10
    oil_ratio = c[OIL].div(c[OIL].sum(axis=1), axis=0)
    weights = m.to_numpy().copy()
    p = r.to_numpy()[ix]
    target = weights[ix]
    prior = weights[np.flatnonzero(ix)[0] - 1]
    idx = [r.columns.get_indexer(names) for names in [OIL, GAS, other]]
    c_net, c_fee = net(r, c)
    score = sharpe(c_net[ix])
    actual = sharpe(net(r, m)[0][ix]) - score
    rng = np.random.default_rng(20261223)
    shifts = rng.choice(np.arange(21, len(p)-20), draws, replace=False)
    null, costs = [], []
    for lag in shifts:
        s = np.roll(schedule, lag, axis=0)
        target[:, idx[0]] = oil_ratio.to_numpy()[ix] * s[:, :1]
        target[:, idx[1]] = s[:, 1:]
        target[:, idx[2]] = base.to_numpy()[ix] + np.outer(.90-s.sum(axis=1), fixed)
        traded = abs(np.diff(target, axis=0, prepend=prior[None, :])).sum(axis=1)
        fee = traded * BPS / 1e4
        daily = pd.Series((target * p).sum(axis=1) - fee)
        null.append(sharpe(daily) - score)
        costs.append(float((fee.mean() - c_fee[ix].mean()) * 252e4))
    return dict(draws=draws, at_least_actual=int(np.sum(np.array(null) >= actual)),
                quantiles=np.quantile(null, [.05, .5, .95]).tolist(),
                median_extra_bp=float(np.median(costs)))


def audit(r, fit, c, m):
    after = r.index >= SPLIT
    risk = leg_risks()
    result = {"schedule_shifts": shifted_controls(r, fit, c, m)}
    for lag in (1, 2, 5):
        ref = drift(r, fit, lag)
        w = final_book(ref, fit, risk)
        x, y = net(r, ref)[0][after], net(r, w)[0][after]
        result[f"nav_lag_{lag}"] = dict(dsr=sharpe(y)-sharpe(x),
                                       dann=stats(y)["ann"]-stats(x)["ann"])
    for key, w in [("C", c), ("M", m)]:
        returns, fee = net(r, w)
        gross = returns + fee
        # Additional convention: mark positions to market before rebalancing.
        pre = w.mul(1+r).div(1+gross, axis=0).shift(1, fill_value=0)
        cost = (w-pre).abs().sum(axis=1) * BPS / 1e4
        dd = np.log1p(returns).cumsum()
        result[key] = dict(
            fee_bp=float(fee.mean()*252e4), evaluation_fee_bp=float(fee[after].mean()*252e4),
            drift_adjusted=stats((gross-cost)[after]),
            training=stats(returns[~after]), trough=str((dd-dd.cummax()).idxmin().date()),
            max_oil=float(w[OIL].sum(axis=1).max()), max_gas=float(w[GAS].sum(axis=1).max()),
            max_single=float(w.max().max()), gross_error=float(abs(w.sum(axis=1)-1).max()),
        )
    return result


def export(directory, r, c, m):
    """No synthetic market fills. A mark is a NAV index of an entire sleeve."""
    directory.mkdir(parents=True, exist_ok=True)
    paths = {}
    holidays = USFederalHolidayCalendar().holidays(r.index.min(), r.index.max())
    prior_nav = (1+r).cumprod().shift(1, fill_value=1) * 100
    for book, w in [("C", c), ("M", m)]:
        daily, fee = net(r, w)
        paths[book] = daily
        paths[book + "_cost"] = fee
        # Opening positions are endowed, as in the champion. One row combines
        # that day's target change, outer fee and mark on the target position.
        prev = w.shift(1)
        prev.iloc[0] = w.iloc[0]
        delta = w - prev
        rows = pd.DataFrame({
            "date": r.index.repeat(len(w.columns)),
            "book": book, "sleeve": np.tile(w.columns, len(w)),
            "instrument": np.tile([k+" sleeve NAV" for k in w.columns], len(w)),
            "price": prior_nav.to_numpy().ravel(), "price_source": "SYNTH",
            "weight_from": prev.to_numpy().ravel(), "weight_to": w.to_numpy().ravel(),
            "qty_notional": delta.abs().to_numpy().ravel(),
            "side": np.select([delta.to_numpy().ravel() > 0, delta.to_numpy().ravel() < 0],
                              ["BUY", "SELL"], default="HOLD"),
            "cost_bps": BPS, "borrow_charge": 0.0,
            "holiday_trade": (r.index.isin(holidays).repeat(len(w.columns))
                              & (delta.to_numpy().ravel() != 0)).astype(int),
            "pnl_contrib": (w*r).to_numpy().ravel(),
        })
        rows["cost_stream"] = np.where(rows.qty_notional > 0, "trade", "mark")
        rows["cost_total"] = rows.qty_notional * BPS / 1e4
        path = directory / f"{book}_ledger.csv"
        rows.to_csv(path, index=False, mode="x")
        read = pd.read_csv(path, parse_dates=["date"], float_precision="round_trip")
        totals = read.groupby("date")[["pnl_contrib", "cost_total"]].sum()
        pd.testing.assert_index_equal(totals.index, r.index, check_names=False)
        np.testing.assert_allclose(totals.pnl_contrib-totals.cost_total, daily, atol=1e-12, rtol=0)
        np.testing.assert_allclose(totals.cost_total, fee, atol=1e-12, rtol=0)
        volume = read.groupby("sleeve").qty_notional.sum().reindex(w.columns)
        np.testing.assert_allclose(volume, w.diff().abs().sum(), atol=1e-10, rtol=0)
    pd.DataFrame(paths).to_csv(directory / "daily.csv", index_label="date", mode="x")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--export", type=Path, help="Fresh directory for ledger and daily CSVs")
    directory = args.parse_args().export
    r, fit, c, _ = inputs()
    m = final_book(c, fit, leg_risks())
    out = audit(r, fit, c, m)
    if directory:
        export(directory, r, c, m)
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
