"""Unlevered ETF study for PR #5. See ETF_VALIDATION.md for the frozen protocol."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "scripts"

from .champion_drawdown import ETF_DIR, etf_signal

TRADED = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
UNIVERSE = TRADED + ["XLP", "XLV", "XLE"]
CUTOFF = pd.Timestamp("2026-08-28")
FIRST_TEST = pd.Timestamp("2026-09-08")
LAST_TEST = pd.Timestamp("2026-12-24")
SPLIT = pd.Timestamp("2023-05-05")  # two SMH split-adjusted units per old share
ROOT = Path(__file__).resolve().parents[2]


def read_prices(extension=None, end=CUTOFF):
    """Use each ETF's native sessions. Late observations never fill archive gaps."""
    if end > CUTOFF:
        raise ValueError("Pass new bars separately")
    raw = {}
    for symbol in UNIVERSE:
        x = pd.read_csv(ETF_DIR / (symbol + ".csv"), index_col="date", parse_dates=True)
        validate(x[["close"]])
        raw[symbol] = x.close.loc[:end]
    df = pd.DataFrame(raw).loc[max(x.index[0] for x in raw.values()):]
    validate(df)
    if extension is not None:
        new = pd.read_csv(extension, index_col="date", parse_dates=True)
        validate(new)
        if (df.index[-1] != CUTOFF or new.index[0] != pd.Timestamp("2026-08-31")
                or list(new.columns) != UNIVERSE):
            raise ValueError("Overlapping or non-contiguous input")
        df = pd.concat([df, new])
    validate(df)
    return df


def validate(prices):
    idx = prices.index
    if (prices.empty or idx.hasnans or not idx.is_unique or not idx.is_monotonic_increasing
            or not prices.columns.is_unique or (idx.dayofweek >= 5).any()
            or not np.isfinite(prices).all().all() or (prices <= 0).any().any()
            or (idx.to_series().diff().dt.days > 5).any()):
        raise ValueError("Bad ETF marks or sessions")


def actions(path):
    """Dollars per split-adjusted unit. Never feed this into forecasts."""
    if path is None:
        return {}
    df = pd.read_csv(path, parse_dates=["ex_date", "pay_date"])
    if (df.empty or df.isna().any().any() or not set(df.symbol).issubset(TRADED)
            or df.duplicated(["symbol", "ex_date"]).any() or (df.pay_date < df.ex_date).any()
            or not np.isfinite(df.amount).all() or (df.amount <= 0).any()):
        raise ValueError("Invalid or duplicate distribution")
    dates = defaultdict(list)
    for row in df.itertuples():
        dates[row.ex_date].append((row.symbol, row.pay_date, row.amount))
    return dict(dates)


def signals(p, *, baseline=False, budget=.20, window=200):
    """Targets as of this close. The simulator trades on a later session."""
    if baseline:
        # Only the long legs of PR #5. UNG is unused when short=False.
        w = etf_signal(p.assign(UNG=1.), short=False)
        return .95 * w.reindex(columns=TRADED, fill_value=0.)
    r = p.pct_change(fill_method=None)
    vol = r.rolling(21).std() * np.sqrt(252)
    upside = (504 * r.clip(lower=0).pow(2).rolling(21).mean()).pow(.5)
    above = p.gt(p.rolling(window).mean())
    breadth = above[["QQQ", "SMH", "XLP", "XLV", "XLE"]].mean(axis=1)
    w = pd.DataFrame(0., index=p.index, columns=TRADED)
    for name in ("QQQ", "SMH"):
        risk = (vol[name] + upside[name]) / 2
        long = (above[name].astype(float) + breadth) / 2
        low = p[name].eq(p[name].rolling(21).min()).rolling(3).mean()
        w[name] = .5 * (long * (budget / risk).clip(upper=.90)
                        + .40 * low * (.25 / vol[name]).clip(upper=1.))
    room = (1 - w.sum(axis=1)).clip(lower=0.)
    hedge = r.TLT.rolling(63).corr(r.QQQ) < 0
    w.TLT = room * .5 * (.14 / vol.TLT).clip(upper=1.) * hedge
    w.GLD = (room - w.TLT).clip(upper=.65) * (.16 / vol.GLD).clip(upper=1.)
    w.UUP = (1 - w.sum(axis=1)).clip(0., .45) * above.UUP
    return .96 * w.div(w.sum(axis=1).clip(lower=1.), axis=0)


