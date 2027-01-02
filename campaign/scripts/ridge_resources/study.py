"""Resource study. Compare the locked rules and control accounts on identical dates."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay
from ..ridge_global import study as global_study
from ..ridge_transfer import study as transfer
from . import book, check, oil, panel, physical, rule
from .panel import ASSETS, CLOCK, COUNTRY, EXTRA

RESULTS = global_study.RESULTS
BASES = ["reference", "retest", "increment"]
YEARS = (CLOCK[-1] - CLOCK[0]).days / 365.25


def prepare(data):
    p, v, parents, e, _ = data
    sources = {k: parents[k] for k in rule.PARENTS}
    proposals = dict(rule.proposals(p, v, e, sources))
    audit = check.verify(p, v, e, sources, proposals)
    for d in pd.to_datetime(["2017-07-31", "2019-01-04", "2020-03-23", "2023-05-05", "2025-04-30"]):
        previous = {k: t.loc[:d] for k, t in sources.items()}
        for name, t in rule.proposals(
            p.loc[:d], v.loc[:d], {dt: row for dt, row in e.items() if dt <= d}, previous
        ):
            pd.testing.assert_frame_equal(t, proposals[name].loc[:d], atol=1e-12, rtol=0)
    return {
        k: w.reindex(columns=ASSETS, fill_value=0.0) for k, w in parents.items()
    } | proposals, audit


def attribution(p, inputs, filled, r, bps, capital):
    # Holdings in split-adjusted units. Link each fund's contribution net of
    # its own costs to the log growth of the entire cash account.
    delta = filled * inputs[3]
    carried = delta.cumsum(axis=0) - delta
    if carried.min() < 0 or delta.sum(axis=0).any():
        raise ValueError("Unexpected open position or short")
    pnl = carried * (p.diff().loc[CLOCK].to_numpy() + inputs[1])
    pnl -= abs(delta) * p.loc[CLOCK].to_numpy() * (bps / 10000)
    start = capital + np.r_[0, pnl.sum(axis=1).cumsum()[:-1]]
    contributions = pnl / start[:, None]
    np.testing.assert_allclose(contributions.sum(axis=1), r, rtol=0, atol=1e-12)
    scale = np.divide(np.log1p(r), r, out=np.ones_like(r), where=r != 0)
    linked = pd.Series((contributions * scale[:, None]).sum(axis=0) / YEARS, index=p.columns)
    np.testing.assert_allclose(linked.sum(), np.log1p(r).sum() / YEARS, atol=1e-12, rtol=0)
    return linked


def assessment(data):
    prices, volume, _, events, y = data
    inputs = book.prepare(prices, events)
    alternate = physical.Physical(prices, events)
    energy = list(prices) == oil.ALL
    additions = EXTRA + (oil.ENERGY if energy else [])
    extra = [prices.columns.get_loc(s) for s in additions]
    median = (
        (prices[additions] * volume[additions]).rolling(21).median().shift(1).loc[CLOCK].to_numpy()
    )
    prior = prices[additions].shift(1).loc[CLOCK].to_numpy()

    def run(books, case, **opts):
        daily, orders, fills = book.run(inputs, books, **opts)
        net = pd.DataFrame(daily[:, :, 0], columns=list(books), index=CLOCK).rename_axis("date")
        rates = etf.cash_rates(CLOCK, y)
        rows = []
        effects = {}
        for i, (name, t) in enumerate(books.items()):
            independently, sent, executed = alternate.run(
                t, band=0 if name == "reference" else 0.08, **opts
            )
            np.testing.assert_array_equal(orders[:, i], sent)
            np.testing.assert_array_equal(fills[:, i], executed)
            ledger = daily[:, i]
            for cols, tol in (([0, 1, 4], 1e-12), ([2, 3], 1e-6), ([5, 6], 0)):
                np.testing.assert_allclose(
                    ledger[:, cols], independently[:, cols], rtol=0, atol=tol
                )
            r = net[name]
            excess = r - rates
            wealth = (1 + r).cumprod()
            effects[name] = attribution(
                prices, inputs, executed, r.to_numpy(), opts.get("bps", 7), opts.get("capital", 1e5)
            )
            parent = name.split("_")[0]
            diff = effects[name] - effects[parent]
            base = np.exp(effects[parent].sum())
            growth = wealth.iloc[-1] ** (1 / YEARS) - 1
            change = diff * base * (np.expm1(diff.sum()) / diff.sum() if diff.sum() else 1) * 10000
            np.testing.assert_allclose(change.sum(), 10000 * (growth + 1 - base), rtol=0, atol=1e-8)
            part = abs(sent[:, extra]) * inputs[3][:, extra] * prior / median
            rows.append(
                {
                    "name": name,
                    "case": case,
                    "cagr": growth,
                    "drawdown": (1 - wealth / wealth.cummax().clip(lower=1)).max(),
                    "excess_sharpe": etf.sharpe(excess),
                    "zero_sharpe": etf.sharpe(r),
                    "turnover_252": ledger[:, 1].mean() * 252,
                    "costs": ledger[:, 2].sum(),
                    "early": etf.sharpe(excess.loc[:"2021"]),
                    "late": etf.sharpe(excess.loc["2022":]),
                    "orders": int(ledger[:, 5].sum()),
                    "fills": int(ledger[:, 6].sum()),
                    "country_fills": int(np.count_nonzero(executed[:, 5:15])),
                    "slv_fills": int(np.count_nonzero(executed[:, 16])),
                    "gsg_fills": int(np.count_nonzero(executed[:, 17])),
                    "max_participation": part.max(),
                    "min_cash": ledger[:, 3].min(),
                    "max_gross": ledger[:, 4].max(),
                    "daily_error": abs(ledger[:, 0] - independently[:, 0]).max(),
                    "gain_bp": change.sum(),
                    "original_bp": change[etf.TRADED].sum(),
                    "country_bp": change[COUNTRY].sum(),
                    "slv_bp": change.SLV,
                    "gsg_bp": change.GSG,
                }
            )
            if energy:
                for symbol in oil.ENERGY:
                    col = prices.columns.get_loc(symbol)
                    rows[-1][symbol.lower() + "_fills"] = int(np.count_nonzero(executed[:, col]))
                    rows[-1][symbol.lower() + "_bp"] = change[symbol]
        return pd.DataFrame(rows), net

    return run


def decision(grid, net, *, events=False, energy=False):
    from . import spot

    candidates = spot.NAMES if events else rule.NAMES
    universe = BASES + (["metal"] if events else []) + candidates
    if energy:
        if events:
            raise ValueError("Use one study at a time")
        candidates = oil.NAMES
        universe = BASES + ["event"] + oil.SMOOTH + candidates
    if (
        list(net) != universe
        or not net.index.equals(CLOCK)
        or len(grid) != 4 * len(universe)
        or set(grid.name) != set(universe)
        or set(grid.case) != set(replay.SCENARIOS)
        or grid.duplicated(["name", "case"]).any()
        or not np.isfinite(net).all().all()
        or (net <= -1).any().any()
        or not np.isfinite(grid.drop(columns=["name", "case"])).all().all()
    ):
        raise ValueError("Expected the full resource family and both parents")
    g = grid.set_index(["name", "case"])
    checks = {}
    for name in candidates:
        t = g.loc[name]
        main = t.loc["standard"]
        ref = g.loc[("retest", "standard")]
        gates = {}
        for other in dict.fromkeys(["reference", "retest", name.split("_")[0]]):
            match = g.loc[other].loc[t.index]
            gates[other + "_growth"] = (t.cagr > match.cagr).all()
            gates[other + "_sharpe"] = (t.excess_sharpe > match.excess_sharpe).all()
            if other in ("reference", "retest"):
                gates[other + "_drawdown"] = (t.drawdown < match.drawdown).all()
        annual = (np.log1p(net[name]) - np.log1p(net.retest)).groupby(net.index.year).sum()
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
        if energy:
            gates["contribution"] = main.uso_bp + main.ung_bp > 0
            if name.endswith("_rotate"):
                smooth = g.loc[name.split("_")[0] + "_smooth"].loc[t.index]
                gates["smoothing"] = (t.cagr > smooth.cagr).all() and (
                    t.excess_sharpe > smooth.excess_sharpe
                ).all()
        elif not events:
            gates["contribution"] = main.slv_bp + main.gsg_bp + main.country_bp > 0
        checks[name] = {
            "failed": [k for k, ok in gates.items() if not ok],
            "worst": float(t.excess_sharpe.min()),
            "standard": float(main.excess_sharpe),
            "omitted": int(omit.idxmin()),
            "minimum_relative_wealth": float(omit.min()),
        }
    ranked = sorted(checks, key=lambda k: (-checks[k]["worst"], k))
    return {
        "eligible": [k for k in ranked if not checks[k]["failed"]],
        "highest_minimum": ranked[0],
        "highest_standard": min(ranked, key=lambda k: (-checks[k]["standard"], k)),
        "checks": checks,
    }


def run(data, out):
    p, _v, _parents, e, y = data
    books, audit = prepare(data)
    measure = assessment(data)
    rows = []
    for case, opts in replay.SCENARIOS.items():
        table, net = measure(books, case, **opts)
        if case == "standard":
            standard = net
        rows.append(table)
        print("Reconciled", case, flush=True)
    grid = pd.concat(rows, ignore_index=True)
    global_study.controls(books, p, e, y, grid, standard)
    published = pd.read_csv(
        RESULTS / "TRANSFER_increment_daily.csv",
        parse_dates=True,
        index_col="date",
        float_precision="round_trip",
    )
    np.testing.assert_allclose(
        standard.increment.iloc[:-1],
        published.loc[CLOCK[:-1], "difference_42_free"],
        rtol=0,
        atol=1e-12,
    )
    doc = decision(grid, standard)
    out.mkdir(exist_ok=False)
    grid.to_csv(out / "grid.csv", index=False)
    standard.to_csv(out / "all.csv", float_format="%.17g")
    picks = list(
        dict.fromkeys(doc["eligible"][:1] + [doc["highest_minimum"], doc["highest_standard"]])
    )
    print(doc["eligible"], picks, flush=True)
    chosen = {k: books[k] for k in BASES + picks}
    standard[list(chosen)].to_csv(out / "daily.csv", float_format="%.17g")
    pd.concat([measure(chosen, case, **opts)[0] for case, opts in transfer.EXTRA.items()]).to_csv(
        out / "stress.csv", index=False
    )
    doc["audit"] = audit
    doc["intervals"] = {k: transfer.bands(standard, y, k) for k in picks}
    (out / "decision.json").write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core", "cash", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(panel.read(args.core, args.cash), args.out)
