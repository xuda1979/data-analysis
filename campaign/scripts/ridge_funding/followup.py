"""Reproduce the adverse path experiment only after verifying the original decisions."""

import argparse
import json
from pathlib import Path

import pandas as pd

from .. import champion_etf as etf
from ..ridge_resources import digital, follow, panel
from ..ridge_resources.study import RESULTS
from . import paths, rule, study

DIGESTS = {
    "first": "254e407f808ee348887d73a6e6f29b3726ebea1f4335a941d5376325ada25264",
    "paths": "f3c51281da08f57e13c0e073d62883df6be48f24d3be2403fc3f3d50a025c9d8",
}


def prior(source, group="first"):
    if etf.digest(source / "all.csv") != DIGESTS[group]:
        raise ValueError("Different prior daily paths")
    names = rule.NAMES if group == "first" else paths.NAMES
    for file in ("grid.csv", "daily.csv", "attribution.csv", "stress.csv", "decision.json"):
        if etf.digest(source / file) != etf.digest(RESULTS / (f"FUNDING_{group}_" + file)):
            raise ValueError("Unreproduced prior trial " + file)
    table = pd.read_csv(source / "grid.csv", float_precision="round_trip")
    net = pd.read_csv(
        source / "all.csv", parse_dates=True, index_col="date", float_precision="round_trip"
    )
    study.validate(net, table)
    recomputed = study.screen(table, net, names)
    recorded = json.loads((source / "decision.json").read_text())
    if recomputed["eligible"] or any(recorded[k] != v for k, v in recomputed.items()):
        raise ValueError("Previous decisions changed")
    return net


def main():
    from . import check_paths

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "cash", "digital", "first", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    net = prior(args.first)
    data = panel.read(args.core, args.cash)
    p, _, _, e, _ = data
    books, _ = follow.prepare(data, digital.read(args.digital)[0])
    bases = study.controls(books)
    x, y, scores = paths.forecasts(p, e, bases["retest"])
    trial = dict(paths.proposals(p, e, bases, scores))
    audit = check_paths.verify(p, e, bases, x, y, scores, trial)
    study.run(data, bases, trial, paths.NAMES, audit, args.out, net)


if __name__ == "__main__":
    main()
