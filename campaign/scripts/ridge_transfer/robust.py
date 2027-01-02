"""Run the fixed block-deletion study, retaining the entire prior comparison family."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from . import check_stability, contrast, diagnostics, increment, stability, study


def prior(data, first, second, third):
    p, e, y, books, _ = data
    original = contrast.history(first, second, y)
    for f in ("grid.csv", "daily.csv", "decision.json", "stress.csv"):
        if etf.digest(third / f) != etf.digest(study.RESULTS / ("TRANSFER_increment_" + f)):
            raise ValueError("Changed incremental record " + f)
    daily = pd.read_csv(
        third / "all.csv", parse_dates=True, index_col="date", float_precision="round_trip"
    )
    table = pd.read_csv(third / "grid.csv", float_precision="round_trip")
    selected = study.select(table, daily, False, increment.NAMES)
    decision = json.loads((third / "decision.json").read_text())
    if selected["eligible"] or any(v != decision[k] for k, v in selected.items()):
        raise ValueError("Incremental decision changed")
    pd.testing.assert_frame_equal(original[study.CONTROLS], daily[study.CONTROLS], check_exact=True)
    standard = table[table.case == "standard"].set_index("name").loc[daily.columns]
    excess = daily.sub(etf.cash_rates(daily.index, y), axis=0)
    np.testing.assert_allclose(excess.apply(etf.sharpe), standard.excess_sharpe, atol=1e-11, rtol=0)
    trials = diagnostics.comparisons(books["retest"], books[diagnostics.PEAK])
    grid, net = study.simulator(p, e, y, study.screen.CLOCK)(
        trials, "standard", **study.replay.SCENARIOS["standard"]
    )
    saved = pd.read_csv(study.RESULTS / "TRANSFER_diagnostics.csv", float_precision="round_trip")
    pd.testing.assert_frame_equal(
        saved.loc[saved.case == "standard", grid.columns], grid, check_exact=True
    )
    pd.testing.assert_frame_equal(
        daily[["retest", diagnostics.PEAK]],
        net[["retest", diagnostics.PEAK]],
        check_exact=True,
        check_freq=False,
    )
    return pd.concat(
        [
            original,
            daily.drop(columns=study.CONTROLS),
            net.drop(columns=["retest", diagnostics.PEAK]),
        ],
        axis=1,
        verify_integrity=True,
    )


def build(data):
    p, e, y, books, _ = data
    base = books["retest"]
    trials = dict(stability.proposals(p, e, base))
    audit = check_stability.verify(p, e, base, trials)
    for d in pd.to_datetime(["2019-01-04", "2020-03-23", "2023-05-05", "2025-04-30"]):
        events = {s: a for s, a in e.items() if s <= d}
        for name, t in stability.proposals(p.loc[:d], events, base.loc[:d]):
            pd.testing.assert_frame_equal(trials[name].loc[:d], t, rtol=0, atol=1e-12)
    return p, e, y, {k: books[k] for k in study.CONTROLS} | trials, audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "first", "second", "third", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    data = contrast.build(study.build(args.core))
    before = prior(data, args.first, args.second, args.third)
    study.run(build(data), args.out, prior=before, additional=stability.NAMES)
