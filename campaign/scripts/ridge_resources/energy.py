"""Test oil and natural gas in split-adjusted trading lots on the locked development history."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay
from ..ridge_transfer import study as transfer
from . import check_energy, digital, follow, oil, panel, spot, study

EVENT = "metal_common_1_both"
CONTROLS = study.BASES + ["event"] + oil.SMOOTH


def history(first, second, rates):
    base = follow.history(first, rates)
    for file in ("grid.csv", "daily.csv", "decision.json", "stress.csv"):
        if etf.digest(second / file) != etf.digest(study.RESULTS / ("RESOURCES_spot_" + file)):
            raise ValueError("Changed event study " + file)
    table = pd.read_csv(second / "grid.csv", float_precision="round_trip")
    full = pd.read_csv(
        second / "all.csv", float_precision="round_trip", index_col="date", parse_dates=True
    )
    result = study.decision(table, full, events=True)
    record = json.loads((second / "decision.json").read_text())
    if (
        result["eligible"]
        or result["highest_standard"] != EVENT
        or any(result[k] != record[k] for k in result)
    ):
        raise ValueError("Unexpected event decision")
    pd.testing.assert_frame_equal(
        base[study.BASES + [follow.METAL]].rename(columns={follow.METAL: "metal"}),
        full[follow.CONTROLS],
        check_exact=True,
    )
    excess = full.sub(etf.cash_rates(full.index, rates), axis=0)
    std = table[table.case == "standard"].set_index("name").loc[full.columns]
    np.testing.assert_allclose(std.excess_sharpe, excess.apply(etf.sharpe), atol=1e-11, rtol=0)
    return pd.concat([base, full[spot.NAMES]], axis=1, verify_integrity=True)


def prepare(data, quotes):
    p, v, source, e, y = data
    stocks, _ = follow.prepare(data, quotes[0])
    prices, volume, errors = oil.read()
    p = p.join(prices, validate="one_to_one")
    v = v.join(volume, validate="one_to_one")
    controls = {
        k: stocks[EVENT if k == "event" else k].reindex(columns=oil.ALL, fill_value=0.0)
        for k in study.BASES + ["event"]
    }
    parents = {k: controls[k] for k in oil.PARENTS}
    controls.update({k + "_smooth": oil.smooth(w) for k, w in parents.items()})
    proposals = dict(oil.proposals(p, v, parents))
    audit = check_energy.verify(p, v, parents, proposals)
    audit["max_physical_cent_noise_usd"] = errors
    for d in pd.to_datetime(["2018-01-05", "2020-04-29", "2023-05-05", "2024-01-24", "2026-06-02"]):
        for k, t in oil.proposals(p.loc[:d], v.loc[:d], {k: w.loc[:d] for k, w in parents.items()}):
            pd.testing.assert_frame_equal(proposals[k].loc[:d], t, atol=1e-12, rtol=0)
    return (p, v, source, e, y), controls | proposals, audit


def paired(net, rates, key, parent):
    # The shared three-column routine names its second comparison "guard".
    frame = net[["reference", parent, key]].rename(columns={parent: "guard"})
    pairs = []
    for block in (21, 63):
        entry = transfer.intervals.estimates(frame, rates, key, block)
        entry["parent_name"] = parent
        entry["parent"] = entry.pop("guard")
        pairs.append(entry)
    return pairs


def run(data, quotes, first, second, out):
    rates = data[-1]
    prior = history(first, second, rates)
    expanded, books, audit = prepare(data, quotes)
    measure = study.assessment(expanded)
    rows = []
    for case, opts in replay.SCENARIOS.items():
        table, net = measure(books, case, **opts)
        if case == "standard":
            standard = net
            before = prior[study.BASES + [EVENT]].rename(columns={EVENT: "event"})
            np.testing.assert_allclose(net[list(before)], before, atol=1e-12, rtol=0)
        rows.append(table)
        print("Reconciled", case, flush=True)
    grid = pd.concat(rows, ignore_index=True)
    doc = study.decision(grid, standard, energy=True)
    out.mkdir(exist_ok=False)
    grid.to_csv(out / "grid.csv", index=False)
    standard.to_csv(out / "all.csv", float_format="%.17g")
    picks = list(
        dict.fromkeys(doc["eligible"][:1] + [doc["highest_minimum"], doc["highest_standard"]])
    )
    print(doc["eligible"], picks, flush=True)
    chosen = {k: books[k] for k in CONTROLS + picks}
    standard[list(chosen)].to_csv(out / "daily.csv", float_format="%.17g")
    pd.concat([measure(chosen, case, **opts)[0] for case, opts in transfer.EXTRA.items()]).to_csv(
        out / "stress.csv", index=False
    )
    doc["audit"] = audit
    union = pd.concat([prior, standard[oil.SMOOTH + oil.NAMES]], axis=1, verify_integrity=True)
    doc["intervals"] = {k: transfer.bands(union, rates, k) for k in picks + [EVENT]}
    doc["paired"] = {k: paired(standard, rates, k, k.split("_")[0]) for k in picks}
    doc["paired"][EVENT] = paired(prior, rates, EVENT, follow.METAL)
    (out / "decision.json").write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "cash", "digital", "first", "second", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(
        panel.read(args.core, args.cash),
        digital.read(args.digital),
        args.first,
        args.second,
        args.out,
    )
