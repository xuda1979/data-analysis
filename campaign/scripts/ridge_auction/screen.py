"""Run the predeclared development comparison. No forward input path."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs
from ..ridge import replay
from ..ridge.screen import bars
from ..ridge_review import replay as registered
from ..ridge_review import rule, search, stats
from . import chronology, gaps, opportunity, retention, substitution

GROUPS = ("area", "disp", "range", "retain", "wait")
CONTROLS = ("reference", "response")
CLOCK = etf_inputs.sessions("2017-01-03", etf.LAST_TEST)


def inputs(root):
    registered.check_code()
    paths = tuple(root / f for f in ("extension.csv", "actions.csv", "rates-tail.csv"))
    p, events, rates, memory = search.inputs(paths)
    if len(p) != 4988 or not p.loc[CLOCK[0] :].index.equals(CLOCK):
        raise ValueError("Unexpected historical sessions")
    return p, events, rates, rule.targets(p, memory), bars(p, root / "session.csv")


def proposals(group, p, w, ohlc):
    return {
        "area": lambda: chronology.family(p, w),
        "disp": lambda: substitution.family(p, w),
        "range": lambda: gaps.family(w, ohlc),
        "retain": lambda: retention.family(w),
        "wait": lambda: opportunity.family(p, w),
    }[group]()


def combine(groups, p, w, ohlc, leaders):
    for group in groups:
        w = dict(proposals(group, p, w, ohlc))[leaders[group]]
    return w


def score(p, e, rates, name, w):
    rows = []
    for case, options in replay.SCENARIOS.items():
        daily, _ = etf.simulate(
            p, w, CLOCK[0], CLOCK[-1], e, band=0 if name == "reference" else 0.08, **options
        )
        m = etf.measures(daily, rates)
        if case == "standard":
            net = daily.ret
        rows.append(summary(name, case, daily.ret, rates, m))
    return rows, net


def summary(name, case, r, rates, m):
    excess = r - etf.cash_rates(CLOCK, rates)
    return {
        "name": name,
        "case": case,
        **{
            k: m[k]
            for k in ("cagr", "drawdown", "excess_sharpe", "zero_sharpe", "costs", "turnover_252")
        },
        "early_sr": etf.sharpe(excess.loc[:"2021"]),
        "late_sr": etf.sharpe(excess.loc["2022":]),
        "pre26_wealth": float((1 + r.loc[:"2025"]).prod()),
    }


def leader(group_table):
    minima = group_table.groupby("name").early_sr.min()
    if len(minima) != 8 or len(group_table) != 32 or not np.isfinite(minima).all():
        raise ValueError("Expected eight rules and four cases")
    return min(minima.index, key=lambda key: (-minima[key], key))


def evaluate(p, e, rates, w, ohlc, measure=score):
    records = []
    paths = {}
    leaders = {}

    def record(name, t):
        x = t.loc["2016-12-29":]
        if (
            name in paths
            or not t.index.equals(p.index)
            or list(t) != list(w)
            or not np.isfinite(x).all().all()
            or x.min().min() < 0
            or x.sum(axis=1).max() > 0.95 + 1e-12
        ):
            raise ValueError(f"Invalid target or duplicate {name}")
        data, net = measure(p, e, rates, name, t)
        records.extend(data)
        paths[name] = net
        print(name, flush=True)

    record("reference", etf.signals(p, baseline=True))
    record("response", w)
    for group in GROUPS:
        for key, target in proposals(group, p, w, ohlc):
            record(key, target)
        leaders[group] = leader(pd.DataFrame(records[-32:]))
    for size in range(2, 6):
        for groups in itertools.combinations(GROUPS, size):
            record("+".join(groups), combine(groups, p, w, ohlc, leaders))
    return pd.DataFrame(records), pd.DataFrame(paths, index=CLOCK).rename_axis("date"), leaders


def rank(table, net, *, count=66):
    cases = set(replay.SCENARIOS)
    if (
        count not in (66, 90)
        or len(table) != 4 * (count + 2)
        or table.name.nunique() != count + 2
        or table.duplicated(["name", "case"]).any()
        or not all(set(x.case) == cases for _, x in table.groupby("name"))
        or not np.isfinite(table.drop(columns=["name", "case"])).all().all()
        or not net.index.equals(CLOCK)
        or list(net) != list(table.name.unique())
        or tuple(net.columns[:2]) != CONTROLS
        or not np.isfinite(net).all().all()
        or (net <= -1).any().any()
    ):
        raise ValueError("Expected all proposals, two controls and all four cases")
    base = table[table.name == "response"].set_index("case")
    results = {}
    for key in net.columns[2:]:
        t = table[table.name == key].set_index("case").loc[base.index]
        diff = np.log1p(net[key]) - np.log1p(net.response)
        annual = diff.groupby(net.index.year).sum()
        without = np.expm1(annual.sum() - annual)
        gates = {
            "cagr": (t.cagr > base.cagr).all(),
            "drawdown": (t.drawdown < base.drawdown).all(),
            "excess_sharpe": (t.excess_sharpe > base.excess_sharpe).all(),
            "late": t.at["standard", "late_sr"] > base.at["standard", "late_sr"],
            "pre26": t.at["standard", "pre26_wealth"] > base.at["standard", "pre26_wealth"],
            "turnover": t.at["standard", "turnover_252"]
            <= 1.1 * base.at["standard", "turnover_252"],
            "every_deletion": without.min() > 0,
        }
        results[key] = {
            "failed": [k for k, passed in gates.items() if not passed],
            "worst_excess_sharpe": float(t.excess_sharpe.min()),
            "weakest_relative_wealth": float(without.min()),
            "omitted_year": int(without.idxmin()),
        }
    order = sorted(results, key=lambda key: (-results[key]["worst_excess_sharpe"], key))
    eligible = [k for k in order if not results[k]["failed"]]
    return {"eligible": eligible, "diagnostic": (eligible or order)[0], "checks": results}


def intervals(net, rates, pick):
    out = []
    for block in (21, 63):
        record = stats.estimates(net.rename(columns={"response": "memory"}), rates, pick, block)
        record["response"] = record.pop("memory")
        record["simultaneous_sharpe_gain_vs_response"] = record.pop(
            "simultaneous_sharpe_gain_vs_memory"
        )
        out.append(record)
    return out


def save(output, table, net, leaders, rates):
    decision = rank(table, net)
    decision["leaders"] = leaders
    table.to_csv(output / "search.csv", index=False)
    net.to_csv(output / "family.csv", float_format="%.17g")
    print(leaders, decision["eligible"], decision["diagnostic"], flush=True)
    decision["intervals"] = intervals(net, rates, decision["diagnostic"])
    (output / "decision.json").write_text(json.dumps(decision, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("inputs", type=Path)
    a.add_argument("output", type=Path)
    args = a.parse_args()
    args.output.mkdir(exist_ok=False)
    data = inputs(args.inputs)
    save(args.output, *evaluate(*data), data[2])
