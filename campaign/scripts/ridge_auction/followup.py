"""Recompute the 24 additional entries, retaining the entire initial search."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import screen, support


def load(root):
    table = pd.read_csv(root / "search.csv", float_precision="round_trip")
    net = pd.read_csv(
        root / "family.csv", index_col="date", parse_dates=True, float_precision="round_trip"
    )
    doc = json.loads((root / "decision.json").read_text())
    return table, net, doc


def validate(table, net, doc):
    primary = screen.rank(table, net)
    leaders = {g: screen.leader(table[table.name.str.startswith(g + "_")]) for g in screen.GROUPS}
    if (
        leaders != doc["leaders"]
        or primary["eligible"]
        or primary["diagnostic"] != doc["diagnostic"]
        or any(primary[k] != doc[k] for k in primary)
    ):
        raise ValueError("Changed first study or unexpected selection")
    return leaders


def evaluate(data, base, output, measure=screen.score):
    p, e, rates, w, bars = data
    table, net, doc = load(base)
    leaders = validate(table, net, doc)
    additions = []
    paths = {}
    for name, t in support.proposals(p, w, bars, leaders):
        x = t.loc["2016-12-29":]
        if (
            not np.isfinite(x).all().all()
            or x.min().min() < 0
            or x.sum(axis=1).max() > 0.95 + 1e-12
        ):
            raise ValueError("Invalid allocation")
        rows, paths[name] = measure(p, e, rates, name, t)
        additions.extend(rows)
        print(name, flush=True)
    if len(additions) != 96 or len(paths) != 24:
        raise ValueError("Missing follow-up")
    full = pd.concat([table, pd.DataFrame(additions)], ignore_index=True)
    results = pd.concat([net, pd.DataFrame(paths)], axis=1).rename_axis("date")
    report = screen.rank(full, results, count=90)
    order = sorted(paths, key=lambda k: (-report["checks"][k]["worst_excess_sharpe"], k))
    pick = (report["eligible"] or order)[0]
    report.update(diagnostic=pick, leaders=leaders)
    print(report["eligible"], pick, flush=True)
    output.mkdir(exist_ok=False)
    full.to_csv(output / "search.csv", index=False)
    results.to_csv(output / "family.csv", float_format="%.17g")
    report["intervals"] = screen.intervals(results, rates, pick)
    (output / "decision.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    for flag in ("inputs", "first", "output"):
        a.add_argument(flag, type=Path)
    args = a.parse_args()
    evaluate(screen.inputs(args.inputs), args.first, args.output)
