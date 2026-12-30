"""Replay the locked stress and cost proposals, with all controls and failed screens."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..ridge import replay
from ..ridge_resources import book, digital, energy, follow, panel, study
from ..ridge_transfer import study as transfer
from . import rule


def controls(books):
    return {k: books[k] for k in rule.BASES[:-1]} | {"event": books[energy.EVENT]}


def screen(grid, net, names, previous=None):
    cols = rule.BASES + names
    if (
        list(net) != cols
        or not net.index.equals(panel.CLOCK)
        or not np.isfinite(net).all().all()
        or (net <= -1).any().any()
        or len(grid) != 4 * len(cols)
        or set(grid.name) != set(cols)
        or set(grid.case) != set(replay.SCENARIOS)
        or grid.duplicated(["name", "case"]).any()
        or not np.isfinite(grid.drop(columns=["name", "case"])).all().all()
    ):
        raise ValueError("Require complete matched development paths")
    g = grid.set_index(["name", "case"])
    ref = g.loc[("retest", "standard")]
    checks = {}
    for key in names:
        t = g.loc[key]
        main = t.loc["standard"]
        parent = key.split("_")[0]
        gates = {}
        for other in ["reference", "retest", parent]:
            match = g.loc[other].loc[t.index]
            gates[other + "_growth"] = (t.cagr > match.cagr).all()
            gates[other + "_sharpe"] = (t.excess_sharpe > match.excess_sharpe).all()
            if other == parent:
                gates[other + "_drawdown"] = main.drawdown < match.loc["standard", "drawdown"]
            else:
                gates[other + "_drawdown"] = (t.drawdown < match.drawdown).all()
        if previous is not None:
            gates.update(
                previous_growth=main.cagr > previous.cagr,
                previous_sharpe=main.excess_sharpe > previous.excess_sharpe,
                previous_drawdown=main.drawdown < previous.drawdown,
            )
        logs = np.log1p(net[key]) - np.log1p(net.retest)
        annual = logs.groupby(logs.index.year).sum()
        omit = np.expm1(annual.sum() - annual)
        gates.update(
            material_sr=main.excess_sharpe - ref.excess_sharpe >= 0.05,
            material_return_or_risk=max(main.cagr - ref.cagr, ref.drawdown - main.drawdown)
            >= 0.005,
            early=main.early > ref.early,
            late=main.late > ref.late,
            turnover=main.turnover_252 <= 1.10 * ref.turnover_252,
            deletion=omit.min() > 0,
            capacity=t.max_participation.max() <= 0.01,
        )
        checks[key] = {
            "failed": [k for k, v in gates.items() if not v],
            "standard": float(main.excess_sharpe),
            "worst": float(t.excess_sharpe.min()),
            "omitted": int(omit.idxmin()),
            "minimum_relative_wealth": float(omit.min()),
        }
    ranked = sorted(names, key=lambda k: (-checks[k]["worst"], k))
    return {
        "eligible": [k for k in ranked if not checks[k]["failed"]],
        "highest_minimum": ranked[0],
        "highest_standard": min(names, key=lambda k: (-checks[k]["standard"], k)),
        "checks": checks,
    }


def validate(standard, grid):
    before = pd.read_csv(
        study.RESULTS / "RESOURCES_spot_daily.csv",
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    ).rename(columns={energy.EVENT: "event"})
    pd.testing.assert_frame_equal(
        standard[rule.BASES], before[rule.BASES], check_freq=False, check_exact=True
    )
    prev = pd.read_csv(study.RESULTS / "RESOURCES_spot_grid.csv", float_precision="round_trip")
    # In spot the event row is a child of metal. The energy replay stores
    # the same event as a standalone control, including zero relative P&L.
    separate = pd.read_csv(
        study.RESULTS / "RESOURCES_energy_grid.csv", float_precision="round_trip"
    )
    prev = pd.concat([prev, separate.loc[separate.name == "event", prev.columns]])

    def select(g):
        return g[g.name.isin(rule.BASES)].set_index(["name", "case"]).sort_index()

    pd.testing.assert_frame_equal(select(grid), select(prev), rtol=0, atol=1e-10)


def attribute(data, chosen):
    p, _, _, events, _ = data
    inputs = book.prepare(p, events)
    stats = []
    for case, opts in replay.SCENARIOS.items():
        daily, _, fills = book.run(inputs, chosen, **opts)
        effects = {}
        for j, k in enumerate(chosen):
            parts = study.attribution(
                p, inputs, fills[:, j], daily[:, j, 0], opts.get("bps", 7), 1e5
            )
            effects[k] = parts
            if k in rule.BASES:
                continue
            for other in (k.split("_")[0], "retest"):
                diff = parts - effects[other]
                base = np.exp(effects[other].sum())
                delta = (
                    10000 * base * diff * (np.expm1(diff.sum()) / diff.sum() if diff.sum() else 1)
                )
                stats.append(
                    dict(name=k, case=case, comparison=other, total=delta.sum(), **delta.to_dict())
                )
    return pd.DataFrame(stats)


def run(data, bases, trials, names, audit, out, prior=None, previous=None):
    if list(trials) != names or list(bases) != rule.BASES:
        raise ValueError("Unexpected study family")
    books = bases | trials
    measure = study.assessment(data)
    rows = []
    for case, opts in replay.SCENARIOS.items():
        table, net = measure(books, case, **opts)
        if case == "standard":
            standard = net
        rows.append(table)
        print("Reconciled", case, flush=True)
    grid = pd.concat(rows, ignore_index=True)
    validate(standard, grid)
    doc = screen(grid, standard, names, previous)
    picks = list(
        dict.fromkeys(doc["eligible"][:1] + [doc["highest_minimum"], doc["highest_standard"]])
    )
    print("Eligible", doc["eligible"], "diagnostics", picks, flush=True)
    out.mkdir(exist_ok=False)
    chosen = {k: books[k] for k in rule.BASES + picks}
    grid.to_csv(out / "grid.csv", index=False)
    standard.to_csv(out / "all.csv", float_format="%.17g")
    standard[list(chosen)].to_csv(out / "daily.csv", float_format="%.17g")
    attribute(data, chosen).to_csv(out / "attribution.csv", index=False)
    stress = pd.concat([measure(chosen, c, **o)[0] for c, o in transfer.EXTRA.items()])
    stress.to_csv(out / "stress.csv", index=False)
    y = data[-1]
    union = (
        standard
        if prior is None
        else pd.concat([prior, standard[names]], axis=1, verify_integrity=True)
    )
    doc["audit"] = audit
    doc["intervals"] = {k: transfer.bands(union, y, k) for k in picks}
    doc["paired"] = {k: energy.paired(standard, y, k, k.split("_")[0]) for k in picks}
    (out / "decision.json").write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")


def main():
    from . import check

    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("core", "cash", "digital", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    data = panel.read(args.core, args.cash)
    inputs, _ = follow.prepare(data, digital.read(args.digital)[0])
    bases = controls(inputs)
    p, _, _, e, _ = data
    trial = dict(rule.proposals(p, e, bases))
    audit = check.verify(p, e, bases, trial)
    run(data, bases, trial, rule.NAMES, audit, args.out)


if __name__ == "__main__":
    main()
