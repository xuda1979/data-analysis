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
from research.baselines.report import (b0_references, matched_static_cash_blend,
                                       path_metrics, real_cagr_report)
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

# §8 admission gate 2 (historical research candidate), measured against the
# selected B4/simple control: "development results show >=0.15 Sharpe
# improvement over the selected B4/simple control, <=0.5 percentage point CAGR
# sacrifice and <=1 percentage point drawdown deterioration, or a separately
# preregistered Pareto-improvement claim."
GATE2_PROMOTION = {
    "sharpe_improvement_min": 0.15,   # dSharpe >= +0.15
    "cagr_sacrifice_max_pp": 0.5,     # dCAGR >= -0.5pp
    "maxdd_deterioration_max_pp": 1.0,  # dMaxDD <= +1.0pp (worse drawdown)
    "control": "B4",
}


def promotion_vs_control(m: dict, control: dict) -> dict:
    """§8 gate-2 promotion status of a config relative to the B4 control.

    Returns the deltas and a boolean per criterion plus the joint 'promotable'
    flag (all three must hold). This is a *reporting* comparison: a config can
    be promotable-vs-B4 yet still fail the §1 gates; the two are separate
    admission stages and the frontier keeps both visible."""
    d_sharpe = (m["sharpe"] - control["sharpe"]) \
        if (m["sharpe"] is not None and control["sharpe"] is not None) else None
    d_cagr_pp = (m["cagr"] - control["cagr"]) * 100.0
    d_dd_pp = (m["maxdd"] - control["maxdd"]) * 100.0  # + = worse drawdown
    checks = {
        "sharpe>=+0.15": d_sharpe is not None
        and d_sharpe >= GATE2_PROMOTION["sharpe_improvement_min"],
        "cagr_sacrifice<=0.5pp": d_cagr_pp
        >= -GATE2_PROMOTION["cagr_sacrifice_max_pp"],
        "maxdd_deterioration<=1pp": d_dd_pp
        <= GATE2_PROMOTION["maxdd_deterioration_max_pp"],
    }
    checks["PROMOTABLE"] = all(checks.values())
    return {"d_sharpe": d_sharpe, "d_cagr_pp": d_cagr_pp, "d_dd_pp": d_dd_pp,
            "checks": checks}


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
    days_by_label = {}
    for label, cfg in configs():
        r = run_strategy(panel, cfg)
        days_by_label[label] = r["days"]
        m = path_metrics(panel, r["days"], r["ledger"])
        g = gate_status(m)
        rows.append({"label": label, "metrics": m, "gates": g})

    # B0 bookkeeping references (plan §8; no trades, no costs). Reported for
    # context, not gate-scored — they are reference indices, not candidates.
    b0 = b0_references(panel)

    # §8 gate-2 promotion status vs the B4 control (reporting only; separate
    # from the §1 joint gate). Attach to each row for the JSON artifact.
    control = next(x["metrics"] for x in rows
                   if x["label"] == GATE2_PROMOTION["control"])
    for x in rows:
        x["promotion_vs_B4"] = promotion_vs_control(x["metrics"], control)

    # §8 (line 544-545) matched static cash blend — explanatory diagnostic.
    # "Static" sleeve = the B4 control path (every A-family config is
    # "B4 + Hx" per plan §8). Reuses the replay's day paths, no re-run.
    b4_days = days_by_label[GATE2_PROMOTION["control"]]
    for x in rows:
        x["matched_static_cash_blend"] = matched_static_cash_blend(
            panel, days_by_label[x["label"]], b4_days,
            static_label=GATE2_PROMOTION["control"])

    # Frontier ordering for the published table: by Sharpe descending.
    ranked = sorted(rows, key=lambda x: (x["metrics"]["sharpe"] or -9), reverse=True)

    hdr = ("| config | NAV end | net CAGR | Sharpe | MaxDD | ann.ht | r252 | "
           "dSR_vsB4 | dCAGR_pp | dDD_pp | gate2(§1) | promotable(§8g2) |")
    sep = ("|---|---|---|---|---|---|---|---|---|---|---|---|")
    print(hdr); print(sep)
    for x in ranked:
        m = x["metrics"]; pv = x["promotion_vs_B4"]
        sh = f"{m['sharpe']:.3f}" if m["sharpe"] is not None else "  -  "
        r2 = f"{m['rolling_252_half_turn_max']:.3f}" if m["rolling_252_half_turn_max"] is not None else " - "
        g2 = "PASS" if x["gates"]["ALL_JOINT"] else "fail"
        dsr = f"{pv['d_sharpe']:+.3f}" if pv["d_sharpe"] is not None else "  -  "
        promo = "PROMOTE" if pv["checks"]["PROMOTABLE"] else "no"
        print(f"| {x['label']:<11} | ${m['nav_end']:>10,.0f} | {m['cagr']*100:5.2f}% | "
              f"{sh} | {m['maxdd']*100:5.2f}% | {m['turnover_annual_half_turn']:.3f} | "
              f"{r2} | {dsr} | {pv['d_cagr_pp']:+.2f} | {pv['d_dd_pp']:+.2f} | "
              f"{g2} | {promo} |")

    # B0 bookkeeping references (no trades, no costs; context not candidates)
    print()
    print("| B0 reference | net CAGR | Sharpe | MaxDD |")
    print("|---|---|---|---|")
    for name, bm in b0.items():
        sh = f"{bm['sharpe']:.3f}" if bm["sharpe"] is not None else "  -  "
        print(f"| {name:<9} | {bm['cagr']*100:5.2f}% | {sh} | {bm['maxdd']*100:5.2f}% |")

    # §1 (lines 68-69) real CAGR vs public inflation — ex-post diagnostic only.
    print()
    print("| config | nominal CAGR (CPI span) | inflation | real CAGR | span end |")
    print("|---|---|---|---|---|")
    real_by_label = {}
    for x in ranked:
        rc = real_cagr_report([d.session for d in days_by_label[x["label"]]],
                              [d.nav for d in days_by_label[x["label"]]])
        real_by_label[x["label"]] = rc
        if "error" in rc:
            print(f"| {x['label']:<11} | - | - | - | - |")
            continue
        print(f"| {x['label']:<11} | {rc['nominal_cagr']*100:5.2f}% | "
              f"{rc['inflation_annualized']*100:5.2f}% | {rc['real_cagr']*100:5.2f}% | "
              f"{rc['end_session']} |")
    print("  (ex-post only, plan §1 line 69. Window truncated to CPI coverage;")
    print("   revised inflation never feeds back into decisions.)")

    # §8 (line 544-545) matched static cash blend at comparable realized
    # volatility — explanatory diagnostic, never an investable rule.
    print()
    print("| config | w_vol | w_dd | blend CAGR | blend Sharpe | blend MaxDD | "
          "candidate vol | blend vol |")
    print("|---|---|---|---|---|---|---|---|")
    for x in ranked:
        b = x["matched_static_cash_blend"]
        if "error" in b:
            print(f"| {x['label']:<11} | - | - | - | - | - | - | - |")
            continue
        wv = f"{b['risky_weight_vol_matched']:.3f}"
        wd = f"{b['risky_weight_maxdd_matched']:.3f}" \
            if b["risky_weight_maxdd_matched"] is not None else "  -  "
        bs = f"{b['blend_sharpe']:.3f}" if b["blend_sharpe"] is not None else "  -  "
        print(f"| {x['label']:<11} | {wv} | {wd} | {b['blend_cagr']*100:5.2f}% | "
              f"{bs} | {b['blend_maxdd']*100:5.2f}% | "
              f"{b['candidate_vol']*100:5.2f}% | {b['blend_vol']*100:5.2f}% |")
    print("  (w_vol: cash/control mix matching the candidate's realized volatility;")
    print("   w_dd: mix matching whole-path MaxDD. Explanatory only — hindsight")
    print("   risk match is not an investable selection rule, plan §8.)")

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
