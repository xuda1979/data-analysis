"""Independent target and order checks for the selected and highest-Sharpe rules."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..ridge_auction import audit as old
from ..ridge_auction import independent as direct
from ..ridge_auction import screen
from . import independent, rule, study

PICK = "auction_open_42_rotation"
PEAK = "auction_open_42_insurance"


def parent(p, w, bars):
    # Rebuild the entire auction parent from the registered Response holdings.
    for key in ("area", "range", "retain", "wait"):
        w = direct.apply(p, w, bars, rule.LEADERS[key])
    return direct.support(bars, w, rule.PARENT)


def signals(p, w, bars):
    prior = parent(p, w, bars)
    targets = dict(rule.proposals(p, w, bars))
    errors = {}
    for name, t in targets.items():
        b = prior if name.startswith("auction_") else w
        errors[name] = direct.check(t, independent.recompute(bars, b, name))
    for stamp in ("2019-09-30", "2023-05-05", "2025-12-31"):
        cut = dict(rule.proposals(p.loc[:stamp], w.loc[:stamp], [v.loc[:stamp] for v in bars]))
        for name, t in targets.items():
            pd.testing.assert_frame_equal(t.loc[:stamp], cut[name], check_exact=True)
    return targets, errors


def run(root, out):
    p, e, y, w, bars = screen.inputs(root)
    targets, errors = signals(p, w, bars)
    if len(errors) != 32:
        raise ValueError("Incomplete signal set")
    print("Verified all signals", max(errors.values()), flush=True)
    books = {}
    daily = {}
    for key, target in ((PICK, targets[PICK]), (PEAK, targets[PEAK]), ("response", w)):
        cases = {} if key == "response" else screen.replay.SCENARIOS.copy()
        if key != PEAK:
            cases.update(
                small={"capital": 10000},
                large={"capital": 1000000},
                triple_fee={"bps": 21},
                lag3={"lag": 3},
                combined_extreme={"bps": 21, "lag": 3},
            )
        books[key] = {}
        for case, settings in cases.items():
            result, r = old.audit_book(p, e, y, target, settings)
            books[key][case] = result
            if case == "standard":
                daily[key] = r
            print(key, case, flush=True)
    out.mkdir(exist_ok=False)
    report = {"decision_days": len(w.loc[direct.FIRST :]), "signal_errors": errors, "books": books}
    (out / "audit.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    pd.DataFrame(daily).to_csv(out / "audited.csv", float_format="%.17g", index_label="date")


def verify(study_dir, out):
    def read(name):
        return pd.read_csv(name, index_col="date", parse_dates=True, float_precision="round_trip")

    net = read(study_dir / "daily.csv")
    table = pd.read_csv(study_dir / "search.csv", float_precision="round_trip")
    decision = study.rank(table, net)
    if decision["eligible"] != [PICK] or decision["highest_standard"] != PEAK:
        raise ValueError("Selection differs")
    attached = json.loads((study_dir / "selection.json").read_text())
    if any(attached[k] != v for k, v in decision.items()):
        raise ValueError("Decision mismatch")
    pd.testing.assert_frame_equal(net[[PICK, PEAK]], read(out / "audited.csv"), check_exact=True)
    archived = read(study.RESULTS / "AUCTION_development.csv")
    pd.testing.assert_frame_equal(
        net[list(study.CONTROLS)], archived[list(study.CONTROLS)], check_exact=True
    )
    report = json.loads((out / "audit.json").read_text())
    table = table.set_index(["name", "case"])
    for key in (PICK, PEAK):
        for case in screen.replay.SCENARIOS:
            actual = report["books"][key][case]
            for field in (
                "cagr",
                "drawdown",
                "excess_sharpe",
                "zero_sharpe",
                "costs",
                "turnover_252",
            ):
                np.testing.assert_allclose(
                    actual[field], table.at[(key, case), field], rtol=0, atol=1e-12
                )
    net[[*study.CONTROLS, PICK, PEAK]].to_csv(
        out / "development.csv", index_label="date", float_format="%.17g"
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "study", "output"):
        a.add_argument(key, type=Path)
    args = a.parse_args()
    run(args.inputs, args.output)
    verify(args.study, args.output)
