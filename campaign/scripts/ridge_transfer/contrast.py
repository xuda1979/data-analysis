"""Evaluate whether the allocation forecast adds information beyond prices."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from . import check_increment, follow, increment, study, tail


def history(first, second, rates):
    prior = follow.verify_prior(first, rates)
    for f in ("grid.csv", "daily.csv", "decision.json", "stress.csv"):
        if etf.digest(second / f) != etf.digest(study.RESULTS / ("TRANSFER_tail_" + f)):
            raise ValueError("Changed loss experiment " + f)
    next_grid = pd.read_csv(second / "grid.csv", float_precision="round_trip")
    other = pd.read_csv(
        second / "all.csv", index_col="date", parse_dates=True, float_precision="round_trip"
    )
    review = study.select(next_grid, other, False, tail.NAMES)
    doc = json.loads((second / "decision.json").read_text())
    if review["eligible"] or any(review[k] != doc[k] for k in review):
        raise ValueError("Changed prior decision")
    pd.testing.assert_frame_equal(other[study.CONTROLS], prior[study.CONTROLS], check_exact=True)
    excess = other.sub(etf.cash_rates(other.index, rates), axis=0)
    sr = next_grid[next_grid.case == "standard"].set_index("name").loc[other.columns].excess_sharpe
    np.testing.assert_allclose(excess.apply(etf.sharpe), sr, atol=1e-11, rtol=0)
    return pd.concat([prior, other.drop(columns=study.CONTROLS)], axis=1, verify_integrity=True)


def build(data):
    p, e, y, books, _ = data
    w = books["retest"]
    trials = dict(increment.proposals(p, e, w))
    audit = check_increment.verify(p, e, w, trials)
    for d in pd.to_datetime(["2019-01-04", "2020-03-23", "2023-05-05", "2025-04-30"]):
        events = {s: a for s, a in e.items() if s <= d}
        for name, t in increment.proposals(p.loc[:d], events, w.loc[:d]):
            pd.testing.assert_frame_equal(trials[name].loc[:d], t, rtol=0, atol=1e-12)
    return p, e, y, {k: books[k] for k in study.CONTROLS} | trials, audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "first", "second", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    data = study.build(args.core)
    prior = history(args.first, args.second, data[2])
    study.run(build(data), args.out, prior=prior, additional=increment.NAMES)
