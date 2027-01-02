"""Final synchronized path test with the earlier two studies included in uncertainty."""

import argparse
from pathlib import Path

import pandas as pd

from ..ridge_resources import digital, follow, panel
from . import followup, joint, paths, study


def previous(first, second):
    prior = followup.prior(first)
    net = followup.prior(second, "paths")
    previous_net = pd.concat([prior, net[paths.NAMES]], axis=1, verify_integrity=True)
    table = pd.read_csv(second / "grid.csv", float_precision="round_trip").set_index(
        ["name", "case"]
    )
    return previous_net, table.loc[(joint.PREVIOUS, "standard")]


def main():
    from . import check_joint, check_paths

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "cash", "digital", "first", "second", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    prior, prev = previous(args.first, args.second)
    data = panel.read(args.core, args.cash)
    p, _, _, e, _ = data
    books, _ = follow.prepare(data, digital.read(args.digital)[0])
    bases = study.controls(books)
    x, y, scores = paths.forecasts(p, e, bases["retest"])
    check_paths.verify(p, e, bases, x, y, scores, dict(paths.proposals(p, e, bases, scores)))
    s = scores["surrender"]
    y = joint.labels(p, e, bases["retest"])
    scores = joint.forecasts(x, y)
    trial = dict(joint.proposals(p, e, bases["event"], s, scores))
    audit = check_joint.verify(p, e, bases, x, s, y, scores, trial)
    study.run(data, bases, trial, joint.NAMES, audit, args.out, prior, prev)


if __name__ == "__main__":
    main()
