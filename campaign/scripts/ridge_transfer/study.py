"""Reproduce the two independent development windows with the locked inputs."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay
from ..ridge_auction import screen
from ..ridge_global import panel
from ..ridge_retest import engine
from ..ridge_retest import replay as lock
from ..ridge_rotation import intervals
from . import book, check_volume, ledger, model, verify, volume

RESULTS = etf.ROOT / "campaign" / "results"
CONTROLS = ["reference", "retest"]
EXTRA = {
    "small": {"capital": 1e4},
    "large": {"capital": 1e6},
    "triple": {"bps": 21},
    "lag3": {"lag": 3},
    "extreme": {"bps": 21, "lag": 3},
}


def build(core, cash=None):
    lock.check_code()
    if cash is None:
        p, e, y, _, bars = screen.inputs(core)
        (ref, _, base), _ = engine.weights(p, e, bars)
        trials = dict(model.proposals(p, e, base))
        audit = verify.verify(p, e, base, trials)
        from .check_features import verify as check_data

        audit["observations"] = check_data(p, e, base)

        def subset(d):
            return model.proposals(p.loc[:d], {s: a for s, a in e.items() if s <= d}, base.loc[:d])

        books = {
            "reference": ref,
            "retest": base,
            **trials,
            "partial": base,
            "defer": base,
            "joint": base,
        }
    else:
        p, v, base, ref, events, y = panel.read(core, cash)
        trials = dict(volume.proposals(p, v, base, events))
        audit = check_volume.verify(p, v, base, events, trials)

        def subset(d):
            return volume.proposals(
                p.loc[:d], v.loc[:d], base.loc[:d], {s: a for s, a in events.items() if s <= d}
            )

        e = {s: [a for a in group if a[0] in etf.TRADED] for s, group in events.items()}
        books = {"reference": ref, "retest": base, **trials}
    for date in pd.to_datetime(["2019-01-04", "2020-03-23", "2023-05-05", "2024-12-17"]):
        for name, t in subset(date):
            pd.testing.assert_frame_equal(t, trials[name].loc[:date], rtol=0, atol=1e-12)
    return p, e, y, books, audit


def simulator(p, e, y, clock):
    primary = book.Accounts(p, e, clock)
    audit = ledger.Ledger(p, e, clock)
    rates = etf.cash_rates(clock, y)

    def run(books, case, **opts):
        data, sent, filled, blocked, delays = primary.run(books, **opts)
        net = pd.DataFrame(data[:, :, 0], index=clock, columns=list(books)).rename_axis("date")
        rows = []
        for j, (name, w) in enumerate(books.items()):
            check, requests, executed = audit.run(w, **book.settings(name), **opts)
            np.testing.assert_array_equal(requests, sent[:, j])
            np.testing.assert_array_equal(executed, filled[:, j])
            daily = data[:, j, :]
            for cols, tol in [([0, 1, 4], 1e-12), ([2, 3], 1e-6), ([5, 6], 0)]:
                np.testing.assert_allclose(check[:, cols], daily[:, cols], rtol=0, atol=tol)
            r = net[name]
            nav = (1 + r).cumprod()
            excess = r - rates
            row = {
                "name": name,
                "case": case,
                "cagr": nav.iloc[-1] ** (365.25 / (clock[-1] - clock[0]).days) - 1,
                "drawdown": (1 - nav / nav.cummax().clip(lower=1)).max(),
                "excess_sharpe": etf.sharpe(excess),
                "zero_sharpe": etf.sharpe(r),
                "early": etf.sharpe(excess.loc[:"2021"]),
                "late": etf.sharpe(excess.loc["2022":]),
                "turnover_252": daily[:, 1].mean() * 252,
                "costs": daily[:, 2].sum(),
                "mean_unsettled": blocked[j],
                "deferred_days": int(delays[j]),
                "orders": int(daily[:, 5].sum()),
                "fills": int(daily[:, 6].sum()),
                "min_cash": daily[:, 3].min(),
                "max_gross": daily[:, 4].max(),
                "daily_error": abs(daily[:, 0] - check[:, 0]).max(),
            }
            rows.append(row)
        return pd.DataFrame(rows), net

    return run


def select(grid, net, short, additional=None):
    from . import increment, stability, tail

    allowed = panel.CLOCK if short else screen.CLOCK
    if additional is not None and (
        short or additional not in (increment.NAMES, stability.NAMES, tail.NAMES)
    ):
        raise ValueError("Unregistered family")
    if additional == increment.NAMES:
        prior = pd.read_csv(RESULTS / "TRANSFER_full_grid.csv", float_precision="round_trip")
        state = prior[prior.case == "standard"].set_index("name")
    if additional is not None:
        candidates = additional
        names = CONTROLS + additional
    elif short:
        names = CONTROLS + [
            f"{f}_{n}_{l}_{s}"
            for n in (63, 126)
            for f in ("volume", "price", "placebo")
            for l in (5, 21)
            for s in ("stress", "both")
        ]
        candidates = [n for n in names if n.startswith("volume_")]
    else:
        candidates = [
            f"{f}_{h}_{m}"
            for h in (10, 42)
            for f in ("price", "state", "flow")
            for m in model.MODES
        ] + ["joint"]
        names = CONTROLS + candidates + ["partial", "defer"]
    if (
        not net.index.equals(allowed)
        or list(net)[:2] != CONTROLS
        or set(net) != set(names)
        or len(net.columns) != len(names)
        or set(grid.name) != set(names)
        or len(grid) != 4 * len(names)
        or grid.duplicated(["name", "case"]).any()
        or set(grid.case) != set(replay.SCENARIOS)
        or not np.isfinite(net).all().all()
        or (net <= -1).any().any()
        or not np.isfinite(grid.drop(columns=["name", "case"])).all().all()
    ):
        raise ValueError("Require the entire locked panel, grid and both controls")
    g = grid.set_index(["name", "case"])
    info = {}
    for name in candidates:
        frame = g.loc[name]
        std = frame.loc["standard"]
        parent = g.loc[("retest", "standard")]
        yearly = (np.log1p(net[name]) - np.log1p(net.retest)).groupby(net.index.year).sum()
        omit = np.expm1(yearly.sum() - yearly)
        tests = {}
        for comp in CONTROLS:
            other = g.loc[comp].loc[frame.index]
            tests[comp + "_growth"] = (frame.cagr > other.cagr).all()
            tests[comp + "_drawdown"] = (frame.drawdown < other.drawdown).all()
            tests[comp + "_sharpe"] = (frame.excess_sharpe > other.excess_sharpe).all()
        tests.update(
            material_sr=std.excess_sharpe - parent.excess_sharpe >= 0.05,
            material_return_or_risk=max(std.cagr - parent.cagr, parent.drawdown - std.drawdown)
            >= 0.005,
            early=std.early > parent.early,
            late=std.late > parent.late,
            turnover=std.turnover_252 <= parent.turnover_252 * 1.10,
            deletion=omit.min() > 0,
        )
        if short:
            for other in ("price", "placebo"):
                control = g.loc[(name.replace("volume", other), "standard")]
                tests[other] = std.cagr > control.cagr and std.excess_sharpe > control.excess_sharpe
        if additional == increment.NAMES:
            horizon = name.split("_")[1]
            tests["parent"] = (
                std.excess_sharpe > state.at[f"state_{horizon}_liquid", "excess_sharpe"]
            )
        info[name] = {
            "failed": [k for k, v in tests.items() if not v],
            "worst": float(frame.excess_sharpe.min()),
            "standard": float(std.excess_sharpe),
            "minimum_relative_wealth": float(omit.min()),
            "omitted": int(omit.idxmin()),
        }
    rank = sorted(info, key=lambda k: (-info[k]["worst"], k))
    return {
        "eligible": [k for k in rank if not info[k]["failed"]],
        "diagnostic": rank[0],
        "highest_standard": min(rank, key=lambda k: (-info[k]["standard"], k)),
        "checks": info,
    }


def bands(net, y, key):
    x = net.rename(columns={"retest": "guard"})
    ties = [k for k in x.columns[2:] if x[k].equals(x.guard)]
    if key in ties:
        raise ValueError("Identical path selected")
    out = []
    for size in (21, 63):
        stats = intervals.estimates(x.drop(columns=ties), y, key, size)
        stats["family_size"] += len(ties)
        stats["ties"] = ties
        stats["retest"] = stats.pop("guard")
        stats["simultaneous_gain"] = stats.pop("simultaneous_sharpe_gain_vs_guard")
        out.append(stats)
    return out


def run(data, out, short=False, prior=None, additional=None):
    p, e, y, books, audit = data
    clock = panel.CLOCK if short else screen.CLOCK
    evaluate = simulator(p, e, y, clock)
    print("Verified signals", len(books), flush=True)
    rows = []
    for case, opts in replay.SCENARIOS.items():
        table, net = evaluate(books, case, **opts)
        if case == "standard":
            standard = net
            name = "GLOBAL" if short else "RETEST"
            orig = pd.read_csv(
                RESULTS / (name + "_development.csv"),
                index_col="date",
                parse_dates=True,
                float_precision="round_trip",
            ).rename(columns={"auction_open_42_rotation": "retest"})
            if not orig.index.equals(clock):
                raise ValueError("Unmatched control observations")
            np.testing.assert_allclose(standard[CONTROLS], orig[CONTROLS], rtol=0, atol=1e-12)
        print("Reconciled", case, flush=True)
        rows.append(table)
    grid = pd.concat(rows, ignore_index=True)
    result = select(grid, standard, short, additional)
    print(
        "Decision", result["eligible"], result["diagnostic"], result["highest_standard"], flush=True
    )
    out.mkdir(parents=True, exist_ok=False)
    selected = list(
        dict.fromkeys(result["eligible"][:1] + [result["diagnostic"], result["highest_standard"]])
    )
    if not short:
        # Also disclose the growth maximum to show its risk and cost.
        sub = grid[grid.case == "standard"].set_index("name").loc[list(result["checks"])]
        peak = sub.cagr.idxmax()
        result["highest_growth"] = peak
        if peak not in selected:
            selected.append(peak)
    grid.to_csv(out / "grid.csv", index=False)
    standard.to_csv(out / "all.csv", float_format="%.17g")
    chosen = {k: books[k] for k in CONTROLS + selected}
    standard[list(chosen)].to_csv(out / "daily.csv", float_format="%.17g")
    extra = []
    for case, options in EXTRA.items():
        extra.append(evaluate(chosen, case, **options)[0])
    pd.concat(extra).to_csv(out / "stress.csv", index=False)
    result["signal_audit"] = audit
    result["intervals"] = {k: bands(standard, y, k) for k in selected}
    if prior is not None:
        pd.testing.assert_frame_equal(
            prior[CONTROLS], standard[CONTROLS], check_exact=True, check_freq=False
        )
        union = pd.concat([prior, standard.drop(columns=CONTROLS)], axis=1, verify_integrity=True)
        result["union"] = {k: bands(union, y, k) for k in selected}
    (out / "decision.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--international", type=Path)
    args = parser.parse_args()
    run(build(args.core, args.international), args.out, args.international is not None)
