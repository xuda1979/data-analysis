"""Rebuild development evidence or advance only the registered 252-session window."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as trial, champion_forward, etf_checkpoint, etf_inputs
from ..champion_reconcile import reconcile
from . import independent, model

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "results"
BOOKS = ("ridge", "guard")
SCENARIOS = {**etf_checkpoint.SCENARIOS, "combined": {"lag": 2, "bps": 14}}


def verify_code():
    """Pin the original runner and the supplemental rules in addition to the input locks."""
    for line in (HERE / "LOCK.sha256").read_text().splitlines():
        expected, name = line.split("  ")
        if trial.digest(HERE / name) != expected:
            raise ValueError(f"Registration changed: {name}")


def check_previous(previous, clock):
    last = json.loads(previous.read_text())
    if (last.get("rules") != list(BOOKS) or last.get("registration") != trial.digest(HERE / "LOCK.sha256")
            or last["sessions"] >= len(clock)):
        raise ValueError("Wrong registration or no new sessions")
    if not last["sessions"]:
        if trial.digest(previous) != trial.digest(RESULTS / "RIDGE_start.json"):
            raise ValueError("Use the original pending checkpoint")
        return None
    file = previous.parent / "net.csv"
    if trial.digest(file) != last["net_sha256"]:
        raise ValueError("Previous daily returns changed")
    frame = pd.read_csv(file, index_col="date", parse_dates=True, float_precision="round_trip")
    if not frame.index.equals(clock[:last["sessions"]]):
        raise ValueError("Truncated previous evidence")
    return frame


def evaluate(prices, events, rates, clock, development):
    """Open holdings until day 252. Prior interim results never enter a new decision."""
    expected = (etf_inputs.sessions("2017-01-03", trial.LAST_TEST) if development
                else etf_inputs.CALENDAR[:len(clock)])
    if clock.empty or not clock.equals(expected) or not prices.loc[clock[0]:].index.equals(clock):
        raise ValueError("Incorrect dates for evaluation")
    final = not development and len(clock) == champion_forward.N
    liquidate = development or final
    if development:
        # The original two books already have their own development evidence.
        ref = trial.signals(prices, baseline=True)
        d, orders = trial.simulate(prices, ref, clock[0], clock[-1], events, band=0.)
        reconcile(prices, ref, clock[0], clock[-1], events, d, orders, band=0., book="reference")
        net = d[["ret"]].rename(columns={"ret": "reference"})
        report = {"books": {"reference": {"standard": trial.measures(d, rates)}}}
    else:
        # Preserve PR #5 exactly, including the registered V2 call and its audits.
        report, net = etf_checkpoint.compare(prices, events, rates, clock, development=False)

    ridge = model.ridge(prices)
    guard = model.guard(prices, events, ridge)
    checks = independent.verify(prices, ridge, {h: model.forecasts(prices, h) for h in (5, 21)})
    checks["max_abs_guard_error"] = independent.verify_overlay(prices, events, ridge, guard)
    report["independent"] = checks
    for label, w in zip(BOOKS, (ridge, guard)):
        if w.shift(1).loc[clock].sum(axis=1).max() > .95 + 1e-12:
            raise ValueError("Risk allocation exceeds 95%")
        book = report["books"][label] = {}
        scenarios = SCENARIOS if development else etf_checkpoint.SCENARIOS
        for scenario, options in scenarios.items():
            args = dict(band=.08, liquidate=liquidate, **options)
            d, orders = trial.simulate(prices, w, clock[0], clock[-1], events, **args)
            audit = reconcile(prices, w, clock[0], clock[-1], events, d, orders, **args)
            row = {"audit": audit, "costs": float(d.cost.sum())}
            if liquidate:
                row.update(trial.measures(d, rates))
            if scenario == "standard":
                net[label] = d.ret
                if development:
                    for tag, part in [("early", d.loc[:"2020"]), ("late", d.loc["2021":])]:
                        summary = trial.measures(part, rates)
                        row[tag] = {k: summary[k] for k in ("cagr", "drawdown", "excess_sharpe")}
            book[scenario] = row
        if liquidate:
            report.setdefault("intervals", {})[label] = trial.uncertainty(
                net[[label]].rename(columns={label: "ret"}),
                net[["reference"]].rename(columns={"reference": "ret"}), 21, supplement=rates)
        if final:
            report["screen"][label] = trial.screen(
                book["standard"], report["books"]["reference"]["standard"])
    if development:
        archived = pd.read_csv(RESULTS / "ETF_development.csv", index_col="date", parse_dates=True)
        pd.testing.assert_index_equal(archived.index, net.index)
        np.testing.assert_allclose(net.reference, archived.reference, atol=1e-14, rtol=0)
        net = net[list(BOOKS)]
    return report, net


def replay(paths, output, *, as_of=None, previous=None, checks=None):
    verify_code()
    if output.exists():
        raise ValueError("Use a fresh output directory")
    development = as_of is None
    live = etf_inputs.CALENDAR[:0] if development else etf_inputs.completed(as_of)
    if not development and pd.Timestamp(as_of) > pd.Timestamp.now(tz="UTC"):
        raise ValueError("Future observation cutoff")
    if not live.empty and not previous:
        raise ValueError("Previous checkpoint required")
    prior = check_previous(previous, live) if len(live) else None
    p, events, rates, meta = etf_inputs.load(*paths, live, checks, previous)
    dates = p.loc["2017-01-03":].index if development else live
    meta.update(rules=list(BOOKS), registration=trial.digest(HERE / "LOCK.sha256"),
                sessions=len(dates))
    if development:
        meta["status"] = "development_only"
    else:
        meta.update(as_of=as_of, status="pending" if live.empty else
                    "complete" if len(live) == champion_forward.N else "provisional")
    if len(dates):
        summary, net = evaluate(p, events, rates, dates, development)
        if prior is not None:
            pd.testing.assert_frame_equal(net.iloc[:len(prior)], prior, check_exact=True,
                                          check_freq=False)
        meta.update(summary)
    output.mkdir(parents=True)
    if len(dates):
        net.to_csv(output / "net.csv", float_format="%.17g", lineterminator="\n")
        meta["net_sha256"] = trial.digest(output / "net.csv")
    doc = json.dumps(meta, allow_nan=False, indent=2, sort_keys=True)
    (output / "checkpoint.json").write_text(doc + "\n", encoding="utf-8")
    print(meta["status"], len(dates), "sessions")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "distributions", "rates", "output", "previous", "checks"):
        cli.add_argument("--" + flag, type=Path, required=flag not in ("checks", "previous"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--as-of", help="Actual timestamp with UTC offset")
    mode.add_argument("--development", action="store_true")
    a = cli.parse_args()
    replay((a.extension, a.distributions, a.rates), a.output, as_of=a.as_of,
           previous=a.previous, checks=a.checks)
