"""Verify the fixed first-stage evidence and screen the adaptive second family."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay as ridge
from . import learning, panel, rule, study
from .panel import ASSETS, CLOCK
from .study import CONTROLS, DIAGNOSTICS, RESULTS


def previous(folder, y):
    for file in ("search.csv", "development.csv", "decision.json", "stress.csv"):
        if etf.digest(folder / file) != etf.digest(RESULTS / ("GLOBAL_" + file)):
            raise ValueError("Changed first stage result " + file)
    table = pd.read_csv(folder / "search.csv", float_precision="round_trip")
    net = pd.read_csv(
        folder / "all.csv", index_col="date", parse_dates=True, float_precision="round_trip"
    )
    before = study.rank(table, net)
    recorded = json.loads((folder / "decision.json").read_text())
    if before["eligible"] or any(v != recorded[k] for k, v in before.items()):
        raise ValueError("First stage changed")
    excess = net.sub(etf.cash_rates(CLOCK, y), axis=0)
    std = table[table.case == "standard"].set_index("name").loc[net.columns]
    np.testing.assert_allclose(excess.apply(etf.sharpe), std.excess_sharpe, atol=1e-11, rtol=0)
    return table, net


def run(data, prior, out):
    from . import check_learning

    p, v, base, ref, e, y = data
    initial, old = previous(prior, y)
    parents, _ = study.generate(p, v, base, ref)
    trials = dict(learning.proposals(p, v, base, e))
    check = check_learning.verify(p, v, base, e, trials, labels=learning.outcomes(p, e))
    print("Rebuilt maturity gates", check, flush=True)
    for day in pd.to_datetime(["2020-03-16", "2023-05-05", "2025-06-30"]):
        past = {k: x for k, x in e.items() if k <= day}
        for name, t in learning.proposals(p.loc[:day], v.loc[:day], base.loc[:day], past):
            pd.testing.assert_frame_equal(t, trials[name].loc[:day], check_exact=True)
    measure = study.assess(p[ASSETS], e, y, v)
    chosen = {k: parents[k] for k in CONTROLS}
    paired = chosen | trials
    controls = CONTROLS + DIAGNOSTICS
    merged = []
    for case, options in ridge.SCENARIOS.items():
        t, net = measure(paired, case, **options)
        before = initial[initial.case == case].set_index("name")
        pd.testing.assert_frame_equal(
            t.set_index("name").loc[CONTROLS], before.loc[CONTROLS], rtol=1e-11, atol=1e-11
        )
        if case == "standard":
            pd.testing.assert_frame_equal(
                net[CONTROLS], old[CONTROLS], check_freq=False, check_exact=True
            )
            standard = net.join(old[DIAGNOSTICS])
        merged.extend([t, before.loc[DIAGNOSTICS].reset_index()])
        print("Reconciled", case, flush=True)
    table = pd.concat(merged, ignore_index=True)
    decision = study.rank(table, standard)
    selected = list(dict.fromkeys([decision["diagnostic"], decision["highest_standard"]]))
    print("Eligible", decision["eligible"], "Diagnostics", selected, flush=True)
    union = pd.concat([old, standard.drop(columns=controls)], axis=1, verify_integrity=True)
    earlier = "transmission_42_cash_duration"
    decision["signal_audit"] = check
    decision["intervals"] = {k: study.uncertainty(standard, y, k) for k in selected}
    decision["combined"] = {k: study.uncertainty(union, y, k) for k in [earlier] + selected}
    chosen.update({k: trials[k] for k in selected})
    chosen[earlier] = parents[earlier]
    extra = []
    for label, settings in [
        ("small", {"capital": 10000.0}),
        ("large", {"capital": 1e6}),
        ("triple", {"bps": 21}),
        ("lag3", {"lag": 3}),
        ("extreme", {"bps": 21, "lag": 3}),
    ]:
        extra.append(measure(chosen, label, **settings)[0])
    for region in rule.REGIONS:
        reduced = dict(learning.proposals(p, v, base, e, omit=region))
        subset = {k: reduced[k] for k in selected}
        subset[earlier] = dict(rule.proposals(p, v, base, omit=region))[earlier]
        extra.append(measure(subset, "omit_" + region)[0])
    out.mkdir(parents=True, exist_ok=False)
    table.to_csv(out / "search.csv", index=False)
    standard.to_csv(out / "all.csv", float_format="%.17g")
    union[list(chosen)].to_csv(out / "development.csv", float_format="%.17g")
    pd.concat(extra).to_csv(out / "stress.csv", index=False)
    (out / "decision.json").write_text(json.dumps(decision, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "cash", "first", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(panel.read(args.inputs, args.cash), args.first, args.output)
