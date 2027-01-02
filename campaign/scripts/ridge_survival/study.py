"""Locked survival experiment. Reject a changed control, label support or calendar."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge_funding import final, joint
from ..ridge_funding import study as funding
from ..ridge_resources import digital, energy, follow, panel
from ..ridge_resources.study import RESULTS
from . import rule


def history(first, second, third):
    prior, previous = final.previous(first, second)
    if (
        etf.digest(third / "all.csv")
        != "002b502fda439d018d6bdcc12aa90058e9f03a7cb808c7ee043b0b9296a3a757"
    ):
        raise ValueError("Unexpected joint daily paths")
    for name in ("grid.csv", "decision.json", "stress.csv", "daily.csv", "attribution.csv"):
        if etf.digest(third / name) != etf.digest(RESULTS / ("FUNDING_joint_" + name)):
            raise ValueError("Unexpected joint output " + name)
    frame = pd.read_csv(
        third / "all.csv", index_col="date", parse_dates=True, float_precision="round_trip"
    )
    table = pd.read_csv(third / "grid.csv", float_precision="round_trip")
    funding.validate(frame, table)
    doc = funding.screen(table, frame, joint.NAMES, previous)
    saved = json.loads((third / "decision.json").read_text())
    if doc["eligible"] or any(saved[k] != v for k, v in doc.items()):
        raise ValueError("Unexpected prior decision")
    return pd.concat([prior, frame[joint.NAMES]], axis=1, verify_integrity=True), previous


def prepare(data, books):
    p, _, _, events, _ = data
    bases = funding.controls(books)
    x = rule.features(p, events, bases["retest"])
    y = rule.responses(p, events)
    scores = rule.fit(x, y)
    trials = dict(rule.proposals(p, events, bases["event"], scores))
    return bases, x, y, scores, trials


def predictive(scores, y):
    # Average daily pairwise sign agreement, across all ten unordered pairs.
    # Zero for any tied pair. Use identical, fully mature dates for each rule.
    a, b = np.triu_indices(5, k=1)
    rng = np.random.default_rng(20261231)
    size = 63
    outcome = slice(504, -44)
    n = len(panel.CLOCK[outcome])
    starts = rng.integers(0, n, size=(5000, (n + size - 1) // size))
    lengths = np.minimum(size, n - np.arange(0, n, size))
    rows = []
    for (control, kind, label), values in scores.items():
        realized = (y[label] if label != "blend" else (y["lasting"] + y["surrender"]) / 2)[outcome]
        f = values[outcome]
        if not np.isfinite(f).all() or not np.isfinite(realized).all():
            raise ValueError("Missing mature outcome")
        agreement = np.sign(f[:, a] - f[:, b]) * np.sign(realized[:, a] - realized[:, b])
        net = agreement.mean(axis=1)
        prefix = np.r_[0, np.tile(net, 2).cumsum()]
        sims = (prefix[starts + lengths] - prefix[starts]).sum(axis=1) / n
        lo, hi = np.quantile(sims, [0.025, 0.975])
        rows.append(
            {
                "score": f"{control}_{kind}_{label}",
                "n": n,
                "pairs": agreement.size,
                "concordant": int((agreement > 0).sum()),
                "tied": int((agreement == 0).sum()),
                "mean": net.mean(),
                "low": lo,
                "high": hi,
            }
        )
    return pd.DataFrame(rows)


def run(data, prepared, prior, prev, audit, out):
    bases, _x, y, scores, trials = prepared
    candidates = {k: trials[k] for k in rule.NAMES}
    funding.run(data, bases, candidates, rule.NAMES, audit, out, prior, prev)
    net = pd.read_csv(
        out / "all.csv", index_col="date", parse_dates=True, float_precision="round_trip"
    )
    stats = json.loads((out / "decision.json").read_text())
    paired = net.join(prior[[joint.PREVIOUS]], validate="one_to_one")
    result = {k: energy.paired(paired, data[-1], k, joint.PREVIOUS) for k in stats["intervals"]}
    (out / "versus.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    predictive(scores, y).to_csv(out / "predictive.csv", index=False)


def main():
    from . import check

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "cash", "digital", "first", "second", "third", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    prior, prev = history(args.first, args.second, args.third)
    data = panel.read(args.core, args.cash)
    marks = digital.read(args.digital)[0]
    books, _ = follow.prepare(data, marks)
    prepared = prepare(data, books)
    audit = check.verify(data[0], data[3], *prepared)
    run(data, prepared, prior, prev, audit, args.out)


if __name__ == "__main__":
    main()
