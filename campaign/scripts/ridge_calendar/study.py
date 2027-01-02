"""Development-only duration experiment. Run with the pinned private folder."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..champion_reconcile import reconcile
from ..ridge_auction import screen
from ..ridge_retest import engine
from ..ridge_rotation import cents


def overlay(base, first):
    out = base.copy()
    active = (base.index.day >= first) & (base.index.day <= first + 6)
    extra = (0.95 - base.sum(axis=1)).clip(lower=0, upper=0.10)
    out.loc[active, "TLT"] += extra[active]
    # Reconstruct from individual signal dates, without using any next date.
    for (d, row), target in zip(
        base.loc["2016-12-29":].iterrows(), out.loc["2016-12-29":].values, strict=True
    ):
        expected = row.to_dict()
        if d.day in range(first, first + 7):
            expected["TLT"] += min(0.10, max(0, 0.95 - sum(expected.values())))
        np.testing.assert_allclose(target, list(expected.values()), atol=1e-14, rtol=0)
        if target.min() < 0 or target.sum() > 0.95 + 1e-12:
            raise ValueError("Invalid exposure")
    return out


def intervals(net, rates):
    x = (
        net[["duration", "retest"]].values
        - np.asarray(etf.cash_rates(net.index, rates))[:, None]
    )
    rng = np.random.default_rng(20270102)
    n = len(x)
    answer = {}
    for block in (21, 63):
        draws = []
        for _ in range(100):
            starts = rng.integers(n, size=(50, (n + block - 1) // block, 1))
            ix = (starts + np.arange(block)).reshape(50, -1)[:, :n] % n
            a = x[ix]
            sr = np.sqrt(252) * a.mean(axis=1) / a.std(axis=1, ddof=1)
            draws.extend(sr[:, 0] - sr[:, 1])
        answer[str(block)] = np.quantile(draws, [0.025, 0.975]).tolist()
    return answer


def run(root, out):
    p, events, rates, _, bars = screen.inputs(root)
    (ref, _, base), _ = engine.weights(p, events, bars)
    clock = screen.CLOCK
    cash = pd.Series(0.0, index=clock)
    for d, actions in events.items():
        if d in clock:
            cash[d] = sum(v for s, _, v in actions if s == "TLT")
    net = pd.DataFrame(index=clock)
    records = []
    books = {
        "reference": ref,
        "retest": base,
        "duration": overlay(base, 21),
        "placebo": overlay(base, 7),
    }
    for name, w in books.items():
        for case, settings in screen.replay.SCENARIOS.items():
            args = p, w, clock[0], clock[-1], events
            opts = dict(band=0 if name == "reference" else 0.08, **settings)
            d, orders = etf.simulate(*args, **opts)
            audit = reconcile(*args, d, orders, **opts)
            exact = cents.verify_limits(p, w, d, orders, **opts)
            fees = orders.loc[orders.instrument == "TLT"].groupby("date").cost.sum()
            pnl = d.TLT.shift(1, fill_value=0) * (p.TLT.diff().loc[clock] + cash)
            tlt = (pnl - fees.reindex(clock, fill_value=0)).sum()
            m = etf.measures(d, rates)
            row = screen.summary(name, case, d.ret, rates, m)
            row.update(
                audit,
                changed_limits=exact["changed_buy_limits"],
                tlt_usd=tlt,
                other_usd=d.nav.iloc[-1] - 100000 - tlt,
            )
            records.append(row)
            if case == "standard":
                net[name] = d.ret
            print(name, case, flush=True)
    prior = pd.read_csv(
        etf.ROOT / "campaign/results/RETEST_development.csv",
        float_precision="round_trip",
        index_col="date",
        parse_dates=True,
    )
    np.testing.assert_array_equal(
        net[["reference", "retest"]].values,
        prior[["reference", "auction_open_42_rotation"]].values,
    )
    table = pd.DataFrame(records).set_index(["name", "case"])
    a, b = table.loc["duration"], table.loc["retest"]
    checks = {}
    for label in ("reference", "retest"):
        for k in ("cagr", "drawdown", "excess_sharpe"):
            sign = -1 if k == "drawdown" else 1
            checks[label + "_" + k] = bool(
                ((a[k] - table.loc[label][k]) * sign > 0).all()
            )
    u, v = a.loc["standard"], b.loc["standard"]
    checks.update(
        placebo=bool(
            u.excess_sharpe > table.loc[("placebo", "standard"), "excess_sharpe"]
        ),
        gain=bool(u.excess_sharpe - v.excess_sharpe >= 0.03),
        early=bool(u.early_sr > v.early_sr),
        late=bool(u.late_sr > v.late_sr),
        turnover=bool(u.turnover_252 <= 1.1 * v.turnover_252),
    )
    decision = {
        "checks": checks,
        "qualified": all(checks.values()),
        "paired95": intervals(net, rates),
    }
    out.mkdir(exist_ok=False)
    table.to_csv(out / "CALENDAR_comparison.csv", float_format="%.17g")
    (out / "CALENDAR_decision.json").write_text(json.dumps(decision, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.root, args.output)
