"""Compare simple, prior-only SMH allocations. No performance-based selection."""

import argparse
from pathlib import Path

import pandas as pd

from . import contrast, study
from .attribution import PEAK

FIRST = pd.Timestamp("2019-01-04")


def comparisons(retest, candidate):
    books = {"retest": retest, PEAK: candidate}

    def set_smh(parent, smh):
        out = retest.copy()
        tail = parent.loc[FIRST:].copy()
        allocated = smh.loc[FIRST:]
        if (tail.SMH >= 0.95).any():
            raise ValueError("No remainder to scale")
        changed = tail.mul((0.95 - allocated) / (0.95 - tail.SMH), axis=0)
        changed.SMH = allocated
        out.loc[FIRST:] = changed
        return out

    signal = candidate.SMH - retest.SMH
    fixed = retest.SMH + 0.05 * (0.95 - retest.SMH)
    lagged = (retest.SMH + signal.shift().rolling(63).mean()).clip(0, 0.95)
    books["constant"] = set_smh(retest, fixed)
    books["lagged"] = set_smh(retest, lagged)
    books["smh_only"] = set_smh(retest, candidate.SMH)
    books["without_smh_change"] = set_smh(candidate, retest.SMH)
    return books


def run(data, output):
    p, e, y, books, _ = data
    trials = comparisons(books["retest"], books[PEAK])
    for cutoff in ("2019-01-04", "2020-03-23", "2023-05-05", "2025-12-31"):
        for name, t in comparisons(books["retest"].loc[:cutoff], books[PEAK].loc[:cutoff]).items():
            pd.testing.assert_frame_equal(trials[name].loc[:cutoff], t, check_exact=True)
    clock = study.screen.CLOCK
    evaluate = study.simulator(p, e, y, clock)
    rows = []
    for case, opts in study.replay.SCENARIOS.items():
        grid, net = evaluate(trials, case, **opts)
        if case == "standard":
            orig = pd.read_csv(
                study.RESULTS / "TRANSFER_increment_daily.csv",
                float_precision="round_trip",
                index_col="date",
                parse_dates=True,
            )
            pd.testing.assert_frame_equal(
                net[["retest", PEAK]], orig[["retest", PEAK]], check_freq=False, check_exact=True
            )
        grid["mean_smh_target_after_start"] = [
            trials[k].loc[FIRST:, "SMH"].mean() for k in grid.name
        ]
        rows.append(grid)
    pd.concat(rows).to_csv(output, mode="x", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(contrast.build(study.build(args.core)), args.output)
