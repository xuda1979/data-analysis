"""Development data only. Retain every trial, duplicate controls excluded."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs
from ..ridge import model, replay
from ..ridge_memory import replay as registered
from ..ridge_memory import rule as memory
from ..ridge_rotation import rule as rotation
from ..ridge_rotation.screen import simulate
from . import canonical, joint, recover, spill, steady, turn
from .stats import estimates


def choices(p, w):
    for module in (turn, spill, recover, steady, joint):
        yield from module.family(p, w)


def rank(table):
    labels = set(replay.SCENARIOS)
    if (
        len(table) != 50 * len(labels)
        or table.name.nunique() != 50
        or table.duplicated(["name", "case"]).any()
    ):
        raise ValueError("Expected 48 rules, two controls and every execution scenario")
    base = table[table.name == "memory"].set_index("case")
    if set(base.index) != labels or "reference" not in table.name.values:
        raise ValueError("Missing control")
    ranking = {}
    for name, d in table.groupby("name"):
        if set(d.case) != labels:
            raise ValueError("Missing scenario")
        if name in ("reference", "memory"):
            continue
        d = d.set_index("case").loc[base.index]
        if (
            (
                (d.cagr > base.cagr)
                & (d.excess_sharpe > base.excess_sharpe)
                & (d.drawdown < base.drawdown)
            ).all()
            and all(d.at["standard", s] > base.at["standard", s] for s in ("early_sr", "late_sr"))
            and d.at["standard", "turnover_252"] < base.at["standard", "turnover_252"]
        ):
            ranking[name] = float(d.excess_sharpe.min())
    return sorted(ranking, key=lambda k: (-ranking[k], k))


def write(table, net, rates, output):
    eligible = rank(table)
    if (
        not eligible
        or list(net) != list(table.name.unique())
        or not np.isfinite(net).all().all()
        or not net.index.equals(etf_inputs.sessions("2017-01-03", etf.LAST_TEST))
    ):
        raise ValueError("Incomplete search or no eligible candidate")
    pick = eligible[0]
    report = {
        "eligible": eligible,
        "selected": pick,
        "intervals": [estimates(net, rates, pick, n) for n in (21, 63)],
    }
    output.mkdir(parents=True, exist_ok=False)
    table.to_csv(output / "search.csv", index=False, float_format="%.12g")
    net.to_csv(output / "family.csv", float_format="%.17g")
    (output / "selection.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(eligible)


def inputs(paths):
    registered.check_code()
    canonical.check(paths, etf_inputs.CALENDAR[:0])
    p, e, y, _ = etf_inputs.load(*paths, etf_inputs.CALENDAR[:0])
    w = memory.targets(p, rotation.targets(p, model.guard(p, e, model.ridge(p))))
    return p, e, y, w


def run(paths, output):
    p, e, y, w = inputs(paths)
    rows = []
    series = {}
    for name, t in [("reference", etf.signals(p, baseline=True)), ("memory", w), *choices(p, w)]:
        data, r = simulate((name, t, p, e, y))
        excess = r - etf.cash_rates(r.index, y)
        data[0].update(
            early_sr=etf.sharpe(excess.loc[:"2020"]), late_sr=etf.sharpe(excess.loc["2021":])
        )
        rows.extend(data)
        series[name] = r
    write(pd.DataFrame(rows), pd.DataFrame(series), y, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "distributions", "rates", "output"):
        parser.add_argument("--" + flag, required=True, type=Path)
    a = parser.parse_args()
    run((a.extension, a.distributions, a.rates), a.output)
