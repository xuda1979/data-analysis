"""Test the two-venue experiment on the same cash ledgers, counting earlier attempts."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay
from ..ridge_transfer import study as transfer
from . import check_spot, digital, panel, spot, study

METAL = "increment_real_trend_126_spare"
CONTROLS = study.BASES + ["metal"]


def history(path, rates):
    for file in ("grid.csv", "daily.csv", "decision.json", "stress.csv"):
        if etf.digest(path / file) != etf.digest(study.RESULTS / ("RESOURCES_primary_" + file)):
            raise ValueError("Changed first experiment " + file)
    table = pd.read_csv(path / "grid.csv", float_precision="round_trip")
    full = pd.read_csv(
        path / "all.csv", float_precision="round_trip", index_col="date", parse_dates=True
    )
    result = study.decision(table, full)
    recorded = json.loads((path / "decision.json").read_text())
    if (
        result["eligible"]
        or result["highest_standard"] != METAL
        or any(result[k] != recorded[k] for k in result)
    ):
        raise ValueError("Earlier decision changed")
    excess = full.sub(etf.cash_rates(full.index, rates), axis=0)
    ordered = table[table.case == "standard"].set_index("name").loc[full.columns]
    np.testing.assert_allclose(ordered.excess_sharpe, excess.apply(etf.sharpe), rtol=0, atol=1e-11)
    return full


def prepare(data, marks):
    first, _ = study.prepare(data)
    controls = {k: first[k] for k in study.BASES} | {"metal": first[METAL]}
    parents = {k: controls[k] for k in spot.PARENTS}
    trials = dict(spot.proposals(marks, parents))
    audit = check_spot.verify(marks, parents, trials)
    for d in pd.to_datetime(["2018-02-13", "2020-03-23", "2022-12-08", "2025-04-30", "2026-06-02"]):
        previous = {k: w.loc[:d] for k, w in parents.items()}
        for k, t in spot.proposals(marks.loc[:d], previous):
            pd.testing.assert_frame_equal(trials[k].loc[:d], t, atol=1e-12, rtol=0)
    return controls | trials, audit


def run(data, quotes, first, out):
    rates = data[-1]
    prior = history(first, rates)
    marks, evidence = quotes
    books, audit = prepare(data, marks)
    measure = study.assessment(data)
    rows = []
    for case, opts in replay.SCENARIOS.items():
        table, net = measure(books, case, **opts)
        if case == "standard":
            standard = net
            pd.testing.assert_frame_equal(
                prior[study.BASES + [METAL]].rename(columns={METAL: "metal"}),
                net[CONTROLS],
                check_freq=False,
                check_exact=True,
            )
        rows.append(table)
        print("Reconciled", case, flush=True)
    grid = pd.concat(rows, ignore_index=True)
    doc = study.decision(grid, standard, events=True)
    out.mkdir(exist_ok=False)
    grid.to_csv(out / "grid.csv", index=False)
    standard.to_csv(out / "all.csv", float_format="%.17g")
    picks = list(
        dict.fromkeys(doc["eligible"][:1] + [doc["highest_minimum"], doc["highest_standard"]])
    )
    print(doc["eligible"], picks, flush=True)
    chosen = {k: books[k] for k in CONTROLS + picks}
    standard[list(chosen)].to_csv(out / "daily.csv", float_format="%.17g")
    pd.concat([measure(chosen, case, **opts)[0] for case, opts in transfer.EXTRA.items()]).to_csv(
        out / "stress.csv", index=False
    )
    doc["audit"] = audit
    doc["observations"] = evidence
    union = pd.concat([prior, standard[spot.NAMES]], axis=1, verify_integrity=True)
    doc["intervals"] = {k: transfer.bands(union, rates, k) for k in picks + [METAL]}
    (out / "decision.json").write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "cash", "digital", "first", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(panel.read(args.core, args.cash), digital.read(args.digital), args.first, args.out)
