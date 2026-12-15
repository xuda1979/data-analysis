"""Stop_condition #3 deliverable: the measured feasible frontier.

Plan §9 / protocol stop_conditions[3]: "If no portfolio meets the
simultaneous targets without leverage, publish the measured feasible
frontier and retain the constraint."

This script replays every registered development configuration through the
FROZEN runner on the FROZEN panel (no new data, no parameter changes) and
emits one consolidated frontier table with the §1 acceptance gates, so the
frontier the study actually measured is published in one place rather than
scattered across the P3/P4/P5 records.

Pure replay: identical inputs -> identical numbers as the per-phase records.
No candidate claim; every cell is retrospective development diagnostic on
2007-07-26..2026-11-03 (pre-T0 = development history).

Run: .venv/bin/python research/baselines/frontier.py [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines.panel import load_panel
from research.baselines.report import b0_references, path_metrics
from research.baselines.runner import DEFAULT_CONFIGS, RunConfig, run_strategy
from research.controllers.h1_hold import H1Controller
from research.controllers.h2_budget import H2Controller
from research.controllers.h3_risk import H3Controller
from research.controllers import a4_combined

END = "2026-11-03"   # frozen panel edge (P3/P4/P5 records all end here)

# §1 acceptance gates (protocol acceptance_gates)
GATES = {
    "net_nominal_cagr_min": 0.10,
    "excess_sharpe_min": 1.00,
    "maxdd_max": 0.15,
    "annual_half_turn_max": 1.00,
    "roll252_half_turn_max": 1.50,
}


def configs() -> list:
    """(label, RunConfig) for every registered development configuration."""
    out = [
        ("B1", DEFAULT_CONFIGS["B1"]),
        ("B2", DEFAULT_CONFIGS["B2"]),
        ("B3-minvar", DEFAULT_CONFIGS["B3-minvar"]),
        ("B3-ivvol", DEFAULT_CONFIGS["B3-ivvol"]),
        ("B4", RunConfig(strategy="B4", controller=H1Controller("b-cost-band"))),
    ]
    # H1 arms (a)-(d)
    for arm in ("a-monthly", "b-cost-band", "c-error-band", "d-full"):
        out.append((f"A1[{arm}]", RunConfig(strategy="A1", controller=H1Controller(arm))))
    # H2 arms
    for arm in ("uniform", "fixed-bands", "persistence"):
        out.append((f"A2[{arm}]", RunConfig(strategy="A2", controller=H2Controller(arm))))
    # H3 arms
    for arm in ("static", "vol-only", "symmetric", "asymmetric"):
        out.append((f"A3[{arm}]", RunConfig(strategy="A3", controller=H3Controller(arm))))
    # A4 family
    for v in ("A4", "A4-loo-vol", "A4-loo-dd", "A4-loo-monitor"):
        out.append((v, RunConfig(strategy=v, controller=a4_combined.build(v))))
    return out


def gate_status(m: dict) -> dict:
    cagr = m["cagr"]; sh = m["sharpe"]; dd = m["maxdd"]
    ht = m["turnover_annual_half_turn"]; r2 = m["rolling_252_half_turn_max"]
    checks = {
        "cagr>=10%": cagr >= GATES["net_nominal_cagr_min"],
        "sharpe>=1.00": (sh is not None and sh >= GATES["excess_sharpe_min"]),
        "maxdd<=15%": dd <= GATES["maxdd_max"],
        "half_turn<=1.00": ht <= GATES["annual_half_turn_max"],
        "roll252<=1.50": (r2 is not None and r2 <= GATES["roll252_half_turn_max"]),
    }
    checks["ALL_JOINT"] = all(checks.values())
    return checks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=None, help="write full results to this path")
    args = ap.parse_args()

    panel = load_panel(end=END)
    rows = []
    for label, cfg in configs():
        r = run_strategy(panel, cfg)
        m = path_metrics(panel, r["days"], r["ledger"])
        g = gate_status(m)
        rows.append({"label": label, "metrics": m, "gates": g})

    # B0 bookkeeping references (plan §8; no trades, no costs). Reported for
    # context, not gate-scored — they are reference indices, not candidates.
    b0 = b0_references(panel)

    # Frontier ordering for the published table: by Sharpe descending.
    ranked = sorted(rows, key=lambda x: (x["metrics"]["sharpe"] or -9), reverse=True)

    hdr = ("| config | NAV end | net CAGR | Sharpe | MaxDD | ann.ht | r252 | gate2 |")
    sep = ("|---|---|---|---|---|---|---|---|")
    print(hdr); print(sep)
    for x in ranked:
        m = x["metrics"]
        sh = f"{m['sharpe']:.3f}" if m["sharpe"] is not None else "  -  "
        r2 = f"{m['rolling_252_half_turn_max']:.3f}" if m["rolling_252_half_turn_max"] is not None else " - "
        g2 = "PASS" if x["gates"]["ALL_JOINT"] else "fail"
        print(f"| {x['label']:<11} | ${m['nav_end']:>10,.0f} | {m['cagr']*100:5.2f}% | "
              f"{sh} | {m['maxdd']*100:5.2f}% | {m['turnover_annual_half_turn']:.3f} | "
              f"{r2} | {g2} |")

    # B0 bookkeeping references (no trades, no costs; context not candidates)
    print()
    print("| B0 reference | net CAGR | Sharpe | MaxDD |")
    print("|---|---|---|---|")
    for name, bm in b0.items():
        sh = f"{bm['sharpe']:.3f}" if bm["sharpe"] is not None else "  -  "
        print(f"| {name:<9} | {bm['cagr']*100:5.2f}% | {sh} | {bm['maxdd']*100:5.2f}% |")

    passing = [x["label"] for x in rows if x["gates"]["ALL_JOINT"]]
    print()
    print(f"configs replayed: {len(rows)}; passing ALL §1 gates jointly: "
          f"{len(passing)} ({', '.join(passing) if passing else 'NONE'})")
    if not passing:
        best = ranked[0]
        print(f"frontier (no joint pass): best Sharpe = {best['label']} "
              f"({best['metrics']['sharpe']:.3f}), does not meet the "
              f"simultaneous §1 targets — constraint retained per stop_condition #3.")

    if args.json:
        Path(args.json).write_text(json.dumps(
            {"end": END, "gates": GATES, "b0_references": b0,
             "configs": [{**x} for x in rows]}, indent=1, sort_keys=True))
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
