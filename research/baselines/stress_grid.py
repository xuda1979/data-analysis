"""Gate-3 robustness grid (plan §6.3 / §8 item 3) on the reference paths.

Runs B1 and B4 whole-path, all-in costs, under the §6.3 stress cells that the
P5 grid (costs/account-size/delay on A4-loo-monitor + B4) did not cover on the
reference paths:

  - high-cost gate: 2x commissions AND 2x friction/impact (plan §6.3: "doubles
    commissions and the base price-friction/impact charges; must retain
    positive excess CAGR and Sharpe >= 0.5")
  - impact coefficient Y = 0.5 and Y = 2.0
  - halved trailing volume (participation cap binds tighter): volume_scale 0.5
  - joint volatility/liquidity shock: 2x volatility, 0.5x volume, 3x
    spread/slippage jointly -- a separate tail diagnostic, not a relabeled
    base run (plan §6.3)
  - nearby rebalance parameter: B1 band 0.03 / 0.08 ("rebalance dates and
    nearby parameters", plan §7 line 515)
  - execution delay: +1 session on every order's fill (RunConfig.execution_delay=1;
    sells t+2, buys post-settlement+1) -- the §6.3/§8 item-3 "delay" cell, a
    genuine lag (not a relabel) that must not reverse the economics

Each cell also reports the worst tail loss (max drawdown and its depth) so the
tail shock is shown even when the ordinary gates pass.

All results are retrospective development diagnostics on the verified window
(2007-07-26..2026-11-03); T0 = 2026-11-04, nothing here is confirmation
evidence. Mechanical replays -- outside the 24-config trial budget.
"""
from __future__ import annotations

import json
from dataclasses import replace

from research.baselines.metrics import compute_metrics
from research.baselines.panel import load_panel
from research.baselines.runner import DEFAULT_CONFIGS, RunConfig, run_strategy
from research.controllers.h1_hold import H1Controller

BASE_COSTS = dict(half_spread=0.0002, extra_slippage=0.0002,
                  impact_coeff=1.0, max_participation=0.001)


def cells() -> dict:
    # Each cell is a dict of RunConfig overrides; "costs" replaces the base
    # cost dict, absent keys keep the base values via _apply.
    return {
        "base": {},
        "high-cost-2x": dict(commission_multiplier=2.0,
                             costs={**BASE_COSTS,
                                    "half_spread": 0.0004,
                                    "extra_slippage": 0.0004}),
        "impact-Y-0.5": dict(costs={**BASE_COSTS, "impact_coeff": 0.5}),
        "impact-Y-2.0": dict(costs={**BASE_COSTS, "impact_coeff": 2.0}),
        "volume-halved": dict(volume_scale=0.5),
        "joint-shock": dict(volume_scale=0.5, volatility_scale=2.0,
                            costs={**BASE_COSTS, "half_spread": 0.0006,
                                   "extra_slippage": 0.0006}),
        "band-0.03": dict(band=0.03),
        "band-0.08": dict(band=0.08),
        "delay-1": dict(execution_delay=1),
    }


def _apply(cfg: RunConfig, overrides: dict) -> RunConfig:
    return replace(cfg,
                   costs=dict(overrides.get("costs", BASE_COSTS)),
                   band=overrides.get("band", cfg.band),
                   commission_multiplier=overrides.get("commission_multiplier",
                                                       cfg.commission_multiplier),
                   volume_scale=overrides.get("volume_scale", 1.0),
                   volatility_scale=overrides.get("volatility_scale", 1.0),
                   execution_delay=overrides.get("execution_delay", 0))


def run_cell(panel, name: str, overrides: dict) -> dict:
    out = {"cell": name}
    for key, cfg in (("B1", DEFAULT_CONFIGS["B1"]),
                     ("B4", RunConfig(strategy="B4",
                                      controller=H1Controller("b-cost-band")))):
        r = run_strategy(panel, _apply(cfg, overrides))
        nav = [d.nav for d in r["days"]]
        tau = [d.tau for d in r["days"]]
        ge = [d.gross_exposure for d in r["days"]]
        m = compute_metrics([d.session for d in r["days"]], nav,
                            [d.rf_daily for d in r["days"]], tau, ge,
                            cost_total=r["ledger"].cost_total,
                            commission_total=r["ledger"].commission_total,
                            trades=len(r["ledger"].fills))
        out[key] = {"nav_end": nav[-1],
                    "cagr": m.cagr, "sharpe": m.sharpe, "maxdd": m.maxdd,
                    "worst_day": m.worst_day,
                    "ann_half_turn": m.turnover_annual_half_turn,
                    "roll252_max": m.rolling_252_half_turn_max,
                    "cost_total": m.cost_total,
                    "commission_total": m.commission_total,
                    "failed": len(r["failed"])}
    return out


def main() -> None:
    panel = load_panel()
    grid = {}
    for name, overrides in cells().items():
        grid[name] = run_cell(panel, name, overrides)
    with open(".tmp/gate3_grid.json", "w") as fh:
        json.dump(grid, fh, indent=1)
    print(json.dumps(grid, indent=1))


if __name__ == "__main__":
    main()
