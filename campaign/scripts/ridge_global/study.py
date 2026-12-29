"""Rebuild all global trials. Inputs and signal selection are limited to development."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay as ridge
from ..ridge_retest.audit import PICK
from ..ridge_rotation import intervals
from . import book, independent, panel, physical, rule
from .panel import ASSETS, CLOCK

RESULTS = etf.ROOT / "campaign" / "results"
CONTROLS = ["reference", "retest"]
DIAGNOSTICS = ["duration_42", "duration_126", "equal", "momentum"]
FIELDS = ["cagr", "drawdown", "excess_sharpe", "zero_sharpe", "turnover_252", "costs"]


def generate(p, volume, base, ref):
    books = {
        k: t.reindex(columns=ASSETS, fill_value=0.0)
        for k, t in zip(CONTROLS, [ref, base], strict=True)
    }
    proposals = dict(rule.proposals(p, volume, base))
    if len(proposals) != 32:
        raise ValueError("Missing candidates")
    trials = {**proposals, **dict(rule.diagnostics(p, base))}
    audit = independent.verify(p, volume, base, trials)
    for d in ("2018-09-04", "2020-03-16", "2023-05-05", "2025-06-30"):
        cut = dict(rule.proposals(p.loc[:d], volume.loc[:d], base.loc[:d]))
        for k, w in proposals.items():
            pd.testing.assert_frame_equal(w.loc[:d], cut[k], check_exact=True)
    return {**books, **trials}, audit


def assess(prices, events, y, volume):
    inputs = book.prepare(prices, events)
    shadow = physical.Physical(prices, events)
    actions = volume * prices[rule.COUNTRY]
    adv = actions.rolling(21).median().shift(1).loc[CLOCK].to_numpy()
    prev = prices[rule.COUNTRY].shift(1).loc[CLOCK].to_numpy()

    def run(books, case, **options):
        d, sent, filled, changed, international, largest = book.run(inputs, books, **options)
        net = pd.DataFrame(d[:, :, 0], index=CLOCK, columns=list(books)).rename_axis("date")
        excess = net.sub(etf.cash_rates(CLOCK, y), axis=0)
        rows = []
        for i, (name, t) in enumerate(books.items()):
            ledger, s, f = shadow.run(t, band=0 if name == "reference" else 0.08, **options)
            np.testing.assert_array_equal(s, sent[:, i])
            np.testing.assert_array_equal(f, filled[:, i])
            actual = d[:, i, :]
            np.testing.assert_allclose(
                ledger[:, [0, 1, 4]], actual[:, [0, 1, 4]], atol=1e-12, rtol=0
            )
            np.testing.assert_allclose(ledger[:, [2, 3]], actual[:, [2, 3]], atol=1e-6, rtol=0)
            np.testing.assert_array_equal(ledger[:, 5:], actual[:, 5:])
            r = actual[:, 0]
            nav = np.cumprod(1 + r)
            drawdown = 1 - nav / np.maximum(1, np.maximum.accumulate(nav))
            # A liquidity diagnostic using only prior published daily volume.
            participation = (abs(s[:, 5:-1]) * prev / adv).max()
            rows.append(
                {
                    "name": name,
                    "case": case,
                    "cagr": float(nav[-1] ** (365.25 / (CLOCK[-1] - CLOCK[0]).days) - 1),
                    "drawdown": float(drawdown.max()),
                    "excess_sharpe": etf.sharpe(excess[name]),
                    "zero_sharpe": etf.sharpe(net[name]),
                    "turnover_252": actual[:, 1].mean() * 252,
                    "costs": actual[:, 2].sum(),
                    "early": etf.sharpe(excess.loc[:"2021", name]),
                    "late": etf.sharpe(excess.loc["2022":, name]),
                    "mean_country": international[:, i].mean(),
                    "max_country": international[:, i].max(),
                    "peak_order_usd": largest[i],
                    "max_order_fraction": participation,
                    "orders": int(actual[:, 5].sum()),
                    "fills": int(actual[:, 6].sum()),
                    "changed_limits": int(changed[i]),
                    "foreign_fills": int(np.count_nonzero(f[:, 5:-1])),
                    "markets": int(np.count_nonzero((f[:, 5:-1] != 0).any(axis=0))),
                    "min_cash": actual[:, 3].min(),
                    "max_gross": actual[:, 4].max(),
                    "daily_error": abs(ledger[:, 0] - r).max(),
                }
            )
        return pd.DataFrame(rows), net

    return run


def controls(books, p, e, y, table, standard):
    old = pd.read_csv(
        RESULTS / "RETEST_development.csv",
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    )
    legacy = {d: [row for row in rows if row[0] in etf.TRADED] for d, rows in e.items()}
    for name, column in zip(CONTROLS, ["reference", PICK], strict=True):
        # The original simulator requires a year of aligned warmup targets.
        # Reindex only the unused warmup. It is never read for trade decisions.
        target = books[name][etf.TRADED].reindex(p.index)
        for case, options in ridge.SCENARIOS.items():
            daily, _ = etf.simulate(
                p,
                target,
                CLOCK[0],
                CLOCK[-1],
                legacy,
                band=0 if name == "reference" else 0.08,
                **options,
            )
            expected = etf.measures(daily, y)
            row = table.set_index(["name", "case"]).loc[(name, case)]
            for k in FIELDS:
                np.testing.assert_allclose(
                    row[k], expected[k], rtol=0, atol=1e-8 if k == "costs" else 1e-11
                )
            if case == "standard":
                np.testing.assert_allclose(standard[name], daily.ret, atol=1e-12, rtol=0)
                np.testing.assert_array_equal(old.loc[CLOCK[:-1], column], daily.ret.iloc[:-1])


def rank(table, net):
    if (
        len(table) != 152
        or not net.index.equals(CLOCK)
        or list(net)[:2] != CONTROLS
        or list(net)[-4:] != DIAGNOSTICS
        or len(net.columns) != 38
        or not net.columns.is_unique
        or list(table.name.unique()) != list(net)
        or table.duplicated(["name", "case"]).any()
        or set(table.case) != set(ridge.SCENARIOS)
        or not np.isfinite(table.drop(columns=["name", "case"])).all().all()
        or not np.isfinite(net).all().all()
        or (net <= -1).any().any()
    ):
        raise ValueError("Expected all 38 portfolios, 4 settings and 2427 sessions")
    grid = table.set_index(["name", "case"])
    stats = {}
    for name in net.columns[2:-4]:
        t = grid.loc[name]
        std = t.loc["standard"]
        base = grid.loc[("retest", "standard")]
        annual = (np.log1p(net[name]) - np.log1p(net.retest)).groupby(net.index.year).sum()
        without = np.expm1(annual.sum() - annual)
        gates = {}
        for c in CONTROLS:
            other = grid.loc[c].loc[t.index]
            gates[c + "_growth"] = (t.cagr > other.cagr).all()
            gates[c + "_risk"] = (t.drawdown < other.drawdown).all()
            gates[c + "_sharpe"] = (t.excess_sharpe > other.excess_sharpe).all()
        gates.update(
            material=std.excess_sharpe >= base.excess_sharpe + 0.03,
            early=std.early > base.early,
            late=std.late > base.late,
            turnover=std.turnover_252 <= base.turnover_252 * 1.1,
            deletion=without.min() > 0,
        )
        stats[name] = {
            "failed": [k for k, v in gates.items() if not v],
            "worst_sharpe": float(t.excess_sharpe.min()),
            "standard_sharpe": float(std.excess_sharpe),
            "minimum_relative_wealth": float(without.min()),
            "omitted": int(without.idxmin()),
        }
    order = sorted(stats, key=lambda k: (-stats[k]["worst_sharpe"], k))
    eligible = [k for k in order if not stats[k]["failed"]]
    peak = min(order, key=lambda k: (-stats[k]["standard_sharpe"], k))
    return {
        "eligible": eligible,
        "diagnostic": (eligible or order)[0],
        "highest_standard": peak,
        "checks": stats,
    }


def uncertainty(net, y, pick):
    family = net.drop(columns=DIAGNOSTICS).rename(columns={"retest": "guard"})
    # An unchanged portfolio has an identically zero gain on every draw.
    # Its contribution to the simultaneous maximum is zero. Do not divide
    # by its zero bootstrap standard deviation. Keep it in the trial count.
    identical = [key for key in family.columns[2:] if family[key].equals(family.guard)]
    if pick in identical:
        raise ValueError("Reported portfolio never diverges from Retest")
    active = family.drop(columns=identical)
    out = []
    for b in (21, 63):
        info = intervals.estimates(active, y, pick, b)
        if identical:
            info["identical_to_retest"] = identical
            info["family_size"] += len(identical)
        info["retest"] = info.pop("guard")
        info["simultaneous_gain_vs_retest"] = info.pop("simultaneous_sharpe_gain_vs_guard")
        out.append(info)
    return out


def run(data, out):
    p, v, base, ref, e, y = data
    books, check = generate(p, v, base, ref)
    measure = assess(p[ASSETS], e, y, v)
    print("Verified targets", check, flush=True)
    rows = []
    for case, options in ridge.SCENARIOS.items():
        t, net = measure(books, case, **options)
        if case == "standard":
            standard = net
        rows.append(t)
        print("Reconciled", case, flush=True)
    table = pd.concat(rows, ignore_index=True)
    controls(books, p, e, y, table, standard)
    selection = rank(table, standard)
    selected = list(dict.fromkeys([selection["diagnostic"], selection["highest_standard"]]))
    print("Eligible", selection["eligible"], "Diagnostics", selected, flush=True)
    chosen = {k: books[k] for k in CONTROLS + selected}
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
        reduced = dict(rule.proposals(p, v, base, omit=region))
        extra.append(measure({k: reduced[k] for k in selected}, "omit_" + region)[0])
    selection["signal_audit"] = check
    selection["intervals"] = {k: uncertainty(standard, y, k) for k in selected}
    out.mkdir(parents=True, exist_ok=False)
    table.to_csv(out / "search.csv", index=False)
    standard.to_csv(out / "all.csv", float_format="%.17g")
    standard[list(chosen)].to_csv(out / "development.csv", float_format="%.17g")
    pd.concat(extra).to_csv(out / "stress.csv", index=False)
    (out / "decision.json").write_text(json.dumps(selection, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "cash", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(panel.read(args.inputs, args.cash), args.output)
