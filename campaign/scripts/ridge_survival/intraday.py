"""Test intraday common events under exactly the prior execution and decision rules."""

import argparse
import json
from pathlib import Path

import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay
from ..ridge_funding import study as funding
from ..ridge_resources import digital, energy, follow, panel
from ..ridge_resources import study as resources
from ..ridge_transfer import study as transfer
from . import hourly, rule, shocks, study

PARENTS = {key.rsplit("_", 1)[1]: alias for key, alias in rule.REPEAT.items()}
HISTORY_DIGEST = "92286e65a4d49069a473b0ea25aec67ab90b36f1672ca2933fdbd59f16f3af22"


def history(prior, previous, fourth):
    if etf.digest(fourth / "all.csv") != HISTORY_DIGEST:
        raise ValueError("Different prior daily paths")
    for k in (
        "grid.csv",
        "decision.json",
        "daily.csv",
        "attribution.csv",
        "stress.csv",
        "versus.json",
        "predictive.csv",
    ):
        if etf.digest(fourth / k) != etf.digest(resources.RESULTS / ("SURVIVAL_core_" + k)):
            raise ValueError("Reproduce prior experiment first")
    frame = pd.read_csv(
        fourth / "all.csv", parse_dates=True, index_col="date", float_precision="round_trip"
    )
    grid = pd.read_csv(fourth / "grid.csv", float_precision="round_trip")
    funding.validate(frame, grid)
    doc = funding.screen(grid, frame, rule.NAMES, previous)
    saved = json.loads((fourth / "decision.json").read_text())
    if doc["eligible"] or any(saved[k] != v for k, v in doc.items()):
        raise ValueError("Prior decision changed")
    return pd.concat([prior, frame[rule.NAMES]], axis=1, verify_integrity=True)


def comparators():
    tables = {}
    for key, stage in (("raw", "paths"), ("half", "joint")):
        frame = pd.read_csv(
            resources.RESULTS / f"FUNDING_{stage}_grid.csv", float_precision="round_trip"
        )
        tables[key] = frame[frame.name == PARENTS[key]].set_index("case")
    return tables


def screen(grid, net):
    parents = comparators()
    doc = funding.screen(grid, net, shocks.NAMES, parents["raw"].loc["standard"])
    for k in shocks.NAMES:
        t = grid[grid.name == k].set_index("case")
        match = parents[k.split("_")[1]].loc[t.index]
        checks = {
            "parent_growth": (t.cagr > match.cagr).all(),
            "parent_sharpe": (t.excess_sharpe > match.excess_sharpe).all(),
            "parent_drawdown": t.at["standard", "drawdown"] < match.at["standard", "drawdown"],
        }
        doc["checks"][k]["failed"].extend(name for name, v in checks.items() if not v)
    doc["eligible"] = [k for k in doc["eligible"] if not doc["checks"][k]["failed"]]
    return doc


def timing(key, parents, scores, measure, bases):
    parent, kind, n, use = shocks.DESIGN[shocks.NAMES.index(key)]
    w = parents[parent]
    signal = scores[kind, n]
    books = {"event": bases["event"], "event_parent": w}
    for lag in (0, *shocks.LAGS):
        books[f"event_lag{lag}"] = shocks.apply(w, signal.shift(lag, fill_value=0.0), use)
    return pd.concat(
        [measure(books, c, **o)[0] for c, o in replay.SCENARIOS.items()], ignore_index=True
    )


def prepare(prepared, marks):
    bases, _, _, _, trials = prepared
    parents = {k.rsplit("_", 1)[1]: trials[k] for k in rule.REPEAT}
    scores, meta = shocks.signals(marks)
    return bases, parents, scores, meta, dict(shocks.proposals(parents, scores))


def run(data, inputs, prior, audit, out):
    bases, parents, scores, meta, trials = inputs
    if list(trials) != shocks.NAMES:
        raise ValueError("Missing proposal")
    measure = resources.assessment(data)
    books = bases | trials
    results = []
    for case, opts in replay.SCENARIOS.items():
        table, net = measure(books, case, **opts)
        if case == "standard":
            standard = net
        results.append(table)
        print("Reconciled", case, flush=True)
    grid = pd.concat(results, ignore_index=True)
    funding.validate(standard, grid)
    doc = screen(grid, standard)
    leader = doc["highest_standard"]
    picks = list(dict.fromkeys(doc["eligible"][:1] + [doc["highest_minimum"], leader]))
    print("Eligible", doc["eligible"], "diagnostics", picks, flush=True)
    timing_grid = timing(leader, parents, scores, measure, bases)
    before = grid[grid.name == leader].drop(columns="name").reset_index(drop=True)
    now = timing_grid[timing_grid.name == "event_lag0"].drop(columns="name").reset_index(drop=True)
    pd.testing.assert_frame_equal(before, now, rtol=0, atol=1e-10)
    out.mkdir(exist_ok=False)
    timing_grid.to_csv(out / "timing.csv", index=False)
    chosen = bases | {k: books[k] for k in picks}
    grid.to_csv(out / "grid.csv", index=False)
    standard.to_csv(out / "all.csv", float_format="%.17g")
    standard[list(chosen)].to_csv(out / "daily.csv", float_format="%.17g")
    funding.attribute(data, chosen).to_csv(out / "attribution.csv", index=False)
    pd.concat([measure(chosen, k, **o)[0] for k, o in transfer.EXTRA.items()]).to_csv(
        out / "stress.csv", index=False
    )
    union = pd.concat([prior, standard[shocks.NAMES]], axis=1, verify_integrity=True)
    doc["audit"] = audit
    doc["coverage"] = meta
    doc["intervals"] = {k: transfer.bands(union, data[-1], k) for k in picks}
    doc["paired"] = {k: energy.paired(union, data[-1], k, PARENTS[k.split("_")[1]]) for k in picks}
    (out / "decision.json").write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")


def main():
    from . import check, check_shocks

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "cash", "digital", "first", "second", "third", "fourth", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    prior, previous = study.history(args.first, args.second, args.third)
    all_prev = history(prior, previous, args.fourth)
    data = panel.read(args.core, args.cash)
    books, _ = follow.prepare(data, digital.read(args.digital)[0])
    prepared = study.prepare(data, books)
    check.verify(data[0], data[3], *prepared)
    marks, audit = hourly.read(args.digital)
    inputs = prepare(prepared, marks)
    audit["signal"] = check_shocks.verify(marks, inputs[1], inputs[2], inputs[-1])
    run(data, inputs, all_prev, audit, args.out)


if __name__ == "__main__":
    main()
