"""Rebuild the development comparison of 51 extensions. No forward inputs."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ... import champion_etf as etf
from ... import etf_inputs
from ...ridge import model
from ...ridge_rotation import replay as parent
from ...ridge_rotation import rule as rotation_rule
from ...ridge_rotation.screen import simulate
from .. import comparison, rule
from .universe import family

PICK = "mix_strong_confirm"


def select(table):
    """Use the weakest stressed Sharpe to rank eligible specifications."""
    base = table[table.name == "rotation"].set_index("case")
    labels = set(parent.original.SCENARIOS)
    if set(base.index) != labels or table.duplicated(["name", "case"]).any():
        raise ValueError("Duplicate or missing execution cases")
    ranking = {}
    for name, rows in table.groupby("name"):
        if set(rows.case) != labels:
            raise ValueError("Missing execution scenario")
        if name in ("reference", "rotation"):
            continue
        m = rows.set_index("case").loc[base.index]
        improves = (
            (m.cagr > base.cagr)
            & (m.drawdown < base.drawdown)
            & (m.excess_sharpe > base.excess_sharpe)
        )
        if (
            improves.all()
            and m.at["standard", "late_cagr"] > base.at["standard", "late_cagr"]
            and m.at["standard", "late_sharpe"] > base.at["standard", "late_sharpe"]
        ):
            ranking[name] = float(m.excess_sharpe.min())
    if not ranking:
        raise ValueError("No qualifying rule")
    return sorted(ranking, key=lambda k: (-ranking[k], k))


def run(paths, output, jobs):
    parent.check_code()
    p, events, rates, _ = etf_inputs.load(*paths, etf_inputs.CALENDAR[:0])
    baseline = rotation_rule.targets(p, model.guard(p, events, model.ridge(p)))
    choices = [("reference", etf.signals(p, baseline=True)), ("rotation", baseline)]
    choices.extend(family(p, events, baseline))
    if len(choices) != 53 or len(dict(choices)) != 53:
        raise ValueError("Wrong search family")
    declared = rule.targets(p, baseline)
    np.testing.assert_allclose(
        dict(choices)[PICK].loc["2016-12-29":],
        declared.loc["2016-12-29":],
        atol=1e-12,
        rtol=0,
        equal_nan=False,
    )
    rows = []
    returns = {}
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        work = ((k, w, p, events, rates) for k, w in choices)
        for data, series in pool.map(simulate, work):
            returns[data[0]["name"]] = series
            excess = series - etf.cash_rates(series.index, rates)
            data[0]["early_sharpe"] = etf.sharpe(excess.loc[:"2020"])
            data[0]["late_sharpe"] = etf.sharpe(excess.loc["2021":])
            rows.extend(data)
    table = pd.DataFrame(rows)
    eligible = select(table)
    if eligible[0] != PICK:
        raise ValueError("Selection did not reproduce")
    net = pd.DataFrame(returns)
    inference = {
        "eligible": eligible,
        "selected": PICK,
        "intervals": [comparison.compare(net, rates, PICK, n) for n in (21, 63)],
    }
    output.mkdir(parents=True, exist_ok=False)
    table.to_csv(output / "search.csv", index=False, float_format="%.12g")
    net.to_csv(output / "family.csv", float_format="%.17g")
    (output / "selection.json").write_text(json.dumps(inference, indent=2, allow_nan=False) + "\n")
    print(len(eligible), "qualify out of 51.", PICK, "selected.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("extension", "distributions", "rates", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    a = parser.parse_args()
    run((a.extension, a.distributions, a.rates), a.output, a.jobs)
