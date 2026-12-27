"""Run Rotation alongside the unchanged Ridge, Guard and PR #5 evaluations."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as trial
from .. import champion_forward, etf_dollar, etf_inputs
from ..champion_reconcile import reconcile
from ..ridge import independent, model
from ..ridge import replay as original
from . import cents, intervals, rule, verify

HERE = Path(__file__).resolve().parent
LOCK = HERE / "LOCK.sha256"
START = original.RESULTS / "ROTATION_start.json"
BOOKS = ["reference", "v2", "dollar", "ridge", "guard", "rotation"]


def check_code():
    original.verify_code()
    for line in LOCK.read_text().splitlines():
        expected, name = line.split("  ")
        if trial.digest(HERE / name) != expected:
            raise ValueError(f"Registration changed in {name}")


def prior_net(previous, clock, as_of):
    if previous is None:
        raise ValueError("Supply the preceding Rotation checkpoint")
    last = json.loads(previous.read_text())
    count = last["sessions"]
    if (
        last["rules"] != BOOKS
        or last["registration"] != trial.digest(LOCK)
        or not 0 <= count < len(clock)
        or pd.Timestamp(last["as_of"]) >= pd.Timestamp(as_of)
        or not etf_inputs.completed(last["as_of"]).equals(clock[:count])
    ):
        raise ValueError("Prior registration, clock or session count mismatch")
    if not count:
        if trial.digest(previous) != trial.digest(START):
            raise ValueError("Expected the original pending checkpoint")
        return None
    path = previous.with_name("net.csv")
    if trial.digest(path) != last["net_sha256"]:
        raise ValueError("Prior daily returns changed")
    data = pd.read_csv(path, index_col="date", parse_dates=True, float_precision="round_trip")
    if not data.index.equals(clock[:count]) or list(data) != BOOKS:
        raise ValueError("Incomplete history")
    return data


def evaluate(p, events, rates, clock, development):
    expected = (
        etf_inputs.sessions("2017-01-03", trial.LAST_TEST)
        if development
        else etf_inputs.CALENDAR[: len(clock)]
    )
    if clock.empty or not clock.equals(expected) or not p.loc[clock[0] :].index.equals(clock):
        raise ValueError("Wrong session window")
    final = not development and len(clock) == champion_forward.N
    liquidate = development or final
    ridge = model.ridge(p)
    guard = model.guard(p, events, ridge)
    rotation = rule.targets(p, guard)
    if development:
        base = independent.verify(p, ridge, {h: model.forecasts(p, h) for h in (5, 21)})
        base["max_abs_guard_error"] = independent.verify_overlay(p, events, ridge, guard)
        report, net = {"independent": base, "books": {}}, pd.DataFrame(index=clock)
    else:
        # Includes the registered V2 prospective evaluation from session two.
        report, net = original.evaluate(p, events, rates, clock, development=False)
    report["rotation_verification"] = verify.verify(p, guard, rotation)
    weights = [
        trial.signals(p, baseline=True),
        champion_forward.targets(p),
        etf_dollar.targets(p),
        ridge,
        guard,
        rotation,
    ]
    report["decimal_limits"] = {}
    for name, w in zip(BOOKS, weights):
        limits = report["decimal_limits"][name] = {}
        book = report["books"].setdefault(name, {})
        for case, options in original.SCENARIOS.items():
            params = dict(band=0.0 if name == "reference" else 0.08, liquidate=liquidate, **options)
            args = p, w, clock[0], clock[-1], events
            d, orders = trial.simulate(*args, **params)
            who = name if name in ("reference", "v2", "dollar") else None
            audit = reconcile(*args, d, orders, book=who, **params)
            limits[case] = cents.verify_limits(p, w, d, orders, **params)["changed_buy_limits"]
            row = {"audit": audit, "costs": float(d.cost.sum())}
            if liquidate:
                row.update(trial.measures(d, rates))
            if case in book and row != book[case]:
                raise ValueError(f"Original replay mismatch for {name} {case}")
            book[case] = row
            if case == "standard":
                if name in net:
                    np.testing.assert_array_equal(net[name], d.ret)
                net[name] = d.ret
    if development:
        archived = pd.read_csv(
            original.RESULTS / "RIDGE_development.csv",
            index_col="date",
            parse_dates=True,
            float_precision="round_trip",
        )
        pd.testing.assert_frame_equal(
            archived, net[["ridge", "guard"]], check_exact=True, check_freq=False
        )
        # Daily Guard and reference series already exist in the repository.
        net = net[["rotation"]]
    elif final:
        report["screen"]["rotation"] = trial.screen(
            report["books"]["rotation"]["standard"], report["books"]["reference"]["standard"]
        )
        report["intervals"]["rotation"] = intervals.estimates(
            net[["reference", "guard", "rotation"]], rates, "rotation"
        )
    return report, net


def run(paths, output, *, as_of=None, previous=None, checks=None):
    check_code()
    if output.exists():
        raise ValueError("Choose a fresh output path")
    dev = as_of is None
    live = etf_inputs.CALENDAR[:0] if dev else etf_inputs.completed(as_of)
    if not dev and pd.Timestamp(as_of) > pd.Timestamp.now(tz="UTC"):
        raise ValueError("Future observation timestamp")
    if not len(live) and (previous is not None or checks is not None):
        raise ValueError("Unexpected forward evidence")
    prior = prior_net(previous, live, as_of) if len(live) else None
    p, events, rates, record = etf_inputs.load(*paths, live, checks, previous)
    clock = p.loc["2017-01-03":].index if dev else live
    record.update(rules=BOOKS, registration=trial.digest(LOCK), sessions=len(clock))
    if dev:
        record["status"] = "development_only"
    else:
        record.update(
            as_of=as_of,
            status="pending"
            if live.empty
            else "complete"
            if len(live) == champion_forward.N
            else "provisional",
        )
    if len(clock):
        summary, net = evaluate(p, events, rates, clock, dev)
        if prior is not None:
            pd.testing.assert_frame_equal(
                prior, net.iloc[: len(prior)], check_exact=True, check_freq=False
            )
        record.update(summary)
        csv = net.to_csv(float_format="%.17g", lineterminator="\n").encode()
        record["net_sha256"] = etf_inputs.sha(csv)
    doc = json.dumps(record, sort_keys=True, indent=2, allow_nan=False)
    output.mkdir(parents=True)
    if len(clock):
        (output / "net.csv").write_bytes(csv)
    (output / "checkpoint.json").write_text(doc + "\n", encoding="utf-8")
    print(record["status"], len(clock), "sessions")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("extension", "distributions", "rates", "output", "previous", "checks"):
        cli.add_argument("--" + arg, type=Path, required=arg not in ("previous", "checks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--development", action="store_true")
    mode.add_argument("--as-of", help="Actual observation time including offset")
    a = cli.parse_args()
    run(
        (a.extension, a.distributions, a.rates),
        a.output,
        as_of=a.as_of,
        previous=a.previous,
        checks=a.checks,
    )
