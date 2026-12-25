"""New ETF research candidate. The entire history to 2026-12-24 is development."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "scripts"

from . import champion_etf as trial

START = pd.Timestamp("2026-12-28")
N = 252


def targets(p, *, semiconductor=.75, brake=.75):
    """Reduce each long exposure separately when price and trend weaken."""
    vol = p.pct_change(fill_method=None).rolling(21).std() * np.sqrt(252)
    avg = p.rolling(200).mean()
    damaged = (p / p.rolling(42).max() - 1).lt(
        pd.Series({s: -.04 if s == "GLD" else -.12 for s in p}), axis=1)
    weak = (p < p.rolling(50).mean()) & (damaged | (p < avg))
    multiplier = 1 - brake * weak.rolling(3).mean()
    w = pd.DataFrame(0., index=p.index, columns=trial.TRADED)
    for s, fraction in (("SMH", semiconductor), ("QQQ", 1-semiconductor)):
        trend = (p[s] > avg[s]) * (.20 / vol[s]).clip(upper=.80)
        low = (p[s] == p[s].rolling(21).min()).rolling(3).mean()
        dip = .6 * low * (.25 / vol[s]).clip(upper=1.)
        w[s] = fraction * (trend + dip) * multiplier[s]
    room = (1 - w.sum(axis=1)).clip(0., .6)
    w.GLD = room * (.16 / vol.GLD).clip(upper=1.) * multiplier.GLD
    w.UUP = (1 - w.sum(axis=1)).clip(0., .6) * (p.UUP > avg.UUP)
    return .95 * w.div(w.sum(axis=1).clip(lower=1.), axis=0)


def evaluate(p, events, start, stop, output=None, *, rates=None, detailed=False):
    """Independent starting capital in each window. End NAV includes liquidation."""
    result = {}
    paths = {}
    if output:
        output.mkdir(parents=True, exist_ok=False)
    for name, signal, band in (("v2", targets(p), .08),
                               ("reference", trial.signals(p, baseline=True), 0.)):
        d, orders = trial.simulate(p, signal, start, stop, events, band=band)
        paths[name] = d
        result[name] = trial.measures(d, rates)
        if output:
            d.to_csv(output / f"{name}_daily.csv")
            orders.to_csv(output / f"{name}_orders.csv", index=False)
        if detailed:
            result[name]["stress"] = {}
            for tag, kw in (("higher_cost", {"bps": 14}), ("later_signal", {"lag": 2}),
                            ("smaller", {"capital": 10000}), ("price_only", {})):
                q, _ = trial.simulate(p, signal, start, stop, {} if tag == "price_only" else events,
                                      band=band, **kw)
                m = trial.measures(q, rates)
                result[name]["stress"][tag] = {k: m[k] for k in (
                    "total", "cagr", "drawdown", "zero_sharpe", "excess_sharpe")}
    result["screen"] = trial.screen(result["v2"], result["reference"])
    if detailed:
        result["intervals"] = trial.uncertainty(paths["v2"], paths["reference"],
                                                21, supplement=rates)
    return result


def complete(p, events, output=None):
    """Historical comparisons only. Never claim these as holdouts for V2."""
    windows = {
        "archive": ("2017-01-03", trial.CUTOFF), "later": ("2021-01-04", trial.CUTOFF),
        "combined": ("2017-01-03", trial.LAST_TEST), "reused": (trial.FIRST_TEST, trial.LAST_TEST)}
    results = {"status": "development_only"}
    for key, (start, stop) in windows.items():
        results[key] = evaluate(p, events, start, stop, output / key if output else None,
                                detailed=key == "combined")
    return results


def prospective(p, events, rates, calendar, output=None):
    """Evaluate only the registered first 252 market sessions. Never roll the start."""
    if (calendar.empty or not calendar.is_monotonic_increasing or not calendar.is_unique
            or calendar[0] != START or len(calendar) < N or (calendar.dayofweek >= 5).any()
            or (calendar.to_series().diff().dt.days > 5).any()):
        raise ValueError("Expected the official session calendar beginning 2026-12-28")
    live = p.loc[START:calendar[N-1]]
    if len(live) < 2 or not live.index.equals(calendar[:len(live)]):
        raise ValueError("Missing or unexpected forward sessions")
    # The extension must also provide the full, consecutive warmup.
    warm = pd.bdate_range("2026-08-31", trial.LAST_TEST).difference(
        pd.to_datetime(["2026-09-07", "2026-11-26"]))
    if not p.loc["2026-08-31":live.index[-1]].index.equals(warm.append(live.index)):
        raise ValueError("Incomplete warmup")
    end = live.index[-1]
    result = evaluate(p.loc[:end], events, START, end, output, rates=rates, detailed=len(live)==N)
    # An interim liquidation is a diagnostic only. Each replay starts from
    # inception, so interim liquidations never become actual strategy orders.
    finished = len(live) == N
    result["status"] = ("interim" if not finished else
                        "screen_passed" if all(result["screen"].values()) else "screen_failed")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extension", type=Path, required=True)
    parser.add_argument("--distributions", type=Path, required=True)
    parser.add_argument("--rates", type=Path, help="CSV observation_date,DGS3MO (annual percent)")
    parser.add_argument("--calendar", type=Path, help="CSV date with official forward sessions")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if bool(args.calendar) != bool(args.rates):
        parser.error("Forward mode requires both --calendar and --rates")
    p = trial.read_prices(args.extension)
    events = trial.actions(args.distributions)
    if args.output.exists():
        parser.error("Choose a fresh output directory")
    sources = [args.extension, args.distributions]
    if args.calendar:
        calendar = pd.DatetimeIndex(pd.read_csv(args.calendar, parse_dates=["date"]).date)
        rates = pd.read_csv(args.rates, index_col="observation_date", parse_dates=True).DGS3MO.dropna()
        result = prospective(p, events, rates, calendar, args.output)
        sources.extend([args.calendar, args.rates])
    else:
        if p.index[-1] != trial.LAST_TEST:
            parser.error("For new sessions supply a calendar and Treasury rates")
        result = complete(p, events, args.output)
    result["digests"] = [trial.digest(s) for s in sources]
    doc = json.dumps(result, indent=2, allow_nan=False, sort_keys=True)
    (args.output / "report.json").write_text(doc + "\n", encoding="utf-8")
    print(doc)


if __name__ == "__main__":
    main()
