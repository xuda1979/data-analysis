"""Recheck the descriptive maximum in the original simulator and link its realized P&L."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..champion_reconcile import reconcile
from ..ridge_auction import screen
from ..ridge_rotation import cents
from . import contrast, study

PEAK = "difference_42_free"


def components(p, e, w, clock, opts):
    args = p, w, clock[0], clock[-1], e
    daily, orders = etf.simulate(*args, band=0.08, **opts)
    reconcile(*args, daily, orders, band=0.08, **opts)
    checked = cents.verify_limits(p, w, daily, orders, **opts)
    holdings = daily[etf.TRADED]
    prior = holdings.shift(1, fill_value=0)
    income = holdings * 0.0
    for d, group in e.items():
        for s, _, paid in group:
            income.at[d, s] += paid
    pnl = prior * (p[etf.TRADED].diff().loc[clock] + income)
    friction = abs(holdings - prior) * p.loc[clock, etf.TRADED] * (opts.get("bps", 7) / 1e4)
    pnl["fees"] = -friction.sum(axis=1)
    contributions = pnl.div(daily.nav.shift(1, fill_value=100000.0), axis=0)
    r = daily.ret.to_numpy()
    np.testing.assert_allclose(contributions.sum(axis=1), r, atol=1e-12, rtol=0)
    scale = np.divide(np.log1p(r), r, out=np.ones(len(r)), where=r != 0)
    return daily.ret, contributions.mul(scale, axis=0), int(checked["changed_buy_limits"])


def run(data, grid, output):
    p, e, y, books, _ = data
    table = pd.read_csv(grid / "grid.csv", float_precision="round_trip")
    daily = pd.read_csv(
        grid / "daily.csv", float_precision="round_trip", parse_dates=True, index_col="date"
    )
    rows = []
    clock = screen.CLOCK
    if (
        not daily.index.equals(clock)
        or study.select(
            table,
            pd.read_csv(
                grid / "all.csv", float_precision="round_trip", parse_dates=True, index_col="date"
            ),
            False,
            contrast.increment.NAMES,
        )["highest_standard"]
        != PEAK
    ):
        raise ValueError("Unexpected comparison")
    periods = (clock[-1] - clock[0]).days / 365.25
    for case, opts in study.replay.SCENARIOS.items():
        group = table[table.case == case].set_index("name")
        reports = {}
        for name in ("retest", PEAK):
            r, parts, changed = components(p, e, books[name], clock, opts)
            reports[name] = (parts, changed)
            if case == "standard":
                np.testing.assert_allclose(r, daily[name], atol=1e-12, rtol=0)
            nav = (1 + r).cumprod()
            excess = r - etf.cash_rates(r.index, y)
            observed = [
                nav.iloc[-1] ** (1 / periods) - 1,
                (1 - nav / nav.cummax().clip(lower=1)).max(),
                etf.sharpe(excess),
            ]
            np.testing.assert_allclose(
                observed,
                group.loc[name, ["cagr", "drawdown", "excess_sharpe"]].to_numpy(float),
                atol=1e-11,
                rtol=0,
            )
        total = group.at[PEAK, "cagr"] - group.at["retest", "cagr"]
        diff = reports[PEAK][0] - reports["retest"][0]
        linked = diff * (total * 10000 / diff.to_numpy().sum())
        np.testing.assert_allclose(linked.to_numpy().sum(), total * 10000, rtol=0, atol=1e-8)
        for year, part in linked.groupby(clock.year):
            rows.append(
                {
                    "case": case,
                    "year": year,
                    **part.sum().to_dict(),
                    "net_bp": part.to_numpy().sum(),
                }
            )
        print(
            case,
            "changed limits (Retest, candidate)",
            reports["retest"][1],
            reports[PEAK][1],
            flush=True,
        )
    pd.DataFrame(rows).to_csv(output, index=False, mode="x")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("core", "grid", "output"):
        parser.add_argument(k, type=Path)
    cfg = parser.parse_args()
    run(contrast.build(study.build(cfg.core)), cfg.grid, cfg.output)
