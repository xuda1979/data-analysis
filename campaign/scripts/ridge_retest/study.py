"""Development comparison for price levels that survive two closing auctions."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge_auction import followup, screen
from . import rule

CONTROLS = ("reference", "response", rule.PARENT)
RESULTS = etf.ROOT / "campaign" / "results"


def run(data, measure=screen.score):
    p, e, y, w, bars = data
    records = []
    paths = {}

    def add(name, t):
        x = t.loc["2016-12-29":]
        if (
            name in paths
            or list(w) != list(t)
            or not p.index.equals(t.index)
            or not np.isfinite(x).all().all()
            or x.min().min() < 0
            or x.sum(axis=1).max() > 0.95 + 1e-12
        ):
            raise ValueError("Invalid weights or duplicate trial")
        rows, paths[name] = measure(p, e, y, name, t)
        records.extend(rows)
        print(name, flush=True)

    add("reference", etf.signals(p, baseline=True))
    add("response", w)
    add(rule.PARENT, rule.auction(p, w, bars))
    for name, t in rule.proposals(p, w, bars):
        add(name, t)
    return pd.DataFrame(records), pd.DataFrame(paths).rename_axis("date")


def rank(table, net):
    if (
        len(table) != 140
        or table.name.nunique() != 35
        or tuple(net.columns[:3]) != CONTROLS
        or list(net) != list(table.name.unique())
        or table.duplicated(["name", "case"]).any()
        or not all(set(g.case) == set(screen.replay.SCENARIOS) for _, g in table.groupby("name"))
        or not net.index.equals(screen.CLOCK)
        or not np.isfinite(net).all().all()
        or (net <= -1).any().any()
        or not np.isfinite(table.drop(columns=["name", "case"])).all().all()
    ):
        raise ValueError("Expected all 32 proposals, three controls, and all dates and settings")
    controls = table.set_index(["name", "case"])
    base = controls.loc["response"]
    peak = controls.loc[(rule.PARENT, "standard"), "excess_sharpe"]
    checks = {}
    for name in net.columns[3:]:
        t = controls.loc[name].loc[base.index]
        std = t.loc["standard"]
        ref = base.loc["standard"]
        yearly = (np.log1p(net[name]) - np.log1p(net.response)).groupby(net.index.year).sum()
        deleted = np.expm1(yearly.sum() - yearly)
        gates = {
            "cagr": (t.cagr > base.cagr).all(),
            "drawdown": (t.drawdown < base.drawdown).all(),
            "sharpe": (t.excess_sharpe > base.excess_sharpe).all(),
            "prior_peak": std.excess_sharpe > peak,
            "late": std.late_sr > ref.late_sr,
            "pre26": std.pre26_wealth > ref.pre26_wealth,
            "turnover": std.turnover_252 <= ref.turnover_252,
            "deletion": deleted.min() > 0,
        }
        checks[name] = {
            "failed": [k for k, v in gates.items() if not v],
            "minimum_sharpe": float(t.excess_sharpe.min()),
            "standard_sharpe": float(std.excess_sharpe),
            "minimum_relative_wealth": float(deleted.min()),
            "omitted": int(deleted.idxmin()),
        }
    order = sorted(checks, key=lambda k: (-checks[k]["minimum_sharpe"], k))
    eligible = [k for k in order if not checks[k]["failed"]]
    return {
        "eligible": eligible,
        "diagnostic": (eligible or order)[0],
        "highest_standard": min(checks, key=lambda k: (-checks[k]["standard_sharpe"], k)),
        "checks": checks,
    }


def union(prior, net):
    table, earlier, doc = followup.load(prior)
    committed = json.loads((RESULTS / "AUCTION_selection.json").read_text())
    original = pd.read_csv(RESULTS / "AUCTION_search.csv", float_precision="round_trip")
    pd.testing.assert_frame_equal(table, original, rtol=1e-11, atol=1e-11)
    verified = screen.rank(table, earlier, count=90)
    if (
        doc["diagnostic"] != committed["diagnostic"]
        or doc["leaders"] != committed["leaders"]
        or verified["eligible"]
        or any(
            verified["checks"][n]["failed"] != committed["checks"][n]["failed"]
            for n in verified["checks"]
        )
    ):
        raise ValueError("Prior trial set changed")
    pd.testing.assert_frame_equal(net[list(CONTROLS)], earlier[list(CONTROLS)], rtol=0, atol=1e-12)
    # Compare every standard Sharpe too, before resampling the paired daily returns.
    excess = earlier.sub(etf.cash_rates(earlier.index), axis=0)
    expected = original[original.case == "standard"].set_index("name").loc[earlier.columns]
    np.testing.assert_allclose(excess.apply(etf.sharpe), expected.excess_sharpe, rtol=0, atol=1e-11)
    return pd.concat([earlier, net.iloc[:, 3:]], axis=1, verify_integrity=True)


def write(table, net, output, prior, rates):
    decision = rank(table, net)
    full = union(prior, net)
    print(decision["eligible"], decision["diagnostic"], decision["highest_standard"], flush=True)
    output.mkdir(exist_ok=False)
    table.to_csv(output / "search.csv", index=False)
    net.to_csv(output / "daily.csv", float_format="%.17g")
    decision["intervals"] = {}
    for name in dict.fromkeys([decision["diagnostic"], decision["highest_standard"]]):
        decision["intervals"][name] = {
            "current": screen.intervals(net.drop(columns=rule.PARENT), rates, name),
            "combined": screen.intervals(full, rates, name),
        }
    (output / "selection.json").write_text(json.dumps(decision, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    for flag in ("inputs", "prior", "output"):
        a.add_argument(flag, type=Path)
    args = a.parse_args()
    data = screen.inputs(args.inputs)
    write(*run(data), args.output, args.prior, data[2])
