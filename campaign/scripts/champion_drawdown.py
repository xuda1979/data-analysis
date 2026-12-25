"""Rebuild drawdown candidates on the corrected ITER61 clock.

Orders use earlier prices and NAV. A blank order holds units. Only a
position already on the books earns a move. No cash yield or outside leverage.
Run from the repository root with --output pointing at a new directory.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "scripts"

from . import champion_audit as audit
from .champion_drawdown_ledger import blotter, reconcile
from . import champion_gas as gas
from . import rawew13v2_build as builder

ETF_DIR = gas.AGENTS / "chief/coord/DATA_ETF_MORE/work_r2/backup_pre_extend"
FUNDS = ("SMH", "QQQ", "GLD", "UNG", "XLE", "UUP")
GAS = "DHHNGSP"


def inputs(clock):
    files = {name: ETF_DIR / f"{name}.csv" for name in FUNDS}
    prices = {}
    for name, file in files.items():
        x = pd.read_csv(file, index_col="date", parse_dates=True)["close"]
        if not x.index.is_unique or not x.index.is_monotonic_increasing or x.index.hasnans:
            raise ValueError(f"Invalid {name} calendar")
        prices[name] = x.loc[:clock[-1]]
    funds = pd.DataFrame(prices).loc[max(x.index[0] for x in prices.values()):]
    spot = gas._prices().loc[:clock[-1]].rename(GAS)
    native = funds.loc[clock[0]:]
    if (len(native) != 4634 or len(spot.loc[clock[0]:]) != 4641 or not native.index.isin(clock).all()
            or not spot.loc[clock[0]:].index.isin(clock).all() or not np.isfinite(funds).all().all()
            or (funds <= 0).any().any() or native.index[0] != clock[0]
            or native.index[-1] != clock[-1]):
        raise ValueError("Unexpected history or missing market marks")
    files[GAS] = gas.RAW_GAS
    return funds, spot, {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in files.items()}


def etf_signal(funds, *, trend_days=200, dip=.4, short=True, dollar=True):
    """Close-of-day signal. Execution always happens in a later session."""
    vol = funds.pct_change(fill_method=None).rolling(21).std() * np.sqrt(252)
    avg = funds.rolling(trend_days).mean()
    above = funds > avg
    w = pd.DataFrame(index=funds.index)
    equity = {"SMH": 2/3, "QQQ": 1/3}
    for name, fraction in equity.items():
        w[name] = fraction * (.20 / vol[name]).clip(upper=.80) * above[name]
    w["GLD"] = (1 - w.sum(axis=1)).clip(upper=.60) * (.16 / vol.GLD).clip(upper=1)
    w["UUP"] = (1 - w.sum(axis=1)).clip(upper=.40) * above.UUP * float(dollar)
    winter = funds.index.month.isin([11, 12, 1, 2, 3])
    weak = (funds.UNG <= funds.UNG.rolling(126).mean()) & (funds.XLE <= avg.XLE)
    gas_short = (.06 / vol.UNG).clip(upper=.15).where(winter & weak & short, 0.)
    w = w.mul(((1 - gas_short) / w.sum(axis=1)).clip(upper=1.), axis=0)
    w["UNG"] = -gas_short
    # Separate short-horizon reversal overlay. Use one third per fresh low
    # over the three most recent closes, then normalize the entire basket.
    for name, fraction in equity.items():
        low = funds[name].eq(funds[name].rolling(21).min())
        w[name] += fraction * dip * (.25 / vol[name]).clip(upper=1) * low.rolling(3).mean()
    return w.div(w.abs().sum(axis=1).clip(lower=1.), axis=0)


def calendar_signal(dates, ung, *, delay=0, adjust=True):
    """Test a seasonal extension of C5ngsum with no winter gas exposure."""
    if delay < 0:
        raise ValueError("Negative order delay")
    weekday = np.array([.5, .5, -.5, -1., 1., 0., 0.])[dates.dayofweek]
    season = np.select([dates.month.isin(range(4, 10)), dates.month.isin([10, 11])],
                       [1., .5], default=0.)
    position = pd.Series(.20 * weekday * season, index=dates)
    if adjust:
        vol = ung.pct_change(fill_method=None).rolling(21).std()
        prev = vol.reindex(dates - pd.Timedelta(days=1), method="ffill")
        position *= (.03 / prev.set_axis(dates)).clip(upper=1.25)
    return position.shift(delay, fill_value=0.)


def replay(prices, targets, clock, *, bps=7., borrow=.03, gas_spread=0., gas_lag=5,
           ledger_name=None, output=None):
    """Fix unit counts before the fill. Settle prior holdings and debit trades.

    Prices contain warmup rows and native dates. On the comparison clock
    require explicit orders on every native quote. On other dates carry units.
    Fees, turnover and borrow in the output are fractions of previous NAV.
    """
    if (prices.empty or clock.empty or not prices.index.equals(targets.index)
            or any(d.hasnans or not d.is_monotonic_increasing or not d.is_unique
                   for d in (prices.index, clock))
            or not prices.columns.is_unique or not prices.columns.equals(targets.columns)
            or not np.isfinite([bps, borrow, gas_spread]).all() or gas_lag < 1
            or min(bps, borrow, gas_spread) < 0 or (gas_spread and GAS not in prices)):
        raise ValueError("Invalid ledger inputs")
    quotes = prices.loc[clock[0]:clock[-1]]
    if (not quotes.index.isin(clock).all() or quotes.isna().all().any()
            or np.isinf(prices).any().any() or (prices <= 0).any().any()):
        raise ValueError("Unexpected calendar or invalid mark")
    orders = targets.reindex(clock).copy()
    if (not orders.isna().equals(quotes.reindex(clock).isna())
            or (orders.abs().sum(axis=1) > 1 + 1e-12).any()):
        raise ValueError("Bad order calendar or leverage")
    # The ETF book uses the last NAV. For any book holding the gas proxy
    # use NAV through the fifth strictly earlier gas observation, even when
    # rebalancing other assets. Nothing is sized from a current closing mark.
    asof = np.arange(len(clock)) - 1
    if GAS in prices:
        dates = prices[GAS].dropna().index
        loc = dates.searchsorted(clock) - gas_lag
        if loc.min() < 0:
            raise ValueError("Insufficient gas history")
        asof = clock.searchsorted(dates[loc], side="right") - 1
    accrual = np.zeros(orders.shape)
    for j, name in enumerate(prices):
        native = quotes[name].dropna().index
        orders.at[native[-1], name] = 0.  # known end, sell or cover on an actual mark
        history = prices[name].dropna().shift(gas_lag if name == GAS else 1)
        orders[name] /= history.reindex(clock)
        if not np.isfinite(orders.loc[native, name]).all():
            raise ValueError("Missing reference price")
        elapsed = (native[1:] - native[:-1]).days
        accrual[clock.get_indexer(native[1:]), j] = elapsed * (borrow / 365.)
    marks = prices.reindex(prices.index.union(clock)).ffill().loc[clock].to_numpy()
    if not np.isfinite(marks).all():
        raise ValueError("Missing initial marks")
    rates = np.full(orders.shape, bps / 10000.)
    if gas_spread:
        j = prices.columns.get_loc(GAS)
        rates[:, j] += gas_spread / marks[:, j]
    records = np.zeros((len(clock), 7))
    positions = np.zeros(orders.shape)
    weights = np.zeros(orders.shape)
    units = np.zeros(len(prices.columns))
    nav = cash = 1.
    for i, per_dollar in enumerate(orders.to_numpy()):
        known = records[asof[i], 1] if asof[i] >= 0 else 1.
        target = np.where(np.isnan(per_dollar), units, per_dollar * known)
        interest = -np.minimum(units, 0.) @ (marks[max(i-1, 0)] * accrual[i])
        trades = (target - units) * marks[i]
        cost = np.abs(trades) @ rates[i]
        cash -= trades.sum() + cost + interest
        units = target
        positions[i] = units
        values = units * marks[i]
        after = cash + values.sum()
        if after <= 0 or not np.isfinite(after) or np.abs(values).sum() > after + 1e-12:
            raise ValueError(f"Gross limit or insolvency on {clock[i].date()}")
        weights[i] = values / after
        records[i] = (after/nav - 1., after, np.abs(trades).sum()/nav, cost/nav,
                      interest/nav, cash/after, np.abs(weights[i]).sum())
        nav = after
    result = pd.DataFrame(records, index=clock, columns=[
        "ret", "nav", "turnover", "fee", "borrow", "cash", "gross"])
    result[["weight_" + c for c in prices]] = weights
    if ledger_name:
        rows = blotter(ledger_name, result, prices, positions, rates, borrow)
        if output is not None:
            path = output / f"{ledger_name}_ledger.csv.gz"
            rows.to_csv(path, compression={"method": "gzip", "compresslevel": 3, "mtime": 0})
            rows = pd.read_csv(path, index_col="date", parse_dates=True, float_precision="round_trip")
            result.to_csv(output / f"{ledger_name}_daily.csv", index_label="date")
        result.attrs["max_abs_reconciliation_error"] = reconcile(result, rows)
    return result


def book(clock, funds, spot, *, kind="proxy", scale=1., lag=1, delay=0,
         adjust=True, trend_days=200, dip=.4, short=True, dollar=True,
         skip_thu_fri=False, **costs):
    """ETF-only, mixed proxy, or same calendar hypothesis transferred to UNG."""
    if kind not in {"etf", "proxy", "transfer", "gas_only"} or lag < 1 or scale < 0:
        raise ValueError("Invalid strategy or timing")
    order = etf_signal(funds, trend_days=trend_days, dip=dip,
                       short=short, dollar=dollar).shift(lag)
    prices = funds[order.columns]
    if kind == "etf":
        order *= .95
    else:
        summer = funds.index.month.isin(range(4, 10))
        order = order.mul(np.where(summer, .25, .35), axis=0)
        if kind == "transfer":
            order["UNG"] += calendar_signal(funds.index, funds.UNG, delay=delay, adjust=adjust)
        else:
            if kind == "gas_only":
                order, prices = order.iloc[:, :0], prices.iloc[:, :0]
            prices = prices.join(spot, how="outer")
            order = order.reindex(prices.index)
            order[GAS] = calendar_signal(spot.index, funds.UNG, delay=delay, adjust=adjust)
    if skip_thu_fri:
        mask = order.index.dayofweek.isin([3, 4]) & prices[GAS].notna()
        order.loc[mask, GAS] = 0.
    return replay(prices, order * scale, clock, **costs)


def stats(r):
    nav = (1 + r).cumprod()
    dd = nav / nav.cummax().clip(lower=1) - 1
    return dict(ann_252=float(nav.iloc[-1] ** (252/len(r)) - 1),
                drawdown=float(dd.min()), sharpe=audit.sharpe(r))


def periods(r):
    return {"all": stats(r), "post_2016": stats(r.loc[builder.IS_END:])}


def clears(candidate, reference):
    """Apply all three screens separately on both comparison periods."""
    for key in ("all", "post_2016"):
        a, b = candidate[key], reference[key]
        if not (a["ann_252"] > b["ann_252"] and a["drawdown"] > b["drawdown"]
                and a["sharpe"] >= 2.):
            return False
    return True


def paired(r, ref, block, draws=5000):
    """Circular blocks on the same dates, conditional on the selected signals."""
    if not r.index.equals(ref.index):
        raise ValueError("Paired calendars differ")
    rng = np.random.default_rng(20261225)
    n = len(r)

    def sample(series):
        x = series.to_numpy()[dates]
        log_nav = np.log1p(x).cumsum(axis=1)
        peaks = np.maximum.accumulate(log_nav, axis=1).clip(min=0)
        return (np.expm1(log_nav[:, -1]*252/n), np.expm1((log_nav-peaks).min(axis=1)),
                x.mean(axis=1) / x.std(axis=1, ddof=1) * np.sqrt(252))

    samples = []
    for start in range(0, draws, 50):
        size = min(50, draws-start)
        offsets = rng.integers(n, size=(size, (n+block-1)//block, 1))
        dates = ((offsets + np.arange(block)) % n).reshape(size, -1)[:, :n]
        ann, dd, sr = sample(r)
        ann0, dd0, _ = sample(ref)
        samples.append(np.column_stack([ann-ann0, dd-dd0, sr]))
    x = np.vstack(samples)
    better = (x[:, 0] > 0) & (x[:, 1] > 0)
    return {"draws": draws, "ann_delta_95": np.quantile(x[:, 0], [.025, .975]).tolist(),
            "drawdown_improvement_95": np.quantile(x[:, 1], [.025, .975]).tolist(),
            "sharpe_95": np.quantile(x[:, 2], [.025, .975]).tolist(),
            "fraction_return_and_drawdown": float(better.mean()),
            "fraction_all_three": float((better & (x[:, 2] >= 2)).mean())}


def describe(r, ref):
    result = periods(r)
    nav = (1 + r).cumprod()
    dd = nav/nav.cummax().clip(lower=1) - 1
    trough = dd.idxmin()
    peak = nav.loc[:trough].idxmax()
    result.update({
        "all": audit.metrics(r), "pre_2017": stats(r.loc[:"2016"]),
        "through_2022": stats(r.loc[:"2022"]), "since_2023": stats(r.loc["2023":]),
        "elapsed_year_cagr": float(nav.iloc[-1]**(365.25/(r.index[-1]-r.index[0]).days)-1),
        "worst_day": str(r.idxmin().date()), "worst_return": float(r.min()),
        "peak": str(peak.date()) if nav.at[peak] >= 1 else "initial",
        "trough": str(trough.date()),
        "annual_returns": {str(y): float((1+x).prod()-1) for y, x in r.groupby(r.index.year)},
    })
    if ref is not None:
        result["meets_historical_screens"] = clears(result, periods(ref))
        result["conditional_blocks"] = {str(b): paired(r, ref, b) for b in (63, 252)}
    return result


def study(output=None):
    saved, weights, raw, *_ = builder.verify_frozen()
    clock = saved.index
    panel = audit.corrected_panel(raw.fillna(0.), 1)
    reference, _ = audit.ledger(panel, weights, risky=audit.RECOVERED)
    if not reference.index.equals(clock) or len(clock) != 4806:
        raise ValueError("Unexpected comparison clock")
    funds, spot, pins = inputs(clock)
    report = {
        "status": "exploratory_spot_proxy_only_no_validated_tradable_replacement",
        "first": str(clock[0].date()), "last": str(clock[-1].date()), "rows": len(clock),
        "asset_sha256": pins, "one_way_bps": 7, "borrow_act365": .03,
        "scenarios": {"corrected": describe(reference, None),
                      "withdrawn_frozen": describe(saved, None)},
        "risk_grid": {}, "sensitivity": {},
    }
    daily = {"corrected": reference, "withdrawn_frozen": saved}
    stress = {"bps": 14., "borrow": .10}
    # This is an ex-post frontier. No setting is optimized on a purported holdout.
    for percent in range(60, 126, 5):
        base = periods(book(clock, funds, spot, scale=percent/100).ret)
        costly = periods(book(clock, funds, spot, scale=percent/100, **stress).ret)
        report["risk_grid"][str(percent)] = {
            "base": base, "stress": costly, "clears_both_costs": all(
                clears(case, periods(reference)) for case in (base, costly))}
    for name, config in {
        "proxy": {}, "defensive": {"scale": .75}, "etf": {"kind": "etf"},
        "transfer": {"kind": "transfer"}, "gas_only": {"kind": "gas_only"},
    }.items():
        path = book(clock, funds, spot, ledger_name=name, output=output, **config)
        daily[name] = path.ret
        summary = describe(path.ret, reference if name in ("proxy", "defensive", "etf") else None)
        report["scenarios"][name] = {
            **summary, **path.attrs, "max_gross": float(path.gross.max()),
            "mean_gross": float(path.gross.mean()), "min_cash": float(path.cash.min()),
            "annual_turnover": float(252 * path.turnover.mean()),
            "fresh_2017": stats(book(clock[clock >= builder.IS_END], funds, spot, **config).ret),
            "fresh_2012_10_05": stats(book(clock[clock >= "2012-10-05"], funds, spot, **config).ret),
        }
    tests = {
        "gas_lag_10": {"gas_lag": 10}, "extra_cent": {"gas_spread": .01},
        "extra_half_cent": {"gas_spread": .005}, "delay_gas": {"delay": 1},
        "skip_thu_fri": {"skip_thu_fri": True},
        "fixed_gas_budget": {"adjust": False}, "all_frictions": {
            "gas_lag": 10, "lag": 2, "delay": 1, "gas_spread": .01, **stress},
    }
    for name, kwargs in {
        "14bps_10pct": stress, "21bps_10pct": {"bps": 21., "borrow": .10},
        "lag_2": {"lag": 2}, "lag_3": {"lag": 3}, "no_ung_short": {"short": False},
        "no_dip": {"dip": 0.}, "no_uup": {"dollar": False},
        "sma180": {"trend_days": 180}, "sma220": {"trend_days": 220},
    }.items():
        for kind in ("proxy", "etf"):
            tests[f"{kind}_{name}"] = dict(kind=kind, **kwargs)
    for name, config in tests.items():
        path = book(clock, funds, spot, **config)
        report["sensitivity"][name] = periods(path.ret)
    if output is not None:
        pd.DataFrame(daily).to_csv(output / "daily.csv", index_label="date")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="fresh directory for report, returns and ledgers")
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    text = json.dumps(study(args.output), sort_keys=True, indent=2, allow_nan=False)
    if args.output:
        (args.output / "drawdown.json").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
