"""Independent target, execution, cent rounding and endpoint checks."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..champion_reconcile import reconcile
from ..ridge_rotation import cents
from . import followup, independent, screen, support

FOCUS = ("area+range+retain", "joint_21_broad_cash", "joint_63_split_cash")


def verify_signals(p, w, bars, leaders):
    # Check base rules, every composition and both follow-up parents.
    errors = {}
    cache = {(): w}
    targets = {}
    for group in screen.GROUPS:
        for name, t in screen.proposals(group, p, w, bars):
            other = independent.apply(p, w, bars, name)
            errors[name] = independent.check(t, other)
            if leaders[group] == name:
                cache[(group,)] = other
    for size in range(2, 6):
        for groups in itertools.combinations(screen.GROUPS, size):
            name = "+".join(groups)
            actual = screen.combine(groups, p, w, bars, leaders)
            other = independent.apply(p, cache[groups[:-1]], bars, leaders[groups[-1]])
            errors[name] = independent.check(actual, other)
            cache[groups] = other
            if name in FOCUS:
                targets[name] = actual
    for name, t in support.proposals(p, w, bars, leaders):
        parent = ("range",) if name.startswith("single_") else ("area", "range", "retain", "wait")
        errors[name] = independent.check(t, independent.support(bars, cache[parent], name))
        if name in FOCUS:
            targets[name] = t
    if len(errors) != 90 or tuple(targets) != FOCUS:
        raise ValueError("Missing signal checks")
    for stamp in ("2019-09-30", "2023-05-05", "2025-12-31"):
        q = p.loc[:stamp]
        v = w.loc[:stamp]
        ohlc = [x.loc[:stamp] for x in bars]
        subset = dict(support.proposals(q, v, ohlc, leaders))
        subset[FOCUS[0]] = screen.combine(FOCUS[0].split("+"), q, v, ohlc, leaders)
        for name, t in targets.items():
            pd.testing.assert_frame_equal(t.loc[:stamp], subset[name], check_exact=True)
    return targets, errors


def audit_book(p, events, rates, t, options):
    args = p, t, screen.CLOCK[0], screen.CLOCK[-1], events
    d, o = etf.simulate(*args, band=0.08, **options)
    result = reconcile(*args, d, o, band=0.08, **options)
    if options.get("lag", 1) <= 2:
        lim = cents.verify_limits(p, t, d, o, **options)
        result["changed_buy_limits"] = lim["changed_buy_limits"]
    m = etf.measures(d, rates)
    for k in (
        "cagr",
        "drawdown",
        "excess_sharpe",
        "zero_sharpe",
        "turnover_252",
        "costs",
        "min_cash",
        "max_gross",
    ):
        result[k] = m[k]
    return result, d.ret


def validate_output(data, table, net, decision, report):
    _, _, rates, _, _ = data
    rank = screen.rank(table, net, count=90)
    if rank["eligible"] or decision["eligible"] or rank["checks"] != decision["checks"]:
        raise ValueError("Unexpected research decision")
    expected = table.set_index(["name", "case"])
    for key in FOCUS:
        for case, stats in report["books"][key].items():
            if case not in screen.replay.SCENARIOS:
                continue
            for field in (
                "cagr",
                "drawdown",
                "excess_sharpe",
                "zero_sharpe",
                "turnover_252",
                "costs",
            ):
                np.testing.assert_allclose(
                    stats[field],
                    expected.at[(key, case), field],
                    atol=1e-10,
                    rtol=1e-12,
                    equal_nan=False,
                )
    # Descriptive maximum of standard excess Sharpe, never a new selection.
    standard = table[table.case == "standard"].set_index("name")
    if standard.excess_sharpe.idxmax() != FOCUS[-1]:
        raise ValueError("Unexpected maximum")
    report["peak_intervals"] = screen.intervals(net, rates, FOCUS[-1])


def run(root, study, out):
    data = screen.inputs(root)
    p, e, y, w, bars = data
    table, net, decision = followup.load(study)
    if decision["diagnostic"] != FOCUS[1]:
        raise ValueError("Unexpected diagnostic")
    targets, errors = verify_signals(p, w, bars, decision["leaders"])
    print("Verified", len(errors), "signal paths", max(errors.values()), flush=True)
    out.mkdir(exist_ok=False)
    saved = pd.read_csv(
        etf.ROOT / "campaign/results/RESPONSE_development.csv",
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    )
    for key in screen.CONTROLS:
        pd.testing.assert_series_equal(net[key], saved[key], rtol=0, atol=1e-12)
    report = {
        "decision_rows": len(w.loc[independent.FIRST :]),
        "signal_errors": errors,
        "books": {},
    }
    daily = saved[list(screen.CONTROLS)].copy()
    for key, t in targets.items():
        book = report["books"][key] = {}
        for label, opts in screen.replay.SCENARIOS.items():
            book[label], r = audit_book(p, e, y, t, opts)
            if label == "standard":
                pd.testing.assert_series_equal(r, net[key], rtol=0, atol=1e-12, check_names=False)
                daily[key] = r
            print(key, label, flush=True)
    for key, t in (("response", w), (FOCUS[-1], targets[FOCUS[-1]])):
        book = report["books"].setdefault(key, {})
        for label, opts in [
            ("small", {"capital": 10000}),
            ("large", {"capital": 1000000}),
            ("triple_fee", {"bps": 21}),
            ("lag3", {"lag": 3}),
        ]:
            book[label], _ = audit_book(p, e, y, t, opts)
            print(key, label, flush=True)
    validate_output(data, table, net, decision, report)
    (out / "audit.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    daily.to_csv(out / "daily.csv", float_format="%.17g")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("inputs", "study", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    run(args.inputs, args.study, args.output)
