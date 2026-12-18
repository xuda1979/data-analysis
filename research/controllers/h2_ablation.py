"""H2 ablation record (plan §5 H2) — report-only post-run diagnostics.

The H2 three-arm comparison (uniform / fixed-bands / persistence) is measured
in P4_CONTROLLERS.md on identical frozen forecasts and equal rolling budgets.
That table reports whole-path NAV/CAGR/Sharpe/MaxDD/turnover/trades/median
hold. Plan §5 H2 additionally pre-registered a four-part ablation that the
module docstring (`h2_budget.py`) promises but which was never published as an
artifact:

  * gross vs net benefit of admitted trades,
  * realized holding time (FIFO lot matching, already `fifo_holding_times`),
  * avoided orders (budget-suppressed candidates from the decision log),
  * minimum-fee drag (commissions / traded value),
  * opportunity lost by waiting (sum of logged benefits of budget-blocked
    candidates — a proxy, disclosed).

This script derives every one of those from the FROZEN arms by re-replaying
them; it does NOT change a weight vector, gate, or arm. It is a post-run
diagnostic on already-sealed development configurations (report-only, the same
class as h1_ablation.json / h3_ablation.json). No promotion claim is made.

Reproduce: .venv/bin/python research/controllers/h2_ablation.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research.baselines.panel import load_panel
from research.baselines.runner import RunConfig, run_strategy
from research.controllers.h2_budget import H2Controller, fifo_holding_times

ARMS = ("uniform", "fixed-bands", "persistence")


def ablation_for_arm(panel, arm: str) -> dict:
    ctl = H2Controller(arm)
    r = run_strategy(panel, RunConfig(strategy="A2", controller=ctl))
    log = ctl.decision_log
    fills = r["ledger"].fills

    trades = [x for x in log if x.get("action") == "trade"]
    blocked = [x for x in log
               if x.get("action") == "hold"
               and str(x.get("constraint", "")).startswith("budget-blocked")]

    # --- gross vs net benefit of ADMITTED trades -----------------------------
    gross_benefit = sum(x.get("benefit", 0.0) for x in trades)
    worst_cost = sum(x.get("cost_worst", 0.0) for x in trades)
    net_benefit = gross_benefit - worst_cost

    # --- avoided orders / opportunity lost by waiting ------------------------
    avoided = len(blocked)
    opportunity_lost = sum(x.get("benefit", 0.0) for x in blocked)

    # --- minimum-fee drag (commissions / traded value) -----------------------
    comm = sum(f.commission_usd for f in fills)
    friction = sum(f.friction_usd for f in fills)
    traded = sum(f.notional for f in fills)
    fee_drag_bp = 1e4 * comm / traded if traded > 0 else 0.0
    allin_drag_bp = 1e4 * (comm + friction) / traded if traded > 0 else 0.0

    # --- realized holding time (FIFO) ----------------------------------------
    holds = fifo_holding_times(r["ledger"])
    flat = [h for v in holds.values() for h in v]
    flat_sorted = sorted(flat)
    n = len(flat_sorted)
    if n:
        median_hold = (flat_sorted[n // 2] if n % 2
                       else 0.5 * (flat_sorted[n // 2 - 1] + flat_sorted[n // 2]))
        mean_hold = sum(flat_sorted) / n
    else:
        median_hold = mean_hold = 0.0

    return {
        "arm": arm,
        "admitted_trades": len(trades),
        "gross_benefit": round(gross_benefit, 6),
        "worst_cost": round(worst_cost, 6),
        "net_benefit": round(net_benefit, 6),
        "gross_net_ratio": round(gross_benefit / net_benefit, 4) if net_benefit else None,
        "avoided_orders": avoided,
        "opportunity_lost_benefit": round(opportunity_lost, 6),
        "opportunity_lost_per_avoided": round(opportunity_lost / avoided, 6) if avoided else None,
        "fills": len(fills),
        "traded_notional": round(traded, 2),
        "commission_usd": round(comm, 2),
        "friction_usd": round(friction, 2),
        "fee_drag_bp": round(fee_drag_bp, 4),
        "allin_drag_bp": round(allin_drag_bp, 4),
        "fifo_lots": n,
        "median_hold_sessions": int(median_hold) if n else None,
        "mean_hold_sessions": round(mean_hold, 1) if n else None,
        "nav_end": round(r["days"][-1].nav, 2),
    }


def main(argv=None) -> int:
    out_path = None
    if argv and "--json" in argv:
        out_path = argv[argv.index("--json") + 1]
    panel = load_panel(end="2026-11-03")
    rec = {arm: ablation_for_arm(panel, arm) for arm in ARMS}

    print(f"H2 ablation record (FROZEN arms, report-only) — panel edge "
          f"{panel.sessions[-1]}, {len(panel.sessions)} sessions\n")
    hdr = ("arm", "admit", "gross_ben", "net_ben", "g/n", "avoided",
           "opp_lost", "fee_bp", "allin_bp", "med_hold", "mean_hold")
    print("{:<12}{:>6}{:>11}{:>10}{:>7}{:>8}{:>11}{:>8}{:>9}{:>9}{:>10}".format(*hdr))
    for arm in ARMS:
        a = rec[arm]
        print("{:<12}{:>6}{:>11.4f}{:>10.4f}{:>7}{:>8}{:>11.4f}{:>8.3f}{:>9.3f}{:>9}{:>10}".format(
            arm, a["admitted_trades"], a["gross_benefit"], a["net_benefit"],
            f"{a['gross_net_ratio']:.2f}" if a["gross_net_ratio"] else "-",
            a["avoided_orders"], a["opportunity_lost_benefit"],
            a["fee_drag_bp"], a["allin_drag_bp"],
            a["median_hold_sessions"], a["mean_hold_sessions"]))

    if out_path:
        with open(out_path, "w") as f:
            json.dump(rec, f, indent=1, sort_keys=True)
        print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
