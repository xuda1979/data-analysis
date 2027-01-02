"""Hold the parent targets fixed and apply only past, already known event scores."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from ..ridge import replay
from . import digital, energy, follow, panel, spot, study

LAGS = (5, 21, 63, 126)


def run(data, quotes, out):
    parents, _ = follow.prepare(data, quotes[0])
    base = parents["metal"]
    scores = dict(spot.signals(quotes[0], 1))["common"]
    books = {"metal": base, "metal_current": parents[energy.EVENT]}
    for lag in LAGS:
        w = base.copy()
        grow = base[["SMH", "QQQ"]]
        pulse = scores.shift(lag, fill_value=0).reindex(base.index, fill_value=0)
        available = (0.95 - base.sum(axis=1)).clip(lower=0)
        pair = grow.sum(axis=1)
        amount = 0.3 * pulse * np.where(pulse > 0, available, pair)
        w[["SMH", "QQQ"]] = grow + grow.div(pair.where(pair > 0, 1), axis=0).mul(amount, axis=0)
        books[f"metal_lag{lag}"] = w
    measure = study.assessment(data)
    results = []
    previous = pd.read_csv(study.RESULTS / "RESOURCES_spot_grid.csv", float_precision="round_trip")
    for case, opts in replay.SCENARIOS.items():
        table, net = measure(books, case, **opts)
        if case == "standard":
            original = pd.read_csv(
                study.RESULTS / "RESOURCES_spot_daily.csv",
                float_precision="round_trip",
                index_col="date",
                parse_dates=True,
            )
            pd.testing.assert_frame_equal(
                net[["metal", "metal_current"]],
                original[["metal", energy.EVENT]].rename(columns={energy.EVENT: "metal_current"}),
                check_exact=True,
                check_freq=False,
            )
        old = previous[previous.case == case].set_index("name")
        for k, s in (("metal", "metal"), ("metal_current", energy.EVENT)):
            pd.testing.assert_series_equal(
                table.set_index("name").loc[k], old.loc[s], check_names=False, check_exact=True
            )
        results.append(table)
    pd.concat(results).to_csv(out, index=False, mode="x")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "cash", "digital", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(panel.read(args.core, args.cash), digital.read(args.digital), args.out)