def simulate(prices, targets, start, stop, events, *, capital=100000., bps=7.,
             band=.16, lag=1, premium=.03, liquidate=True):
    """Pre-size whole shares. Never spend an unsettled sale or unpaid dividend."""
    validate(prices)
    if (not prices.index.equals(targets.index) or list(targets.columns) != TRADED
            or not isinstance(lag, int) or lag < 1 or not 0 <= bps < 10000
            or not 0 < capital < np.inf or not 0 <= band <= 1 or not 0 <= premium < 1):
        raise ValueError("Invalid order settings")
    ix = prices.index
    clock = prices.loc[start:stop].index
    if clock.empty or ix.get_loc(clock[0]) < 252 + lag:
        raise ValueError("Insufficient warmup")
    if any(clock[0] <= d <= clock[-1] and d not in clock for d in events):
        raise ValueError("Missing ex-date")
    w = targets.shift(lag).loc[clock].to_numpy()
    if not np.isfinite(w).all() or (w < 0).any() or (w.sum(axis=1) > 1+1e-12).any():
        raise ValueError("Invalid allocation")
    price = prices[TRADED].to_numpy()
    cash = last = capital
    blocked = defaultdict(float)
    dividends = defaultdict(float)
    qty = np.zeros(len(TRADED), dtype=np.int64)
    rows, trades = [], []
    fee = bps / 10000
    for i, day in enumerate(clock):
        j = ix.get_loc(day)
        prev, close = price[j-1], price[j]
        cash += blocked.pop(i, 0.)
        for paid in list(dividends):
            if paid < day:  # wait until after the payment day
                cash += dividends.pop(paid)
        earned = 0.
        for symbol, pay, amount in events.get(day, ()):
            receipt = qty[TRADED.index(symbol)] * amount
            earned += receipt
            dividends[pay] += receipt

        # The target depends on yesterday's NAV and prices. Eligibility uses
        # yesterday's data and the known settlement schedule only.
        # The predecessor HOLDRS required 100-share lots. Distinguish
        # historical exchange shares from units in the split-adjusted file.
        factor = np.ones(len(TRADED), dtype=np.int64)
        if day < SPLIT:
            factor[0] = 2
        lots = factor.copy()
        if day <= pd.Timestamp("2011-12-20"):
            lots[0] *= 100
        desired = np.floor(last * w[i] / prev / lots).astype(np.int64) * lots
        change = desired - qty
        if np.abs(change) @ prev < band * last:
            change[:] = 0
        if liquidate and i == len(clock)-1:
            change = -qty
        limits = np.floor(prev * factor * (1 + premium) * 100) / (100 * factor)
        buys = change.clip(min=0)
        reserve = (buys @ limits) * (1 + fee)
        if reserve > cash:
            buys = np.floor((buys / lots) * (cash / reserve)).astype(np.int64) * lots
        submitted = buys + change.clip(max=0)
        # A buy at the limit is not assumed to fill. Sales use closing auctions.
        filled = np.where((submitted > 0) & (close >= limits), 0, submitted)
        amounts = filled * close
        costs = np.abs(amounts) * fee
        cash -= amounts.clip(min=0).sum() * (1 + fee)
        # Reserve an extra exchange session beyond ordinary settlement
        # for differences between market and banking calendars.
        wait = 4 if day < pd.Timestamp("2017-09-05") else 3 if day < pd.Timestamp("2024-05-28") else 2
        blocked[i+wait] += -amounts.clip(max=0).sum() * (1 - fee)
        qty += filled
        nav = cash + sum(blocked.values()) + sum(dividends.values()) + qty @ close
        if (qty < 0).any() or cash < -1e-7 or nav <= 0 or not np.isfinite(nav):
            raise ValueError("Cash or position breach")
        for k in np.flatnonzero(submitted):
            trades.append((day, ix[j-lag], TRADED[k], submitted[k]/factor[k],
                           limits[k]*factor[k] if submitted[k] > 0 else 0.,
                           filled[k]/factor[k], close[k]*factor[k], costs[k]))
        rows.append((day, nav/last-1, nav, cash, sum(blocked.values()), sum(dividends.values()),
                     earned, costs.sum(), np.abs(amounts).sum()/last, qty @ close/nav, *qty))
        last = nav
    daily = pd.DataFrame(rows, columns=[
        "date", "ret", "nav", "cash", "unsettled", "receivable", "ex_income", "cost",
        "turnover", "gross", *TRADED]).set_index("date")
    orders = pd.DataFrame(trades, columns=[
        "date", "signal", "instrument", "shares_ordered", "buy_limit", "shares_filled",
        "auction_mark", "cost"])
    # Independent position-change and mark reconciliation on every date.
    positions = daily[TRADED]
    held = positions.shift(1, fill_value=0)
    moves = prices[TRADED].diff().loc[clock]
    pnl = (held * moves).sum(axis=1) + daily.ex_income - daily.cost
    cost_check = ((positions-held).abs() * prices.loc[clock, TRADED]).sum(axis=1) * fee
    np.testing.assert_allclose(cost_check, daily.cost, rtol=0, atol=1e-8)
    np.testing.assert_allclose(pnl / daily.nav.shift(1, fill_value=capital), daily.ret,
                               rtol=0, atol=1e-12)
    return daily, orders


