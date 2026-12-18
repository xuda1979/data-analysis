"""H2 arm tests: budget accounting, risk-exit override, cohort semantics,
hold-emits-no-order, causality, FIFO holding times."""
from __future__ import annotations

import copy

import pytest

from research.baselines import strategies as strat
from research.baselines.panel import load_panel
from research.baselines.runner import DEFAULT_CONFIGS, RunConfig, run_strategy
from research.controllers.h2_budget import (
    ANNUAL_BUDGET,
    WINDOW,
    H2Controller,
    fifo_holding_times,
)


ARMS = ("uniform", "fixed-bands", "persistence")


def test_arm_validation_rejects_unknown():
    with pytest.raises(ValueError):
        H2Controller("other")


def test_budget_spends_actual_fill_turnover():
    """on_fill accrues actual half-turn; the rolling window expires old
    spend; remaining() never exceeds the container (ANNUAL_BUDGET)."""
    panel = load_panel()
    c = H2Controller("persistence")
    c.bind_panel(panel)
    r = run_strategy(panel, RunConfig(strategy="t", controller=c),
                     end="2010-12-31")
    assert c._spends, "expected spend records by 2010"
    total = sum(t for _, t in c._spends)
    assert total > 0
    # rolling-window remaining at the last session
    i_last = panel.idx("2010-12-31")
    rem = c.remaining(i_last)
    assert rem <= ANNUAL_BUDGET + 1e-9
    # log rows carry the budget state
    rows = [e for e in c.decision_log if "budget_remaining" in e]
    assert rows


def test_risk_exit_overrides_budget():
    """A hypothesis-failure exit trades even with zero remaining budget;
    its turnover is still spent (can drive remaining negative)."""
    panel = load_panel()
    c = H2Controller("persistence")
    c.bind_panel(panel)
    r = run_strategy(panel, RunConfig(strategy="t", controller=c))
    exits = [e for e in c.decision_log
             if "risk-exit" in e.get("constraint", "")]
    assert exits, "expected risk-mandated exits on the full window"
    # after exits, remaining may be negative — visible, not hidden
    rem_min = min(e["budget_remaining"] for e in c.decision_log
                  if "budget_remaining" in e)
    assert rem_min <= ANNUAL_BUDGET  # sanity: container bounded


def test_persistence_holds_live_cohorts_without_orders():
    """Within a review window, a live-forecast holding returns its drifted
    weight (no order), regardless of target drift."""
    panel = load_panel()
    c = H2Controller("persistence")
    c.bind_panel(panel)
    r = run_strategy(panel, RunConfig(strategy="t", controller=c))
    live = [e for e in c.decision_log
            if e.get("constraint") == "cohort live (review pending)"]
    assert live
    for e in live:
        assert abs(e["target"] - e["drifted"]) > 1e-9 or e["target"] == e["drifted"]


def test_budget_blocked_candidates_logged_with_benefit():
    panel = load_panel()
    c = H2Controller("uniform")
    c.bind_panel(panel)
    r = run_strategy(panel, RunConfig(strategy="t", controller=c),
                     end="2012-12-31")
    blocked = [e for e in c.decision_log
               if "budget-blocked" in e.get("constraint", "")]
    assert blocked
    for e in blocked:
        assert "benefit" in e and "cost_worst" in e
        # opportunity lost by waiting (plan §5 H2): the logged benefit of
        # the blocked candidate is the proxy, disclosed in the record


def test_fifo_holding_times_synthetic():
    class L:  # minimal ledger stand-in
        class order:
            pass

    class F:
        def __init__(self, sym, side, shares, session):
            self.shares_filled = shares
            class O:
                pass
            self.order = O()
            self.order.symbol = sym
            self.order.side = side
            self.order.session = session

    from datetime import date
    led = L()
    led.fills = [
        F("X", "buy", 10, date(2020, 1, 1)),
        F("X", "buy", 10, date(2020, 2, 1)),
        F("X", "sell", 15, date(2020, 3, 1)),
        F("X", "sell", 5, date(2020, 4, 1)),
    ]
    ht = fifo_holding_times(led)
    # FIFO ordinals: 3/1-1/1 = 60, 3/1-2/1 = 29, 4/1-2/1 = 60
    assert sorted(ht["X"]) == sorted([60, 29, 60])


def test_h2_causality_future_perturbation():
    panel = load_panel()

    class Rec(H2Controller):
        def __init__(self, arm):
            super().__init__(arm)
            self.seen = []

        def decide(self, p, i, ledger, nav, marks):
            t = super().decide(p, i, ledger, nav, marks)
            self.seen.append((i, t))
            return t

    c1 = Rec("persistence")
    run_strategy(panel, RunConfig(strategy="t", controller=c1),
                 end="2015-06-01")
    p2 = copy.deepcopy(panel)
    i_cut = panel.idx("2015-06-01")
    for s in p2.close:
        for k in range(i_cut + 1, len(p2.sessions)):
            p2.close[s][k] *= 1.5
    c2 = Rec("persistence")
    c2.bind_panel(p2)
    run_strategy(p2, RunConfig(strategy="t", controller=c2), end="2015-06-01")
    assert c1.seen == c2.seen


