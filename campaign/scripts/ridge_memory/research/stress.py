"""Post-selection diagnostics. These specifications cannot enter the forward evaluator."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ... import champion_etf as trial
from ... import etf_inputs
from ...champion_reconcile import reconcile
from ...ridge import model
from ...ridge_rotation import cents, revisions
from ...ridge_rotation import replay as parent
from ...ridge_rotation import rule as baseline
from .. import independent, rule


def scenarios(prices, rotation, memory):
    for key, values in [
        ("age_limit", (8, 12)),
        ("threshold", (0.8, 1.2)),
        ("smooth", (4, 6)),
        ("brake", (0.40, 0.60)),
        ("budget", (0.16, 0.24)),
    ]:
        for value in values:
            yield f"{key}_{value}", rule._positions(prices, rotation, **{key: value}), {}
    for key in ("gold_share", "chip_share", "brake", "budget"):
        yield f"remove_{key}", rule._positions(prices, rotation, **{key: 0.0}), {}
    for name, w in [("rotation", rotation), ("memory", memory)]:
        for capital in (10_000, 100_000, 1_000_000):
            yield f"{name}_{capital}", w, {"capital": capital}
        yield f"{name}_triple_fee", w, {"bps": 21}
        yield f"{name}_two_extra_sessions", w, {"lag": 3}


def allocations(prices, actions):
    rotation = baseline.targets(prices, model.guard(prices, actions, model.ridge(prices)))
    m = rule.targets(prices, rotation)
    independent.verify(prices, rotation, m)
    return rotation, m


def run(paths, output, revision=None):
    parent.check_code()
    p, actions, rates, _ = etf_inputs.load(*paths, etf_inputs.CALENDAR[:0])
    rotation, memory = allocations(p, actions)
    rows = []
    for name, w, config in scenarios(p, rotation, memory):
        args = p, w, "2017-01-03", trial.LAST_TEST, actions
        d, o = trial.simulate(*args, band=0.08, **config)
        audit = reconcile(*args, d, o, band=0.08, **config)
        if config.get("lag", 1) <= 2:
            cents.verify_limits(p, w, d, o, **config)
        if name == "memory_100000":
            original = d.ret
        m = trial.measures(d, rates)
        rows.append(
            {
                "case": name,
                **{
                    k: m[k]
                    for k in (
                        "cagr",
                        "drawdown",
                        "excess_sharpe",
                        "zero_sharpe",
                        "turnover_252",
                        "min_cash",
                        "max_gross",
                    )
                },
                **audit,
            }
        )
    if revision is not None:
        if trial.digest(revision) != revisions.REVISED:
            raise ValueError("Unexpected vintage for sensitivity test")
        other = trial.read_prices(revision)
        if not other.index.equals(p.index) or not p.iloc[:-1].equals(other.iloc[:-1]):
            raise ValueError("Unexpected revision window")
        _, new = allocations(other, actions)
        args = other, new, "2017-01-03", trial.LAST_TEST, actions
        d, o = trial.simulate(*args, band=0.08)
        reconcile(*args, d, o, band=0.08)
        np.testing.assert_array_equal(original.iloc[:-1], d.ret.iloc[:-1])

        def units(prices, w):
            return np.floor(100000 * w.iloc[-1] / prices[trial.TRADED].iloc[-1])

        check = {
            "status": "development_sensitivity_only",
            "sha256": revisions.REVISED,
            "absolute_unit_change": int(abs(units(p, memory) - units(other, new)).sum()),
            "last_return_change_bp": float(1e4 * (d.ret.iloc[-1] - original.iloc[-1])),
            "revised": trial.measures(d, rates),
        }
    output.mkdir(parents=True, exist_ok=False)
    pd.DataFrame(rows).to_csv(output / "stress.csv", index=False, float_format="%.12g")
    if revision is not None:
        (output / "revision.json").write_text(json.dumps(check, allow_nan=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("extension", "distributions", "rates", "output", "revision"):
        parser.add_argument("--" + key, type=Path, required=key != "revision")
    a = parser.parse_args()
    run((a.extension, a.distributions, a.rates), a.output, a.revision)
