"""Verify the first grid, then rerun the predeclared loss contribution study."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from . import check_tail, study, tail


def verify_prior(first, rates):
    for f in ("grid.csv", "daily.csv", "decision.json", "stress.csv"):
        if etf.digest(first / f) != etf.digest(study.RESULTS / ("TRANSFER_full_" + f)):
            raise ValueError("Modified first-stage record " + f)
    prior = pd.read_csv(
        first / "all.csv", index_col="date", parse_dates=True, float_precision="round_trip"
    )
    grid = pd.read_csv(first / "grid.csv", float_precision="round_trip")
    decision = study.select(grid, prior, False)
    record = json.loads((first / "decision.json").read_text())
    if decision["eligible"] or any(v != record[k] for k, v in decision.items()):
        raise ValueError("Prior decision changed")
    excess = prior.sub(etf.cash_rates(prior.index, rates), axis=0)
    standard = grid[grid.case == "standard"].set_index("name").loc[prior.columns]
    np.testing.assert_allclose(excess.apply(etf.sharpe), standard.excess_sharpe, atol=1e-11, rtol=0)
    if (
        standard.cagr.idxmax() != "state_10_liquid"
        or decision["highest_standard"] != "state_42_liquid"
    ):
        raise ValueError("Incorrect prior leaders")
    return prior


def build(data):
    p, e, y, source, _ = data
    parents = tail.sources(source)
    trials = dict(tail.proposals(p, e, parents))
    audit = check_tail.verify(p, e, parents, trials)
    for d in pd.to_datetime(["2020-03-23", "2023-05-05", "2025-06-30"]):
        earlier = {k: v.loc[:d] for k, v in parents.items()}
        events = {s: x for s, x in e.items() if s <= d}
        for name, w in tail.proposals(p.loc[:d], events, earlier):
            pd.testing.assert_frame_equal(w, trials[name].loc[:d], rtol=0, atol=1e-12)
    books = {k: source[k] for k in study.CONTROLS}
    books.update(trials)
    return p, e, y, books, audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "prior", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    data = study.build(args.core)
    before = verify_prior(args.prior, data[2])
    study.run(build(data), args.output, prior=before, additional=tail.NAMES)
