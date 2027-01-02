"""Assess the descriptive standard maximum over all same-window comparisons."""

import argparse
import json
from pathlib import Path

import pandas as pd

from .. import champion_etf as etf
from . import contrast, diagnostics, robust, stability, study


def run(data, first, second, third, fourth, output):
    history = robust.prior(data, first, second, third)
    for f in ("grid.csv", "daily.csv", "decision.json", "stress.csv"):
        if etf.digest(fourth / f) != etf.digest(study.RESULTS / ("TRANSFER_stability_" + f)):
            raise ValueError("Changed stability record " + f)
    table = pd.read_csv(fourth / "grid.csv", float_precision="round_trip")
    rows = pd.read_csv(
        fourth / "all.csv", float_precision="round_trip", index_col="date", parse_dates=True
    )
    comparison = study.select(table, rows, False, stability.NAMES)
    decision = json.loads((fourth / "decision.json").read_text())
    if any(comparison[key] != decision[key] for key in comparison):
        raise ValueError("Changed stability decision")
    pd.testing.assert_frame_equal(history[study.CONTROLS], rows[study.CONTROLS], check_exact=True)
    combined = pd.concat(
        [history, rows.drop(columns=study.CONTROLS)], axis=1, verify_integrity=True
    )
    excess = combined.sub(etf.cash_rates(combined.index, data[2]), axis=0)
    peak = excess.apply(etf.sharpe).idxmax()
    if peak != diagnostics.PEAK or combined.shape != (2509, 77):
        raise ValueError("Unexpected study family or maximum")
    out = {peak: study.bands(combined, data[2], peak)}
    with output.open("x") as f:
        print(json.dumps(out, indent=2, allow_nan=False), file=f)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "first", "second", "third", "fourth", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(
        contrast.build(study.build(args.core)),
        args.first,
        args.second,
        args.third,
        args.fourth,
        args.out,
    )
