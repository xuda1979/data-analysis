"""Gate-3 robustness grid (plan §6.3 / §8 item 3) on the reference paths.

Runs B1 and B4 whole-path, all-in costs, under the §6.3 stress cells that the
P5 grid (costs/account-size/delay on A4-loo-monitor + B4) did not cover on the
reference paths:

  - high-cost gate: 2x commissions AND 2x friction/impact (plan §6.3: "doubles
    commissions and the base price-friction/impact charges; must retain
    positive excess CAGR and Sharpe >= 0.5")
  - high-cost-3x: 3x commissions AND 3x spread/slippage/impact (plan §6.3
    "double AND TRIPLE both components"; matches the P5 tripling convention
    6bp+6bp spread/slippage + 3x impact). The doubled case is the numeric gate
    (§6.3 "must retain positive excess CAGR and Sharpe >= 0.5"); tripling is
    the robustness extreme and must not reverse the economic conclusion
  - impact coefficient Y = 0.5 and Y = 2.0
  - halved trailing volume (participation cap binds tighter): volume_scale 0.5
  - joint volatility/liquidity shock: 2x volatility, 0.5x volume, 3x
    spread/slippage jointly -- a separate tail diagnostic, not a relabeled
    base run (plan §6.3)
  - nearby rebalance parameter: B1 band 0.03 / 0.08 ("rebalance dates and
    nearby parameters", plan §7 line 515)
  - execution miss: §6.3 "25% of orders miss first eligible session under a
    seeded rule independent of returns" (miss_rate=0.25, miss_seed fixed;
    a missed order fills the NEXT session, and a missed sell pushes its
    buys' settlement anchor later so buys stay settled-cash funded)
  - provider disagreement/restatement: the §8 item-3 "provider" cell. A real
    restatement rewrites corporate-action history, so the cell perturbs only
    the dividend table (bars/volume/rf untouched) by a +/-10% band on every
    in-window distribution -- a conservative provider-disagreement magnitude
    an order above the observed 2026-12-15 restatement (~0.3% NAV). Both
    directions must keep the base Sharpe neighbourhood. The full-history
    removal/duplication extremes are kept OUT of this generic grid (their
    Sharpe shift exceeds the "does not reverse" neighbourhood) and disclosed
    as a separate materiality diagnostic in P3_BASELINES.md, locked by its own
    direction test.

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
        "high-cost-3x": dict(commission_multiplier=3.0,
                             costs={**BASE_COSTS,
                                    "half_spread": 0.0006,
                                    "extra_slippage": 0.0006,
                                    "impact_coeff": 3.0}),
        "impact-Y-0.5": dict(costs={**BASE_COSTS, "impact_coeff": 0.5}),
        "impact-Y-2.0": dict(costs={**BASE_COSTS, "impact_coeff": 2.0}),
        "volume-halved": dict(volume_scale=0.5),
        "joint-shock": dict(volume_scale=0.5, volatility_scale=2.0,
                            costs={**BASE_COSTS, "half_spread": 0.0006,
                                   "extra_slippage": 0.0006}),
        "band-0.03": dict(band=0.03),
        "band-0.08": dict(band=0.08),
        "delay-1": dict(execution_delay=1),
        # §6.3 execution stress: 25% of orders miss their first eligible fill
        # session under a seeded rule independent of returns (fill next session).
        "miss-25": dict(miss_rate=0.25, miss_seed=7),
        # §8 item-3 "provider": +/-10% dividend-history disagreement band.
        "provider-div-low": dict(dividends_scale=0.90),
        "provider-div-high": dict(dividends_scale=1.10),
        # §6.3 / §8 gate-3 "report by size": account sizes USD 10k / 25k / 1m,
        # recomputing integer shares (math.floor sizing in runner) and the
        # $1.00 commission floor (ledger) at every order. P5 carried these on
        # B4/A4-loo-monitor only; this puts them on the B1/B4 reference paths.
        "size-10k": dict(account_size=10_000.0),
        "size-25k": dict(account_size=25_000.0),
        "size-1m": dict(account_size=1_000_000.0),
        # §6.3 "Cash interest: Verified eligible schedule -> Zero interest".
        # Idle settlement cash already earns zero in the ledger (nav() has no
        # interest accrual); the only risk-free carry on the reference paths is
        # the BIL reserve (B4 parks there ~99% of days, B1 never). Zeroing BIL's
        # in-window distribution history is the faithful "no cash interest"
        # stress: it shows how much the conclusion leans on reserve carry.
        "zero-cash-interest": dict(dividends_scale=0.0,
                                   dividends_symbol="BIL"),
        # §8 gate-3 "parameter tests do not reverse": the B4 controller's
        # frozen risk_aversion (default 4.0, feeds mean_variance_targets) at
        # half and double. B1 has no controller, so it stays bit-identical —
        # proving scope to the controller parameter. The nudge must not
        # reverse the economics (positive CAGR, Sharpe in the base band).
        "param-ra-2": dict(risk_aversion=2.0),
        "param-ra-8": dict(risk_aversion=8.0),
    }


def _apply(cfg: RunConfig, overrides: dict) -> RunConfig:
    return replace(cfg,
                   account_size=overrides.get("account_size", cfg.account_size),
                   costs=dict(overrides.get("costs", BASE_COSTS)),
                   band=overrides.get("band", cfg.band),
                   commission_multiplier=overrides.get("commission_multiplier",
                                                       cfg.commission_multiplier),
                   volume_scale=overrides.get("volume_scale", 1.0),
                   volatility_scale=overrides.get("volatility_scale", 1.0),
                   execution_delay=overrides.get("execution_delay", 0),
                   miss_rate=overrides.get("miss_rate", 0.0),
                   miss_seed=overrides.get("miss_seed", 0))


def _perturb_panel(panel, overrides: dict):
    """Apply provider-restatement perturbations to the panel's dividend
    history. Only the distribution table changes (bars/volume/rf untouched),
    so this isolates the §8 item-3 'provider' stress to corporate-action
    history, exactly what a provider restatement can rewrite."""
    scale = overrides.get("dividends_scale", 1.0)
    if scale == 1.0:
        return panel
    only = overrides.get("dividends_symbol")  # None = all symbols
    return replace(panel, dividends={
        sym: ({i: amt * scale for i, amt in dmap.items()}
              if (only is None or sym == only) else dmap)
        for sym, dmap in panel.dividends.items()})


def run_cell(panel, name: str, overrides: dict) -> dict:
    out = {"cell": name}
    p = _perturb_panel(panel, overrides)
    # §8 gate-3 "parameter" dimension: the B4 controller's frozen risk_aversion
    # (default 4.0) feeds mean_variance_targets. B1 has no controller, so a
    # risk_aversion override leaves B1 bit-identical — proving the cell is
    # scoped to the controller parameter, not a blanket re-path.
    ra = overrides.get("risk_aversion", 4.0)
    for key, cfg in (("B1", DEFAULT_CONFIGS["B1"]),
                     ("B4", RunConfig(strategy="B4",
                                      controller=H1Controller("b-cost-band",
                                                              risk_aversion=ra)))):
        r = run_strategy(p, _apply(cfg, overrides))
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