def cash_rates(clock, supplement=None):
    """Lag Treasury observations two calendar days. No interest goes to the book."""
    path = ROOT / "research/data/panel/DGS3MO.csv"
    series = pd.read_csv(path, index_col=0, parse_dates=True)["DGS3MO"].dropna()
    # FRED DGS3MO via https://fred.stlouisfed.org/data/DGS3MO (2026-12-23 release).
    tail = pd.Series([4.39, 4.39, 4.39, 4.40, 4.42, 4.45, 4.45],
                     index=pd.bdate_range("2026-12-14", "2026-12-22"))
    series = pd.concat([series, tail[tail.index > series.index.max()]])
    if supplement is not None:
        if (not supplement.index.is_unique or not supplement.index.is_monotonic_increasing
                or not np.isfinite(supplement).all()):
            raise ValueError("Invalid Treasury series")
        series = pd.concat([series, supplement.loc[supplement.index > series.index[-1]]])
    prior = series.reindex(clock - pd.Timedelta(days=2), method="ffill",
                           tolerance=pd.Timedelta(days=7))
    if prior.isna().any():
        raise ValueError("Missing dated Treasury reference")
    days = clock.to_series().diff().dt.days.fillna(1)
    return prior.to_numpy() * days / 36500


def sharpe(r):
    return float(np.sqrt(252) * r.mean() / r.std(ddof=1))


def measures(daily, supplement=None):
    r = daily.ret
    excess = r - cash_rates(r.index, supplement)
    nav = (1+r).cumprod()
    dd = nav / nav.cummax().clip(lower=1.) - 1.
    days = (r.index[-1] - r.index[0]).days
    return dict(rows=len(r), start=str(r.index[0].date()), end=str(r.index[-1].date()),
                total=float(nav.iloc[-1]-1), cagr=float(nav.iloc[-1]**(365.25/days)-1.),
                ann_252=float(nav.iloc[-1]**(252/len(nav))-1.),
                drawdown=float(-dd.min()), trough=str(dd.idxmin().date()),
                zero_sharpe=sharpe(r), excess_sharpe=sharpe(excess),
                turnover_252=float(daily.turnover.mean()*252),
                costs=float(daily.cost.sum()), dividends=float(daily.ex_income.sum()),
                min_cash=float(daily.cash.min()), max_gross=float(daily.gross.max()),
                annual_returns={str(y): float((1+x).prod()-1) for y, x in r.groupby(r.index.year)})


def screen(model, reference):
    return {"sharpe": model["excess_sharpe"] >= 2 and model["zero_sharpe"] >= 2,
            "return": model["cagr"] > reference["cagr"],
            "drawdown": model["drawdown"] < reference["drawdown"]}


