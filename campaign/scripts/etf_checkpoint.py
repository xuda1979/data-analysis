"""Audit frozen ETF experiments. Output contains no provider quote tables."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "scripts"

from . import champion_etf as trial, champion_forward as forward, etf_dollar, etf_inputs
from .champion_reconcile import reconcile

SCENARIOS = {"standard": {}, "double_fee": {"bps": 14}, "extra_delay": {"lag": 2}}
BOOKS = ("reference", "v2", "dollar")


def compare(prices, events, rates, dates, *, development):
    """Audit actual positions separately from any provisional closing liquidation."""
    if development:
        expected = etf_inputs.sessions("2017-01-03", trial.LAST_TEST)
    else:
        expected = etf_inputs.CALENDAR[:len(dates)]
    if (not dates.equals(expected) or dates.empty or prices.index[-1] != dates[-1]
            or not prices.loc[dates[0]:].index.equals(dates)):
        raise ValueError("Incorrect window or cutoff")
    final = not development and len(dates) == forward.N
    settled = development or final
    start, stop = dates[0], dates[-1]
    signals = {"reference": trial.signals(prices, baseline=True), "v2": forward.targets(prices),
               "dollar": etf_dollar.targets(prices)}
    results, returns, primary = {}, {}, {}
    for name, signal in signals.items():
        band = 0. if name == "reference" else .08
        results[name] = {}
        for tag, options in SCENARIOS.items():
            kwargs = dict(band=band, liquidate=settled, **options)
            daily, orders = trial.simulate(prices, signal, start, stop, events, **kwargs)
            audit = reconcile(prices, signal, start, stop, events, daily, orders,
                              book=name, **kwargs)
            stats = {"audit": audit, "costs": float(daily.cost.sum())}
            if settled:
                stats.update(trial.measures(daily, rates))
            if tag == "standard":
                primary[name] = daily
                returns[name] = daily.ret
            results[name][tag] = stats

    if not development and len(dates) >= 2:
        # The registered program includes a diagnostic sale on the current
        # endpoint. Audit those results too, but never carry this sale forward.
        frozen = forward.prospective(prices, events, rates, etf_inputs.CALENDAR)
        for name in ("v2", "reference"):
            if not final:
                band = 0. if name == "reference" else .08
                daily, orders = trial.simulate(prices, signals[name], start, stop, events, band=band)
                reconcile(prices, signals[name], start, stop, events, daily, orders,
                          band=band, book=name)
                pd.testing.assert_frame_equal(daily.iloc[:-1], primary[name].iloc[:-1],
                                              check_exact=True)
            else:
                daily = primary[name]
            for key, value in trial.measures(daily, rates).items():
                if key in ("zero_sharpe", "excess_sharpe") and not np.isfinite(value):
                    if final:
                        raise ValueError("Undefined final Sharpe")
                    continue
                if value != frozen[name][key]:
                    raise ValueError(f"Registered result mismatch: {name} {key}")
        if final and frozen["screen"] != trial.screen(
                results["v2"]["standard"], results["reference"]["standard"]):
            raise ValueError("Registered screen mismatch")

    report = {"books": results}
    if settled:
        report["intervals"] = {name: trial.uncertainty(primary[name], primary["reference"],
                                                       21, supplement=rates)
                               for name in ("v2", "dollar")}
    if final:
        report["screen"] = {name: trial.screen(results[name]["standard"],
                                               results["reference"]["standard"])
                            for name in ("v2", "dollar")}
    return report, pd.DataFrame(returns)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "distributions", "rates", "output"):
        p.add_argument("--" + flag, required=True, type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--development", action="store_true")
    mode.add_argument("--as-of", help="Timestamp including UTC offset, e.g. 2026-12-25T00:00-05:00")
    p.add_argument("--previous", type=Path, help="Last forward checkpoint JSON")
    p.add_argument("--checks", type=Path, help="Independent closing marks and action checks")
    args = p.parse_args()
    if args.output.exists():
        p.error("Choose a fresh output directory")
    if args.development:
        live = etf_inputs.CALENDAR[:0]
    else:
        live = etf_inputs.completed(args.as_of)
        if pd.Timestamp(args.as_of) > pd.Timestamp.now(tz="UTC"):
            p.error("Future observation cutoff")
    prices, events, rates, report = etf_inputs.load(
        args.extension, args.distributions, args.rates, live, args.checks, args.previous)
    dates = live
    if args.development:
        dates = prices.loc["2017-01-03":].index
        report.update(sessions=len(dates), status="development_only")
    else:
        report.update(as_of=args.as_of, status="pending" if live.empty else
                      "provisional" if len(live) < forward.N else "complete")
    if len(dates):
        summary, returns = compare(prices, events, rates, dates, development=args.development)
        report.update(summary)
    doc = json.dumps(report, allow_nan=False, sort_keys=True, indent=2) + "\n"
    args.output.mkdir(parents=True)
    (args.output / "checkpoint.json").write_text(doc, encoding="utf-8")
    if len(dates):
        if args.development:
            returns = returns[["dollar"]]  # Other paths already in ETF_development.csv.
        returns.to_csv(args.output / "net.csv", float_format="%.15g")
    print(doc, end="")


if __name__ == "__main__":
    main()