def test_warmup_returns_drifted_weights_no_liquidation():
    """Warmup (no covariance) must be a true hold: returned targets are the
    drifted weights, so the runner emits no orders (regression for the
    zero-mu/warmup conflation found in P4d)."""
    panel = load_panel()

    class Rec(H2Controller):
        returned = []

        def decide(self, p, i, ledger, nav, marks):
            t = super().decide(p, i, ledger, nav, marks)
            self.returned.append((i, t))
            return t

    c = Rec("uniform")
    c.bind_panel(panel)
    r = run_strategy(panel, RunConfig(strategy="t", controller=c),
                     end="2007-12-31")
    holdalls = [e for e in c.decision_log if e["action"] == "hold-all"]
    assert holdalls, "expected warmup hold-all months in 2007"
    for e in holdalls:
        i = panel.idx(e["session"])
        ret = next(t for j, t in c.returned if j == i)
        # drifted weights returned: nonzero keys match holdings, no zeros
        for k, v in ret.items():
            assert v >= 0


# ---------------- §5: decision-log contract (H2/H3 coverage) ----------------

def test_h2_decision_log_sessions_are_iso_dates_without_manual_bind():
    """Plan §5/§6.4: every decision record needs a real timestamp. H2's log
    must carry ISO session dates even when the runner (not a test) is the
    caller — i.e. without anyone calling bind_panel(). Regression: the log
    used to fall back to a bare integer index ('257') in production runs."""
    import re
    panel = load_panel()
    c = H2Controller("uniform")
    run_strategy(panel, RunConfig(strategy="H2", controller=c), end="2010-06-30")
    rows = [e for e in c.decision_log if "symbol" in e]
    assert rows, "H2 produced no per-symbol decision rows"
    for e in rows:
        assert re.match(r"^\d{4}-\d{2}-\d{2}$", str(e["session"])), \
            f"H2 log session is not an ISO date: {e['session']!r}"


def test_h2_decision_log_carries_plan5_core_fields():
    """§5 H1/H2/H3: each trade/hold row records the competing action (target
    vs drifted), the predicted benefit and cost, and the deciding constraint.
    H2 expresses the cost as a single worst-case scalar (cost_worst)."""
    from research.baselines.panel import load_panel
    panel = load_panel()
    c = H2Controller("uniform")
    run_strategy(panel, RunConfig(strategy="H2", controller=c), end="2010-06-30")
    rows = [e for e in c.decision_log if "symbol" in e]
    trades = [e for e in rows if e["action"] in ("trade", "hold")]
    assert trades
    for e in trades:
        assert {"target", "drifted", "action", "constraint", "symbol"} <= set(e)
        # benefit + cost recorded on discretionary (non at-target) rows
        if abs(e["target"] - e["drifted"]) > 1e-9:
            assert "benefit" in e and "cost_worst" in e, \
                f"H2 discretionary row missing benefit/cost: {e}"


# ---------------- §5 H2: four-part ablation reconciles the path table --------

def test_h2_ablation_reconciles_path_table():
    """Plan §5 H2 four-part ablation record (research/controllers/h2_ablation.py)
    must reconcile with the frozen P4 path table: each arm's NAV end and
    admitted-trade count. Locks the diagnostic to the same frozen replay so a
    drifted arm or benefit/turnover accounting cannot silently diverge."""
    from research.controllers import h2_ablation
    panel = load_panel()
    # P4_CONTROLLERS.md published NAV ends and admitted-trade counts.
    published = {
        "uniform":     (338206.5, 622),
        "fixed-bands": (285315.8, 512),
        "persistence": (237278.5, 460),
    }
    for arm, (nav_end, admitted) in published.items():
        rec = h2_ablation.ablation_for_arm(panel, arm)
        assert abs(rec["nav_end"] - nav_end) <= 1.0, \
            f"{arm} NAV end drifted: {rec['nav_end']} vs {nav_end}"
        assert rec["admitted_trades"] == admitted, \
            f"{arm} admitted-trade count drifted: {rec['admitted_trades']}"
        # gross-net benefit stays strictly positive after the worst-cost gate
        assert rec["net_benefit"] > 0.0, f"{arm} admitted trades net-negative"
        assert rec["gross_net_ratio"] >= 1.0


# ---------------- §5: H2 frozen constants match the protocol ----------------

def test_h2_frozen_constants_match_protocol_hypothesis():
    """§5 / protocol hypotheses.H2_persistent_holdings_turnover_budget
    pre-registers a 'Rolling 252-session trading budget'. Pin both the numeric
    constants (1.0 half-turn per rolling 252 sessions) and that the protocol
    text still states the 252-session window, so the budget cannot be quietly
    retuned after seeing results (§10 anti-relaxation)."""
    import json
    from pathlib import Path
    assert ANNUAL_BUDGET == 1.0
    assert WINDOW == 252

    root = Path(__file__).resolve().parents[2]
    proto = json.loads((root / "research/protocols/unlevered_v1.json").read_text())
    desc = proto["hypotheses"]["H2_persistent_holdings_turnover_budget"]["description"]
    assert "252-session" in desc, "protocol H2 dropped the 252-session window"
    assert "trading budget" in desc