def uncertainty(daily, base, block, samples=5000, supplement=None):
    """Paired circular block resampling. Conditional on the two rules."""
    if not daily.index.equals(base.index):
        raise ValueError("Unpaired paths")
    r, ref = daily.ret.to_numpy(), base.ret.to_numpy()
    excess = r - cash_rates(daily.index, supplement).to_numpy()
    n = len(r)
    rng = np.random.default_rng(20261225)

    def measures_at(x):
        z = np.log1p(x).cumsum(axis=1)
        peaks = np.maximum.accumulate(z, axis=1).clip(min=0)
        dd = -np.expm1((z-peaks).min(axis=1))
        return np.expm1(z[:, -1]*252/n), dd

    draws = []
    for start in range(0, samples, 100):
        size = min(100, samples-start)
        first = rng.integers(n, size=(size, (n+block-1)//block, 1))
        ix = ((first + np.arange(block)) % n).reshape(size, -1)[:, :n]
        gain, dd = measures_at(r[ix])
        other, dd0 = measures_at(ref[ix])
        x = excess[ix]
        sr = np.sqrt(252)*x.mean(axis=1)/x.std(axis=1, ddof=1)
        draws.append(np.column_stack([sr, gain-other, dd0-dd]))
    draws = np.vstack(draws)
    return {name: np.quantile(values, [.025, .975]).tolist()
            for name, values in zip(["excess_sharpe", "delta_ann_252", "dd_reduction"], draws.T)}


def compare(prices, start, stop, events, *, output=None, stress=False):
    books = {}
    result = {}
    for name, base in (("breadth", False), ("reference", True)):
        signal = signals(prices, baseline=base)
        band = 0. if base else .16
        path, orders = simulate(prices, signal, start, stop, events, band=band)
        books[name] = path
        result[name] = measures(path)
        result[name]["unfilled"] = int((orders.shares_filled == 0).sum())
        if output:
            output.mkdir(parents=True, exist_ok=True)
            path.to_csv(output / (name + "_daily.csv"))
            orders.to_csv(output / (name + "_orders.csv"), index=False)
        if stress:
            checks = {"double_cost": {"bps": 14.}, "lag_two": {"lag": 2},
                      "ten_thousand": {"capital": 10000.}, "no_income": {}}
            result[name]["sensitivity"] = {}
            for variant, args in checks.items():
                income = {} if variant == "no_income" else events
                d, _ = simulate(prices, signal, start, stop, income, band=band, **args)
                m = measures(d)
                result[name]["sensitivity"][variant] = {k: m[k] for k in (
                    "total", "cagr", "drawdown", "zero_sharpe", "excess_sharpe")}
    result["screen"] = screen(result["breadth"], result["reference"])
    if stress:
        sizes = [5, 10] if len(books["breadth"]) < 252 else [21, 63]
        result["paired_intervals"] = {str(k): uncertainty(books["breadth"], books["reference"], k)
                                      for k in sizes}
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def study(extension=None, payments=None, output=None):
    p = read_prices(extension)
    events = actions(payments)
    windows = {"development_price": ("2008-03-31", "2020-12-31"),
               "since_2013_price": ("2013-01-02", "2020-12-31"),
               "historical": ("2017-01-03", CUTOFF), "later": ("2021-01-04", CUTOFF)}
    result = {"inputs": {s: digest(ETF_DIR / f"{s}.csv") for s in UNIVERSE},
              "extension": digest(extension) if extension else None,
              "distributions": digest(payments) if payments else None}
    if extension:
        expected = pd.bdate_range("2026-08-31", LAST_TEST).difference(
            pd.to_datetime(["2026-09-07", "2026-11-26"]))
        if not p.loc["2026-08-31":LAST_TEST].index.equals(expected):
            raise ValueError("Incomplete 2026 validation window")
        windows["reserved"] = (FIRST_TEST, LAST_TEST)
    for name, (start, stop) in windows.items():
        result[name] = compare(p, start, stop, {} if name.endswith("_price") else events,
                               output=output / name if output else None,
                               stress=name in ("later", "reserved"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extension", type=Path)
    parser.add_argument("--distributions", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    result = study(args.extension, args.distributions, args.output)
    doc = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
    if args.output:
        (args.output / "report.json").write_text(doc + "\n", encoding="utf-8")
    print(doc)


if __name__ == "__main__":
    main()
