"""Offline chronology, matched controls and third-ledger reconciliation."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..ridge_funding import joint
from ..ridge_resources import book, digital, follow, panel
from . import chronology, exact, hourly, intraday, rule, shocks, study


def invariance(data, bases, x, marks, inputs):
    p, _, _, events, _ = data
    swapped = rule.features(p, events, bases["reference"])
    changes = {}
    for key in rule.CONTROLS:
        left = x[key][126:, :, :7]
        right = swapped[key][126:, :, :7]
        changes[key] = (np.abs(left - right) > 1e-12).sum(axis=(0, 1)).tolist()
        if key != "policy":
            np.testing.assert_array_equal(left, right)
    if any(changes["policy"][:5]) or min(changes["policy"][5:]) <= 0:
        raise AssertionError("Missing policy exposure in original baseline")
    _, parents, scores, _, trials = inputs
    checks = {}
    for day in (
        "2017-08-17",
        "2017-08-18",
        "2018-01-02",
        "2020-03-23",
        "2023-05-05",
        "2024-05-28",
        "2026-06-01",
        "2026-06-02",
    ):
        cutoff = pd.Timestamp(day) + pd.Timedelta(hours=16)
        if cutoff not in marks.index or pd.Timestamp(day) not in panel.CLOCK:
            raise ValueError("Invalid UTC cutoff")
        short, _ = shocks.signals(marks.loc[:cutoff].copy())
        for key in scores:
            np.testing.assert_array_equal(short[key].loc[:day], scores[key].loc[:day])
        prefixes = dict(shocks.proposals(parents, short))
        if set(prefixes) != set(trials):
            raise ValueError("Changed intraday family")
        for key in trials:
            pd.testing.assert_frame_equal(
                prefixes[key].loc[:day], trials[key].loc[:day], check_exact=True
            )
        checks[day] = len(trials)
    return {"changed_baseline_cells": changes, "intraday_targets_checked": checks}


def reconcile(report, core, intraday_grid):
    if report["sessions"] != len(panel.CLOCK):
        raise ValueError("Changed session count")
    grids = []
    for f, names in ((core, rule.NAMES), (intraday_grid, shocks.NAMES)):
        g = pd.read_csv(f, float_precision="round_trip")
        if set(g.name) != set(names) | {"reference", "retest", "event", "increment", "metal"}:
            raise ValueError("Incomplete grid")
        grids.append(g.set_index(["name", "case"]).sort_index())
    common = grids[0].index.intersection(grids[1].index)
    pd.testing.assert_frame_equal(grids[0].loc[common], grids[1].loc[common], check_exact=True)
    tables = intraday.comparators()
    grid = pd.concat(
        [grids[0], grids[1].drop(common)]
        + [v.reset_index().set_index(["name", "case"]) for v in tables.values()],
        verify_integrity=True,
    )
    if (
        len(report["books"]) != 65
        or len(grid) != 260
        or set(grid.index) != {(k, c) for k in report["books"] for c in exact.CASES}
    ):
        raise ValueError("Incomplete account set")
    for name, cases in report["books"].items():
        if set(cases) != set(exact.CASES):
            raise ValueError("Missing execution case")
        for case, record in cases.items():
            actual = record["exact"]
            row = grid.loc[(name, case)]
            for k in (
                "orders",
                "fills",
                "costs",
                "cagr",
                "drawdown",
                "turnover_252",
                "zero_sharpe",
                "excess_sharpe",
            ):
                tol = 0 if k in ("orders", "fills") else 1e-6 if k == "costs" else 1e-10
                np.testing.assert_allclose(
                    actual[k],
                    row[k],
                    atol=tol,
                    rtol=0,
                    equal_nan=False,
                    err_msg=f"{name} {case} {k}",
                )
            if not (
                0 <= record["max_abs_daily_error"] <= 1e-12
                and 0 <= record["max_abs_cash_error"] <= 1e-6
            ):
                raise ValueError("Unreconciled cash or daily return")


def replicas(data, trials, previous):
    books = {k: trials[name] for name, k in rule.REPEAT.items()}
    path = book.run(book.prepare(data[0], data[3]), books)[0]
    if not previous.index.equals(panel.CLOCK):
        raise ValueError("Unmatched replication dates")
    np.testing.assert_array_equal(path[:, :, 0], previous[list(books)].to_numpy())
    return list(books)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("core", "cash", "digital", "first", "second", "third", "fourth", "fifth", "out"):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    prior, prev = study.history(a.first, a.second, a.third)
    intraday.history(prior, prev, a.fourth)
    data = panel.read(a.core, a.cash)
    prints = digital.read(a.digital)[0]
    prepared = study.prepare(data, follow.prepare(data, prints)[0])
    bases, x, _, _, trials = prepared
    expected = bases | trials | {joint.PREVIOUS: trials["event_policy_spread_surrender_raw"]}
    proof = chronology.audit(a.core, data, prints, expected)
    proof["replicated_standard_paths"] = replicas(data, trials, prior)
    marks = hourly.read(a.digital)[0]
    inputs = intraday.prepare(prepared, marks)
    proof.update(invariance(data, bases, x, marks, inputs))
    accounts = bases | {rule.REPEAT.get(k, k): v for k, v in trials.items()} | inputs[-1]
    report = exact.audit(data, accounts)
    reconcile(report, a.fourth / "grid.csv", a.fifth / "grid.csv")
    a.out.mkdir(exist_ok=False)
    for name, obj in (("chronology", proof), ("exact", report)):
        (a.out / (name + ".json")).write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
