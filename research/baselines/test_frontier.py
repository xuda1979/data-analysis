"""Frozen-frontier regression: the consolidated replay must reproduce the
published P3/P4/P5 terminal NAVs exactly (stop_condition #3 deliverable).

If any frozen constant, runner timing, or config wiring drifts, these
assertions fail loudly — the frontier table is only trustworthy while it
reconciles with the per-phase records it summarizes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines.frontier import (END, GATES, GATE2_PROMOTION, configs,
                                         gate_status, promotion_vs_control)
from research.baselines.panel import load_panel
from research.baselines.report import (b0_references, matched_static_cash_blend,
                                       path_metrics)
from research.baselines.runner import run_strategy

# Published terminal NAVs (P3_BASELINES.md, P4_CONTROLLERS.md,
# P5_H3_COMBINED.md, registry addendum). $ tolerance of 1 covers rounding.
#
# 2026-12-15 restatement, 2026-12-16 addendum: the panel refresh restored
# provider dividend history on BIL/IEF/TIP/TLT (in-window records added
# since 2026-11-04, old snapshots unrecoverable). NAVs re-pinned to the
# restated replay (B2 prices unchanged -- blame isolated to dividends).
PUBLISHED_NAV = {
    "B1": 321286, "B2": 248939, "B3-minvar": 232359, "B3-ivvol": 236570,
    "B4": 285330,
    "A1[a-monthly]": 317096, "A1[b-cost-band]": 285330,
    "A1[c-error-band]": 293102, "A1[d-full]": 295369,
    "A2[uniform]": 338207, "A2[fixed-bands]": 285316,
    "A2[persistence]": 237278,
    "A3[static]": 285330, "A3[vol-only]": 291769,
    "A3[symmetric]": 238926, "A3[asymmetric]": 284223,
}

# P3_BASELINES.md §"Whole-path results" table columns, as published.
# Only the NAV column was pinned (PUBLISHED_NAV); the CAGR / Sharpe / MaxDD /
# turnover columns are quoted in prose and the frontier but were unanchored, so
# a metric-math or cost change could silently stale the table. Tolerances:
# CAGR in bp, Sharpe/MaxDD/turnover to 3dp of the published rounding.
PUBLISHED_P3_TABLE = {
    # label: (cagr_pct, sharpe, maxdd_pct, half_turn, roll252_max)
    "B1":        (6.24, 0.551, 24.3, 0.054, 0.485),
    "B2":        (4.85, 0.450, 14.6, 1.503, 3.267),
    "B3-minvar": (4.47, 0.554, 16.4, 0.149, 0.886),
    "B3-ivvol":  (4.57, 0.521, 18.5, 0.094, 0.881),
    "B4":        (5.59, 0.532, 21.9, 0.063, 0.860),
}

# P4_CONTROLLERS.md §"arm results" table (H2 budget arms), as published:
# label -> (cagr_pct, sharpe, maxdd_pct, half_turn, roll252_max). Same story
# as the P3 table: only the NAV was pinned (PUBLISHED_NAV), so the metric
# columns a reader quotes could silently stale.
PUBLISHED_P4_ARMS = {
    "A2[uniform]":     (6.53, 0.521, 21.25, 0.363, 0.981),
    "A2[fixed-bands]": (5.59, 0.532, 21.93, 0.063, 0.860),
    "A2[persistence]": (4.58, 0.549, 9.37, 1.058, 1.792),
}

# P5_H3_COMBINED.md §"arm results" table (H3 risk-budget arms), as published:
# label -> (cagr_pct, sharpe, maxdd_pct, half_turn, roll252_max, trades). The
# doc also has a "monitor fires" column, not exposed by run_strategy, so it is
# not pinned here (the current ADR only locks what the replay emits).
PUBLISHED_P5_ARMS = {
    "A3[static]":     (5.59, 0.532, 21.92, 0.063, 0.860, 236),
    "A3[vol-only]":   (5.71, 0.544, 18.35, 0.622, 3.361, 574),
    "A3[symmetric]":  (4.62, 0.464, 11.80, 1.819, 6.155, 838),
    "A3[asymmetric]": (5.57, 0.564, 12.16, 1.630, 4.601, 784),
}

# B0 bookkeeping references: published CAGR (P3_BASELINES.md §B0).
# B0-6040-capped is the plan §8 line 529-531 constraint-matched 60/40
# (60% equity across SPY/VEA/VWO inside the 35% per-ETF cap; 40% IEF).
PUBLISHED_B0_CAGR = {
    "B0-cash": 0.00, "B0-BIL": -0.03, "B0-SPY": 8.82, "B0-6040": 5.81,
    "B0-6040-capped": 4.11,
}

# P3_BASELINES.md B0 table Sharpe / MaxDD (name -> (sharpe, maxdd_pct)),
# verified to reproduce. The cash Sharpe is a definitional artifact of the
# rf-subtraction convention (flat NAV vs positive rf), pinned so the
# convention cannot drift silently.
PUBLISHED_B0_SHARPE_DD = {
    "B0-cash":         (-13.024, 0.0),
    "B0-BIL":          (-1.932, 1.4),
    "B0-SPY":          (0.451, 56.5),
    "B0-6040":         (0.429, 35.2),
    "B0-6040-capped":  (0.277, 38.2),
}


# Runner-recorded integrity disclosure, captured during the single module
# replay so the gate-1 "any failure blocks the claim" check needs no re-run.
REPLAY_DISCLOSURE = {}


@pytest.fixture(scope="module")
def replay():
    panel = load_panel(end=END)
    out = {}
    for label, cfg in configs():
        r = run_strategy(panel, cfg)
        out[label] = path_metrics(panel, r["days"], r["ledger"])
        REPLAY_DISCLOSURE[label] = {"failed": r["failed"],
                                    "warnings": r["warnings"]}
    return out


@pytest.mark.parametrize("label,expected", sorted(PUBLISHED_NAV.items()))
def test_terminal_nav_reconciles(replay, label, expected):
    assert abs(round(replay[label]["nav_end"]) - expected) <= 1, \
        f"{label}: replay ${replay[label]['nav_end']:,.0f} != published ${expected:,}"


@pytest.mark.parametrize("label,expected", sorted(PUBLISHED_P3_TABLE.items()))
def test_published_p3_table_columns_reconcile(replay, label, expected):
    """P3_BASELINES.md "Whole-path results" table: the CAGR / Sharpe / MaxDD /
    annual-half-turn / roll-252 columns are quoted in prose and used across the
    frontier, but only the NAV column was pinned. Lock the whole row so a
    metric-math or cost change cannot silently stale the published table."""
    cagr_pct, sharpe, maxdd_pct, half_turn, roll252 = expected
    m = replay[label]
    assert abs(m["cagr"] * 100 - cagr_pct) < 0.005, \
        f"{label}: CAGR {m['cagr']*100:.2f}% != published {cagr_pct}%"
    assert abs(m["sharpe"] - sharpe) < 0.0006, \
        f"{label}: Sharpe {m['sharpe']:.3f} != published {sharpe}"
    assert abs(m["maxdd"] * 100 - maxdd_pct) < 0.05, \
        f"{label}: MaxDD {m['maxdd']*100:.1f}% != published {maxdd_pct}%"
    assert abs(m["turnover_annual_half_turn"] - half_turn) < 0.0006, \
        f"{label}: half-turn {m['turnover_annual_half_turn']:.3f} != published {half_turn}"
    assert abs(m["rolling_252_half_turn_max"] - roll252) < 0.0006, \
        f"{label}: roll252 {m['rolling_252_half_turn_max']:.3f} != published {roll252}"


@pytest.mark.parametrize("label,expected", sorted(PUBLISHED_P4_ARMS.items()))
def test_published_p4_arm_table_columns_reconcile(replay, label, expected):
    """P4_CONTROLLERS.md §"arm results" table (H2 uniform/fixed-bands/
    persistence): only the NAVs were pinned. Lock CAGR / Sharpe / MaxDD /
    half-turn / roll-252 so a metric or budget change cannot silently stale
    the published H2 ablation table."""
    cagr_pct, sharpe, maxdd_pct, half_turn, roll252 = expected
    m = replay[label]
    assert abs(m["cagr"] * 100 - cagr_pct) < 0.005, \
        f"{label}: CAGR {m['cagr']*100:.2f}% != published {cagr_pct}%"
    assert abs(m["sharpe"] - sharpe) < 0.0006, \
        f"{label}: Sharpe {m['sharpe']:.3f} != published {sharpe}"
    assert abs(m["maxdd"] * 100 - maxdd_pct) < 0.005, \
        f"{label}: MaxDD {m['maxdd']*100:.2f}% != published {maxdd_pct}%"
    assert abs(m["turnover_annual_half_turn"] - half_turn) < 0.0006, \
        f"{label}: half-turn {m['turnover_annual_half_turn']:.3f} != published {half_turn}"
    assert abs(m["rolling_252_half_turn_max"] - roll252) < 0.0006, \
        f"{label}: roll252 {m['rolling_252_half_turn_max']:.3f} != published {roll252}"


@pytest.mark.parametrize("label", sorted(PUBLISHED_P5_ARMS))
def test_published_p5_arm_table_columns_reconcile(label):
    """P5_H3_COMBINED.md §"arm results" table (H3 static/vol-only/symmetric/
    asymmetric): only the NAVs were pinned. Replay each arm and lock CAGR /
    Sharpe / MaxDD / half-turn / roll-252 / trade count so a risk-budget or
    metric change cannot silently stale the published H3 ablation table. (The
    'monitor fires' column is not exposed by run_strategy and is not pinned.)"""
    cagr_pct, sharpe, maxdd_pct, half_turn, roll252, trades = PUBLISHED_P5_ARMS[label]
    panel = load_panel(end=END)
    cfgs = dict(configs())
    r = run_strategy(panel, cfgs[label])
    m = path_metrics(panel, r["days"], r["ledger"])
    assert abs(m["cagr"] * 100 - cagr_pct) < 0.005, \
        f"{label}: CAGR {m['cagr']*100:.2f}% != published {cagr_pct}%"
    assert abs(m["sharpe"] - sharpe) < 0.0006, \
        f"{label}: Sharpe {m['sharpe']:.3f} != published {sharpe}"
    assert abs(m["maxdd"] * 100 - maxdd_pct) < 0.005, \
        f"{label}: MaxDD {m['maxdd']*100:.2f}% != published {maxdd_pct}%"
    assert abs(m["turnover_annual_half_turn"] - half_turn) < 0.0006, \
        f"{label}: half-turn {m['turnover_annual_half_turn']:.3f} != published {half_turn}"
    assert abs(m["rolling_252_half_turn_max"] - roll252) < 0.0006, \
        f"{label}: roll252 {m['rolling_252_half_turn_max']:.3f} != published {roll252}"
    ntr = sum(1 for f in r["ledger"].fills if f.shares_filled > 0)
    assert ntr == trades, f"{label}: trades {ntr} != published {trades}"


def test_no_config_passes_all_gates(replay):
    """The published result: no development config clears every §1 gate
    jointly, so the frontier constraint is retained (stop_condition #3)."""
    passing = [k for k, m in replay.items() if gate_status(m)["ALL_JOINT"]]
    assert passing == [], f"unexpected joint pass(es): {passing}"


def test_published_frontier_records_no_failures_or_rejections(replay):
    """§8 gate-1 integrity: '... ledger reconciles, no leverage or funding
    violations. Any failure blocks the performance claim, however attractive
    the result.' gate_status scores purely from metrics and never consults the
    runner's recorded failures, so an invariant breach or a rejected fill could
    ride through a passing gate silently. The published frontier must record
    zero failures across every config (a fill rejection is logged in r['failed']
    and would surface here)."""
    offenders = {lbl: d["failed"] for lbl, d in REPLAY_DISCLOSURE.items()
                 if d["failed"]}
    assert offenders == {}, (
        "gate-1 integrity breach: a frontier config recorded failures "
        "(these block the performance claim):\n" + repr(offenders))
    # and the fixture actually captured disclosure for every config
    assert set(REPLAY_DISCLOSURE) == set(replay), \
        "replay disclosure not captured for every config"


def test_gate_thresholds_match_frozen_protocol():
    """§1 / §6.4: the acceptance-gate thresholds used by gate_status must
    equal the frozen protocol's acceptance_gates (the authority), never a
    silently relaxed value. Thresholds are not lowered after examining
    returns (protocol rule). This ties frontier.GATES to
    research/protocols/unlevered_v1.json field-by-field."""
    import json
    proto = json.loads(
        (ROOT / "research/protocols/unlevered_v1.json").read_text())
    ag = proto["acceptance_gates"]
    assert GATES["net_nominal_cagr_min"] == ag["net_nominal_cagr"]["minimum"]
    assert GATES["excess_sharpe_min"] == ag["annualized_daily_excess_sharpe"]["minimum"]
    assert GATES["maxdd_max"] == ag["daily_max_drawdown"]["maximum"]
    # §6.4 turnover: annual half-turn and rolling-252 half-turn caps
    assert GATES["annual_half_turn_max"] == ag["annualized_half_turn_turnover"]["maximum"]
    assert GATES["roll252_half_turn_max"] == ag["max_rolling_252_session_half_turn"]["maximum"]
    # the published §1 thresholds themselves (in case the protocol file were
    # ever rewritten to match a relaxed GATES) — pin the documented values.
    assert GATES["annual_half_turn_max"] == 1.00
    assert GATES["roll252_half_turn_max"] == 1.50
    assert GATES["excess_sharpe_min"] == 1.00
    assert GATES["net_nominal_cagr_min"] == 0.10
    assert GATES["maxdd_max"] == 0.15


def test_stop_conditions_retain_constraint_not_relax():
    """§10 / protocol stop_conditions: the frozen protocol must still carry the
    anti-relaxation rule and the "publish the measured frontier and RETAIN the
    constraint" stop condition. These are the guarantee that a negative result
    stays negative — a protocol rewrite that softened them (so thresholds could
    be lowered after seeing returns) must fail loudly."""
    import json
    proto = json.loads(
        (ROOT / "research/protocols/unlevered_v1.json").read_text())
    rule = proto["acceptance_gates"]["rule"]
    assert "Thresholds are not lowered after examining" in rule, \
        f"anti-relaxation rule was softened/removed: {rule!r}"
    assert "failed verdict if no candidate passes" in rule

    sc = proto["stop_conditions"]
    assert len(sc) == 4
    assert any("retain the constraint" in s for s in sc), \
        "the 'publish the measured feasible frontier and retain the constraint' stop condition is gone"
    assert any("registered experiment budget" in s for s in sc), \
        "the family-budget stop condition is gone"


def test_promotion_gates_ladder_is_complete_and_unrelaxed():
    """§8 / protocol promotion_gates: the frozen five-stage ladder (integrity,
    historical candidate, robustness, confirmation, operational readiness) is
    the authority for what may be promoted, and each stage must keep its
    blocking language. No test referenced it, so a softened or truncated ladder
    (e.g. dropping 'Failure blocks the performance claim', or the 95%
    block-bootstrap exclusion rule) could slip through unnoticed."""
    import json
    proto = json.loads(
        (ROOT / "research/protocols/unlevered_v1.json").read_text())
    pg = proto["promotion_gates"]
    assert len(pg) == 5, f"promotion ladder changed length: {len(pg)}"
    # gate-1 integrity language
    assert "ledger reconciles" in pg[0]
    assert "no leverage or funding violations" in pg[0]
    assert "Failure blocks the performance claim" in pg[0]
    # gate-2 historical-candidate numerical requirement + report-all-folds
    assert "report all folds" in pg[1].lower()
    assert "pareto" in pg[1].lower()
    # gate-3 robustness: doubled-cost + non-reversal + tail losses
    assert "doubled-cost gate" in pg[2]
    assert "do not reverse" in pg[2]
    # gate-4 confirmation: 95% block-bootstrap must exclude zero, else inconclusive
    assert "95% block-bootstrap" in pg[3]
    assert "exclude zero" in pg[3]
    assert "inconclusive" in pg[3]
    # gate-5 operational readiness: reconcile + stale/missed/restart/duplicate
    assert "reconcile" in pg[4]
    for must in ("stale data", "missed sessions", "restarts", "duplicate-order"):
        assert must in pg[4], f"gate-5 dropped {must!r}"


def test_config_count_within_trial_budget():
    """§7 "Model selection": reserve a maximum of 24 development
    configurations for the first study (excluding mechanical stress replays).
    The frontier replays the full registered set; if a change pushes it past
    the budget, the extra configs must be logged as a new registered family
    (or retired), not silently scored. Ties the live count to the protocol's
    trial_budget.max_development_configs, and pins that budget at 24."""
    import json
    proto = json.loads(
        (ROOT / "research/protocols/unlevered_v1.json").read_text())
    budget = proto["trial_budget"]["max_development_configs"]
    assert budget == 24, f"protocol trial budget drifted to {budget}"
    n = len(configs())
    assert n <= budget, \
        f"frontier replays {n} configs > trial budget {budget} (§7)"
    # the study actually used its full budget (20 configs + 4 B0 refs/aliases
    # accounting is not part of this count); guard against a silent shrink too
    assert n == 20, f"frontier config count moved off 20 -> {n} (redisclose)"


def test_b0_references_reconcile():
    """B0 bookkeeping references must match the published CAGRs
    (P3_BASELINES.md §B0). These are context indices, not gate candidates,
    but the consolidated frontier quotes them, so they are locked here."""
    panel = load_panel(end=END)
    b0 = b0_references(panel)
    assert set(b0) == set(PUBLISHED_B0_CAGR), \
        f"B0 set drift: {sorted(b0)} != {sorted(PUBLISHED_B0_CAGR)}"
    for name, expected in PUBLISHED_B0_CAGR.items():
        got = round(b0[name]["cagr"] * 100, 2)
        assert abs(got - expected) <= 0.01, \
            f"{name}: replay CAGR {got}% != published {expected}%"
    # The B0 table also publishes Sharpe and MaxDD; pin those too so a
    # reference-path change cannot stale the bookkeeping columns.
    for name, (sr_pub, dd_pub) in PUBLISHED_B0_SHARPE_DD.items():
        assert abs(b0[name]["sharpe"] - sr_pub) < 0.006, \
            f"{name}: replay Sharpe {b0[name]['sharpe']:.3f} != published {sr_pub}"
        assert abs(b0[name]["maxdd"] * 100 - dd_pub) < 0.06, \
            f"{name}: replay MaxDD {b0[name]['maxdd']*100:.1f}% != published {dd_pub}%"


def test_no_config_is_promotable_over_b4(replay):
    """§8 admission gate 2: no config materially beats the B4 control
    (>= +0.15 Sharpe, <= 0.5pp CAGR sacrifice, <= 1pp DD deterioration).
    The published result is 'none promotable' — the best Sharpe gain is
    A1[a-monthly] +0.125 < +0.15. This is a SEPARATE admission stage from the
    §1 joint gate, but the honest negative must stay locked: if a frozen-constant
    or runner change ever flips a config to promotable, the headline claim
    changes and must be redisclosed, not slip through a silent replay."""
    control = replay[GATE2_PROMOTION["control"]]
    promotable, best = [], None
    for label, m in replay.items():
        if label == GATE2_PROMOTION["control"]:
            continue
        pv = promotion_vs_control(m, control)
        if pv["checks"]["PROMOTABLE"]:
            promotable.append(label)
        if pv["d_sharpe"] is not None and (best is None or pv["d_sharpe"] > best[1]):
            best = (label, pv["d_sharpe"])
    assert promotable == [], f"unexpected gate-2 promotion(s): {promotable}"
    # the best Sharpe gain stays below the +0.15 bar (documented magnitude)
    assert best is not None and best[1] < GATE2_PROMOTION["sharpe_improvement_min"]
    assert best[0] == "A1[a-monthly]", f"best dSharpe config drifted to {best[0]}"
    assert 0.10 < best[1] < 0.15, f"best dSharpe {best[1]:.3f} moved off +0.125"

    # the threshold constants themselves must not be silently relaxed
    assert GATE2_PROMOTION["sharpe_improvement_min"] == 0.15
    assert GATE2_PROMOTION["cagr_sacrifice_max_pp"] == 0.5
    assert GATE2_PROMOTION["maxdd_deterioration_max_pp"] == 1.0


# ---------------- §8: matched static cash blend diagnostic ------------------

def test_matched_static_cash_blend_reconciles_h3_published_weight(replay):
    """Plan §8 (line 544-545): the matched static cash blend is an explanatory
    diagnostic. For A3[asymmetric], the MaxDD-matched cash weight must
    reconcile with the H3 record's published 53.0% static / 47.0% cash
    (P5_H3_COMBINED.md), proving the general diagnostic reproduces the
    pre-registered rejection test. The vol-matched blend must also match the
    candidate's realized volatility by construction."""
    panel = load_panel(end=END)
    b4 = replay[GATE2_PROMOTION["control"]]
    a3 = replay["A3[asymmetric]"]
    # replay dict holds metrics, not day paths -> rebuild the two paths
    b4_days = None
    a3_days = None
    for label, cfg in configs():
        if label == "B4":
            b4_days = run_strategy(panel, cfg)["days"]
        elif label == "A3[asymmetric]":
            a3_days = run_strategy(panel, cfg)["days"]
    assert b4_days and a3_days
    b = matched_static_cash_blend(panel, a3_days, b4_days)
    assert "error" not in b
    # w_dd = MaxDD-matched risky weight ~= published 53.0%
    assert abs(b["risky_weight_maxdd_matched"] - 0.53) < 0.02, \
        f"w_dd {b['risky_weight_maxdd_matched']:.3f} moved off the published 0.530"
    # vol-matched blend must hit the candidate's realized volatility
    # (blend_vol is metrics-rounded to 6 dp, candidate_vol is raw -> 1e-6 tol)
    assert abs(b["blend_vol"] - b["candidate_vol"]) < 1e-6
    # the diagnostic is flagged as explanatory, not an investable rule
    assert "not an investable selection rule" in b["note"]

    # The doc quotes the blend's CAGR / Sharpe / MaxDD at the MaxDD-matched
    # weight (3.00% / 0.363 / 12.16%), but matched_static_cash_blend reports
    # metrics at the VOL-matched weight. Rebuild the blend path at w_dd and
    # pin the published figures so a diagnostic change cannot stale the prose.
    from research.baselines.report import _nav_metrics
    w = b["risky_weight_maxdd_matched"]
    sessions = [d.session for d in a3_days]
    control_nav = {d.session: d.nav for d in b4_days}
    cand_nav = [d.nav for d in a3_days]
    r_static = [control_nav[sessions[i]] / control_nav[sessions[i - 1]] - 1.0
                for i in range(1, len(sessions))]
    nav = [cand_nav[0]]
    for r in r_static:
        nav.append(nav[-1] * (1.0 + w * r))
    bm = _nav_metrics(panel, sessions, nav)
    assert abs(bm["cagr"] * 100 - 3.00) < 0.005, f"blend CAGR {bm['cagr']*100:.2f}%"
    assert abs(bm["sharpe"] - 0.363) < 0.0006, f"blend Sharpe {bm['sharpe']:.3f}"
    assert abs(bm["maxdd"] * 100 - 12.16) < 0.005, f"blend MaxDD {bm['maxdd']*100:.2f}%"


def test_matched_static_cash_blend_clips_and_handles_flat_control():
    """A constant (zero-variance) control path must return an error, not a
    division blowup; and a candidate more volatile than the control clips
    w_vol at 1.0 (never leverages)."""
    panel = load_panel(end=END)
    sessions = panel.sessions[:50]
    from research.baselines.runner import DayRecord
    flat = [DayRecord(s, 100_000.0, 0.0, 0.0, panel.rf_daily[i], 100_000.0)
            for i, s in enumerate(panel.sessions)]
    # candidate: mild upward drift with noise via B0-SPY-like path is overkill;
    # use a synthetic candidate nav on the same sessions
    cand = [DayRecord(s, 100_000.0 * (1.0 + 0.0003 * i), 0.0, 0.0,
                      panel.rf_daily[i], 0.0)
            for i, s in enumerate(panel.sessions)]
    e = matched_static_cash_blend(panel, cand, flat)
    assert "error" in e and "zero return variance" in e["error"]
    # high-vol candidate vs low-vol control: w_vol clips to 1.0
    cand2 = [DayRecord(s, 100_000.0 * (1.0 + (0.02 if i % 2 else -0.02)), 0.0,
                       0.0, panel.rf_daily[i], 0.0)
             for i, s in enumerate(panel.sessions)]
    lowvol = [DayRecord(s, 100_000.0 * (1.0 + 0.001 * i), 0.0, 0.0,
                        panel.rf_daily[i], 0.0)
              for i, s in enumerate(panel.sessions)]
    b = matched_static_cash_blend(panel, cand2, lowvol)
    assert "error" not in b
    assert b["risky_weight_vol_matched"] == 1.0
    assert b["risky_weight_vol_matched_unclipped"] > 1.0


# ---------------- §8: thresholds cannot be met by mixing cases --------------

def test_gate_evaluation_cannot_mix_across_cases(replay):
    """§8: 'Numerical thresholds cannot be satisfied by mixing the best account
    size, cost case, fold, turnover definition, or portfolio variant.' The
    gate is a pure function of ONE config's whole-path metrics dict, so a pass
    cannot be assembled from different cases. Lock that structurally: a metric
    set that fails on any single gate must fail jointly, and flipping any one
    failing field to a cherry-picked best value while leaving the others as
    the same config's real values must still NOT pass unless that same config
    genuinely clears every gate. Also: every published config's gate flags
    must equal gate_status recomputed on that exact config's metrics dict."""
    for label, m in replay.items():
        g = m  # replay maps label -> metrics (see fixture)
        # recompute from the same single dict -> must match (no external mixing)
        got = gate_status(g)
        # joint flag is exactly the AND of the per-criterion flags
        per = [v for k, v in got.items() if k != "ALL_JOINT"]
        assert got["ALL_JOINT"] == all(per), \
            f"{label}: ALL_JOINT is not the conjunction of its own criteria"

    # a synthetic mix: take a real failing config, substitute ONE gate's best
    # value from another config — it must not thereby clear all gates.
    worst = dict(next(iter(replay.values())))
    # force three of five gates to fail clearly, one to pass
    bad = dict(worst, cagr=0.0, maxdd=0.99, turnover_annual_half_turn=9.0)
    g = gate_status(bad)
    assert g["ALL_JOINT"] is False
    # raising only one failing field (mixing in a favourable case) still fails
    mixed = dict(bad, cagr=0.5)   # great CAGR alone must not rescue the rest
    assert gate_status(mixed)["ALL_JOINT"] is False, \
        "mixing one favourable metric let the joint gate pass"


# ---------------- §8: all replays share one frozen window / cost model --------

def test_all_replay_entrypoints_use_the_same_frozen_window():
    """§8: 'All strategy comparisons use the same available dates, action
    handling, funding convention, actual price feeds and fee schedules.' Every
    artifact-producing replay must load the panel over the SAME frozen window.
    Most entrypoints pin load_panel(end=END); the stress grid calls
    load_panel() bare, which is only safe because load_panel's DEFAULT end
    happens to equal frontier.END. If those ever diverge, a replay would
    silently use a different window — so pin the default to END and require the
    entrypoints that build published artifacts to reference END."""
    import ast
    import inspect
    from research.baselines.panel import load_panel

    # the implicit default window must BE the frozen frontier window
    assert inspect.signature(load_panel).parameters["end"].default == END, \
        "load_panel default end drifted from frontier.END (silent window split)"

    # each artifact-producing entrypoint must reference END (not a bare window)
    for rel in ("research/baselines/frontier.py",
                "research/baselines/run_fold_report.py",
                "research/baselines/run_stat_evidence.py",
                "research/baselines/run_selector_null.py"):
        src = (ROOT / rel).read_text()
        assert "END" in src, f"{rel} does not reference the frozen END window"
        assert "load_panel(" in src


# ---------------- §8 P5: A3 fails promotion gate 2 (drawdown real, Sharpe not) --

def test_a3_asymmetric_fails_promotion_gate_two_and_reproduces():
    """Plan §8 promotion gate 2 / P5 A3 record: the H3 asymmetric risk budget
    (row 8, B4 + H3) gives a REAL drawdown improvement (−9.76pp MaxDD) that
    survives the cash-blend diagnostic, but FAILS gate 2 because the Sharpe
    improvement over B4 (+0.032) is far short of the required +0.15. This is
    the combined-hypothesis negative record; without a reproducing test a code
    drift could silently turn A3 into a promotable candidate. Pin the three
    gate-2 margins and the fail/pass/pass verdicts."""
    panel = load_panel(end=END)
    cfgs = dict(configs())
    res = {}
    for name in ("B4", "A3[asymmetric]"):
        r = run_strategy(panel, cfgs[name])
        res[name] = path_metrics(panel, r["days"], r["ledger"])
    b, a = res["B4"], res["A3[asymmetric]"]

    # published P5 margins: Sharpe +0.032, CAGR −0.02pp, MaxDD −9.76pp
    sharpe_gain = a["sharpe"] - b["sharpe"]
    cagr_pp = (a["cagr"] - b["cagr"]) * 100
    dd_pp = (a["maxdd"] - b["maxdd"]) * 100
    assert abs(sharpe_gain - 0.032) < 0.002, f"Sharpe gain drifted to {sharpe_gain:+.3f}"
    assert abs(cagr_pp - (-0.02)) < 0.05, f"CAGR margin drifted to {cagr_pp:+.2f}pp"
    assert abs(dd_pp - (-9.76)) < 0.05, f"MaxDD margin drifted to {dd_pp:+.2f}pp"

    # verdicts stay as published: Sharpe fail, CAGR pass, drawdown pass
    assert sharpe_gain < GATE2_PROMOTION["sharpe_improvement_min"], \
        "A3 Sharpe gain now clears gate 2 — the recorded fail flipped"
    assert cagr_pp >= -0.5 - 1e-9
    assert dd_pp <= 1.0 + 1e-9
    # and it must NOT be promotable overall
    assert gate_status(a)["ALL_JOINT"] is False

    # P5_H3_COMBINED.md also publishes A3[asymmetric]'s ABSOLUTE figures
    # (5.57% CAGR / 0.564 Sharpe / 12.16% MaxDD / 1.630 half-turn), not only the
    # margins; pin them so a metric change cannot silently stale the record.
    assert abs(a["cagr"] * 100 - 5.57) < 0.005, f"A3 CAGR {a['cagr']*100:.2f}%"
    assert abs(a["sharpe"] - 0.564) < 0.0006, f"A3 Sharpe {a['sharpe']:.3f}"
    assert abs(a["maxdd"] * 100 - 12.16) < 0.005, f"A3 MaxDD {a['maxdd']*100:.2f}%"
    assert abs(a["turnover_annual_half_turn"] - 1.630) < 0.0006, \
        f"A3 half-turn {a['turnover_annual_half_turn']:.3f}"


# ---------------- §7.6: registry restatement reconciles to pinned NAVs --------

def test_registry_restatement_reconciles_to_published_navs():
    """§7.6 append-only registry: the 2026-12-16 addendum restates each config's
    whole-path headline NAV. That file is the authoritative experiment record,
    but nothing tied its numbers back to the replay-pinned PUBLISHED_NAV — a
    hand edit or a partial restatement could desync the record from what the
    frozen runner actually produces. Pin every restated NAV string in the
    registry to the PUBLISHED_NAV the replay tests already enforce."""
    reg = (ROOT / "research/registries/data_exposure_v1.md").read_text()
    flat = " ".join(reg.split())
    # restated NAV -> the label whose PUBLISHED_NAV it must equal
    restated = {
        "321286": 321286, "248939": 248939, "232359": 232359,
        "236570": 236570, "285330": 285330,
    }
    for comma_form in ("$321,286", "$248,939", "$232,359", "$236,570",
                       "$285,330"):
        assert comma_form in flat, f"registry dropped restated NAV {comma_form}"
    pinned = set(PUBLISHED_NAV.values())
    for v in restated.values():
        assert v in pinned, \
            f"registry restates NAV {v} that no replay test pins"
    # the append-only rule and the unchanged-trial-budget claim stay stated
    assert "Append-only" in reg
    assert "0/20 configs" in flat


def test_protocol_freeze_verifies_green():
    """§9 P0 'Freeze study' completion evidence: immutable hashes, targets/
    cutoffs/model budget recorded. verify_freeze.py is the P0 lock, but nothing
    ever invoked it — a drifted protocol/manifest/seal would only be caught by
    a human remembering to run it. Invoke main() here and assert GREEN, so a
    sealed-file drift, a lowered trial budget, or a moved T0 fails the suite."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "verify_freeze",
        ROOT / "research" / "protocols" / "verify_freeze.py")
    vf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vf)
    vf.FAILURES.clear()          # module-level list; reset before the run
    rc = vf.main()
    assert rc == 0, f"FREEZE VERIFY not GREEN: {vf.FAILURES}"


# ---------------- FRONTIER.md published table (all 20 configs) --------------

# FRONTIER.md's table labels that are display aliases of a replay config.
_FRONTIER_LABEL_ALIAS = {"A4 (=H3-asym)": "A4"}


def _parse_frontier_table():
    """Parse FRONTIER.md's per-config table into {config: row dict of raw
    strings}. Fails loudly if the table header/rows are missing so the lock
    cannot pass on an empty parse."""
    text = (ROOT / "research/baselines/FRONTIER.md").read_text()
    lines = text.splitlines()
    rows = {}
    started = False
    for line in lines:
        if line.startswith("| config | NAV end"):
            started = True
            continue
        if not started:
            continue
        if line.startswith("|---"):
            continue
        if not line.startswith("| "):
            break
        cells = [c.strip() for c in line.strip("|").split("|")]
        label = cells[0]
        rows[label] = {
            "nav": cells[1], "cagr": cells[2], "sharpe": cells[3],
            "maxdd": cells[4], "ht": cells[5], "r252": cells[6],
            "gate2": cells[7],
        }
    assert len(rows) == 20, f"FRONTIER.md table parsed {len(rows)} rows, want 20"
    return rows


@pytest.mark.parametrize("label", sorted(set(_parse_frontier_table())))
def test_frontier_md_table_row_matches_replay(replay, label):
    """FRONTIER.md publishes a per-config row (NAV / CAGR / Sharpe / MaxDD /
    ann.ht / r252 / gate2) for every registered config — the headline frontier
    artifact. Nothing pinned those columns to the replay (only PUBLISHED_NAV
    NAVs were locked elsewhere). Parse the doc and reconcile each row to the
    live replay, so a metric/gate change can't silently stale the published
    frontier table."""
    row = _parse_frontier_table()[label]
    key = _FRONTIER_LABEL_ALIAS.get(label, label)
    assert key in replay, f"FRONTIER.md row {label!r} has no replay config"
    m = replay[key]
    nav = int(row["nav"].replace("$", "").replace(",", ""))
    assert abs(round(m["nav_end"]) - nav) <= 1, f"{label}: NAV {m['nav_end']:,.0f} != {nav}"
    cagr = float(row["cagr"].rstrip("%"))
    assert abs(m["cagr"] * 100 - cagr) < 0.005, f"{label}: CAGR {m['cagr']*100:.2f}% != {cagr}%"
    sharpe = float(row["sharpe"])
    assert abs(m["sharpe"] - sharpe) < 0.0006, f"{label}: Sharpe {m['sharpe']:.3f} != {sharpe}"
    maxdd = float(row["maxdd"].rstrip("%"))
    assert abs(m["maxdd"] * 100 - maxdd) < 0.005, f"{label}: MaxDD {m['maxdd']*100:.2f}% != {maxdd}%"
    ht = float(row["ht"])
    assert abs(m["turnover_annual_half_turn"] - ht) < 0.0006, \
        f"{label}: ann.ht {m['turnover_annual_half_turn']:.3f} != {ht}"
    r252 = float(row["r252"])
    assert abs(m["rolling_252_half_turn_max"] - r252) < 0.0006, \
        f"{label}: r252 {m['rolling_252_half_turn_max']:.3f} != {r252}"
    gate2_txt = row["gate2"]
    passed = gate_status(m)["ALL_JOINT"]
    assert (gate2_txt == "pass") == passed, \
        f"{label}: gate2 column says {gate2_txt!r} but replay ALL_JOINT={passed}"


# P4_CONTROLLERS.md §"arm results": the trades and median-FIFO-hold columns
# (label -> (trades, median_hold_days)). Verified to reproduce today
# (uniform 231/547d, fixed-bands 234/274d, persistence 303/306d; fixed-bands
# median is 273.5, published as the rounded 274d).
PUBLISHED_P4_TRADES_HOLD = {
    "A2[uniform]":     (231, 547),
    "A2[fixed-bands]": (234, 274),
    "A2[persistence]": (303, 306),
}


@pytest.mark.parametrize("label", sorted(PUBLISHED_P4_TRADES_HOLD))
def test_published_p4_arm_trades_and_hold_reconcile(label):
    """Pin the trades and median-FIFO-hold columns of the P4 arm table (the
    replay fixture drops ledger fills, so replay directly). A cost, budget or
    FIFO-matching change would move these without touching the metric columns
    the other P4 lock already covers."""
    import statistics
    from research.controllers.h2_budget import fifo_holding_times
    trades_pub, hold_pub = PUBLISHED_P4_TRADES_HOLD[label]
    panel = load_panel(end=END)
    r = run_strategy(panel, dict(configs())[label])
    ntr = sum(1 for f in r["ledger"].fills if f.shares_filled > 0)
    assert ntr == trades_pub, f"{label}: trades {ntr} != published {trades_pub}"
    holds = [d for v in fifo_holding_times(r["ledger"]).values() for d in v]
    assert holds, f"{label}: no realized FIFO holding times"
    med = statistics.median(holds)
    assert abs(med - hold_pub) <= 1.0, \
        f"{label}: median FIFO hold {med} != published {hold_pub}d"


# P5_H3_COMBINED.md §"A4 leave-one-out": full A4 + three loo variants, as
# published: label -> (cagr_pct, sharpe, maxdd_pct, half_turn, roll252_max).
# All verified to reproduce exactly against the replay.
PUBLISHED_P5_A4_LOO = {
    "A4":              (5.57, 0.564, 12.16, 1.630, 4.601),
    "A4-loo-vol":      (5.09, 0.447, 15.22, 1.416, 5.360),
    "A4-loo-dd":       (5.71, 0.544, 18.35, 0.622, 3.361),
    "A4-loo-monitor":  (5.19, 0.542, 11.39, 1.399, 3.487),
}


@pytest.mark.parametrize("label,expected", sorted(PUBLISHED_P5_A4_LOO.items()))
def test_published_p5_a4_loo_table_reconciles(replay, label, expected):
    """P5_H3_COMBINED.md's A4 leave-one-out table isolates each component's
    marginal contribution; the reader quotes these to attribute the drawdown
    work. Pin CAGR / Sharpe / MaxDD / half-turn / roll-252 to the replay so a
    component change cannot silently rewrite the ablation story."""
    cagr_pct, sharpe, maxdd_pct, half_turn, roll252 = expected
    m = replay[label]
    assert abs(m["cagr"] * 100 - cagr_pct) < 0.005, \
        f"{label}: CAGR {m['cagr']*100:.2f}% != published {cagr_pct}%"
    assert abs(m["sharpe"] - sharpe) < 0.0006, \
        f"{label}: Sharpe {m['sharpe']:.3f} != published {sharpe}"
    assert abs(m["maxdd"] * 100 - maxdd_pct) < 0.005, \
        f"{label}: MaxDD {m['maxdd']*100:.2f}% != published {maxdd_pct}%"
    assert abs(m["turnover_annual_half_turn"] - half_turn) < 0.0006, \
        f"{label}: half-turn {m['turnover_annual_half_turn']:.3f} != published {half_turn}"
    assert abs(m["rolling_252_half_turn_max"] - roll252) < 0.0006, \
        f"{label}: roll252 {m['rolling_252_half_turn_max']:.3f} != published {roll252}"


# P3_BASELINES.md §"Whole-path results": the trades / total-costs / gross-exp
# columns (label -> (trades, cost_total_usd, gross_exp_max)). Verified to
# reproduce: total cost is ledger.cost_total (already includes commissions;
# the doc's "market costs" split is cost_total - commission_total).
PUBLISHED_P3_TRADES_COSTS = {
    "B1":        (31, 178,  1.000),
    "B2":        (437, 4934, 1.000),
    "B3-minvar": (117, 477,  1.000),
    "B3-ivvol":  (63, 276,  1.000),
}


@pytest.mark.parametrize("label", sorted(PUBLISHED_P3_TRADES_COSTS))
def test_published_p3_trades_and_cost_columns_reconcile(label):
    """Pin the trades / total-cost / gross-exposure columns of the P3 whole-path
    table (the metric columns are locked by test_published_p3_table_columns_
    reconcile). A cost model or commission-rule change moves these without
    touching the metrics, silently staling the published cost figures."""
    trades_pub, cost_pub, gross_pub = PUBLISHED_P3_TRADES_COSTS[label]
    panel = load_panel(end=END)
    r = run_strategy(panel, dict(configs())[label])
    ntr = sum(1 for f in r["ledger"].fills if f.shares_filled > 0)
    assert ntr == trades_pub, f"{label}: trades {ntr} != published {trades_pub}"
    # round to the published whole-dollar precision
    assert round(r["ledger"].cost_total) == cost_pub, \
        f"{label}: total cost {r['ledger'].cost_total:.2f} != published ${cost_pub}"
    ge = max(d.gross_exposure for d in r["days"])
    # published to 3 dp (actual max gross sits just below 1.0, e.g. 0.99977)
    assert abs(ge - gross_pub) < 0.0005, f"{label}: gross_exp_max {ge:.3f} != {gross_pub}"


# P4_CONTROLLERS.md §"H1 arms (a)-(d)" comparison table: the trades column for
# the four A1 (H1 hold-rule) arms, as published. Verified to reproduce.
PUBLISHED_P4_A1_TRADES = {
    "A1[a-monthly]":    633,
    "A1[b-cost-band]":  236,
    "A1[c-error-band]":  90,
    "A1[d-full]":        61,
}


@pytest.mark.parametrize("label", sorted(PUBLISHED_P4_A1_TRADES))
def test_published_p4_a1_arm_trade_counts_reconcile(label):
    """The (a)-(d) H1 ablation trades column (633/236/90/61) is not covered by
    the metric/NAV locks; a hold-rule or settlement change moves trade counts
    without touching the metrics, silently staling the table that decides the
    H1 refutation."""
    panel = load_panel(end=END)
    r = run_strategy(panel, dict(configs())[label])
    ntr = sum(1 for f in r["ledger"].fills if f.shares_filled > 0)
    assert ntr == PUBLISHED_P4_A1_TRADES[label], \
        f"{label}: trades {ntr} != published {PUBLISHED_P4_A1_TRADES[label]}"


# P4_CONTROLLERS.md §"Pre-registered ablation verdict (d) vs (b)" publishes
# per-fold medians over the 16 development folds: half-turn -3.4%, CAGR
# +1.06pp, MaxDD -0.61pp, with counts (7/16 folds <= -20% turnover, 12/16 CAGR
# within -0.5pp, 11/16 MaxDD within +1pp). Also the persistence arm's MaxDD
# profile is quoted as 9.37% in the A3 verdict prose. Pin both so a hold-rule
# or fold-window change cannot silent-stale the refutation argument.
P4_FOLD_MEDIANS = {"ht_pct": -3.4, "cagr_pp": 1.06, "dd_pp": -0.61}
P4_FOLD_COUNTS = {"ht_le_20pct": 7, "cagr_within_0p5pp": 12, "dd_within_1pp": 11}


def test_published_p4_fold_medians_reconcile():
    """Recompute the (d)-vs-(b) per-fold medians from the frozen fold report
    and pin the published values + counts."""
    import statistics
    fold_report = ROOT / "research/baselines/FOLD_REPORT.json"
    cfg = json.loads(fold_report.read_text())["configs"]
    b = cfg["A1[b-cost-band]"]
    d = cfg["A1[d-full]"]
    hp, cg, dd = [], [], []
    for fb, fd in zip(b, d):
        assert fb["fold"] == fd["fold"]
        htb = fb["turnover_annual_half_turn"]
        htd = fd["turnover_annual_half_turn"]
        hp.append((htd - htb) / htb * 100.0 if htb else float("nan"))
        cg.append((fd["cagr"] - fb["cagr"]) * 100.0)
        dd.append((fd["maxdd"] - fb["maxdd"]) * 100.0)
    assert len(hp) == 16, f"expected 16 folds, got {len(hp)}"
    assert abs(statistics.median(hp) - P4_FOLD_MEDIANS["ht_pct"]) < 0.05, \
        f"median half-turn {statistics.median(hp):.2f}% != -3.4%"
    assert abs(statistics.median(cg) - P4_FOLD_MEDIANS["cagr_pp"]) < 0.01, \
        f"median CAGR {statistics.median(cg):+.2f}pp != +1.06pp"
    assert abs(statistics.median(dd) - P4_FOLD_MEDIANS["dd_pp"]) < 0.01, \
        f"median MaxDD {statistics.median(dd):+.2f}pp != -0.61pp"
    assert sum(1 for x in hp if x <= -20) == P4_FOLD_COUNTS["ht_le_20pct"]
    assert sum(1 for x in cg if x >= -0.5) == P4_FOLD_COUNTS["cagr_within_0p5pp"]
    assert sum(1 for x in dd if x <= 1) == P4_FOLD_COUNTS["dd_within_1pp"]


def test_published_p4_persistence_maxdd_reconciles(replay):
    """The A3 verdict prose quotes persistence's MaxDD profile as 9.37% (it was
    stale at 10.61% pre-correction); pin it to the replay so the two can never
    diverge again."""
    m = replay["A2[persistence]"]
    assert abs(m["maxdd"] * 100 - 9.37) < 0.005, \
        f"A2[persistence] MaxDD {m['maxdd']*100:.2f}% != published 9.37%"


# P5_H3_COMBINED.md §6.3 stress/delay table (restated 2026-12-17 on the
# post-2026-12-15 dividend-restatement panel): mechanical replays on B4 and
# A4-loo-monitor. stress -> {path: (cagr_pct, maxdd_pct, sharpe)}. Reproduces
# exactly via the same generator wiring as .tmp/p5_stress.py (+ the delay cell
# patches settlement_days +1 in both ledger and runner modules).
P5_STRESS = {
    "costs-2x": {"B4": (5.58, 21.91, 0.531), "A4-loo-monitor": (5.17, 11.52, 0.541)},
    "costs-3x": {"B4": (5.60, 21.90, 0.533), "A4-loo-monitor": (4.91, 11.56, 0.509)},
    "delay-1":  {"B4": (5.60, 21.89, 0.534), "A4-loo-monitor": (5.10, 11.20, 0.536)},
    "account-10000":   {"B4": (4.67, 22.68, 0.420), "A4-loo-monitor": (5.68, 11.50, 0.600)},
    "account-25000":   {"B4": (4.90, 22.32, 0.449), "A4-loo-monitor": (5.24, 11.58, 0.540)},
    "account-1000000": {"B4": (5.87, 22.14, 0.574), "A4-loo-monitor": (5.30, 12.81, 0.560)},
}

_P5_STRESS_COST_OVERRIDES = {
    "costs-2x": dict(half_spread=0.0004, extra_slippage=0.0004,
                     impact_coeff=2.0, max_participation=0.001),
    "costs-3x": dict(half_spread=0.0006, extra_slippage=0.0006,
                     impact_coeff=3.0, max_participation=0.001),
}
_P5_STRESS_ACCOUNT = {"account-10000": 10_000.0, "account-25000": 25_000.0,
                      "account-1000000": 1_000_000.0}


def _p5_stress_metrics(panel, name):
    """Rebuild the two §6.3 paths for one stress cell, exactly as the P5
    generator does (H1Controller b-cost-band for B4; a4_combined A4-loo-
    monitor), returning {path: (cagr_pct, maxdd_pct, sharpe)}."""
    from research.baselines.runner import BASE_COSTS, RunConfig
    from research.controllers import a4_combined
    from research.controllers.h1_hold import H1Controller

    def run(ctrl, label, costs=None, acct=100_000.0):
        cfg = RunConfig(strategy=label, controller=ctrl,
                        costs=costs or dict(BASE_COSTS), account_size=acct)
        r = run_strategy(panel, cfg)
        m = path_metrics(panel, r["days"], r["ledger"])
        return m["cagr"] * 100.0, m["maxdd"] * 100.0, m["sharpe"]

    costs = _P5_STRESS_COST_OVERRIDES.get(name)
    acct = _P5_STRESS_ACCOUNT.get(name, 100_000.0)
    return {
        "B4": run(H1Controller("b-cost-band"), f"B4-{name}", costs, acct),
        "A4-loo-monitor": run(a4_combined.build("A4-loo-monitor"),
                              f"A4m-{name}", costs, acct),
    }


@pytest.mark.parametrize("name", sorted(k for k in P5_STRESS if k != "delay-1"))
def test_published_p5_stress_table_reconciles(name):
    """Pin P5 §6.3 cost/account-size stress cells (B4 + A4-loo-monitor CAGR/DD/SR)."""
    panel = load_panel(end=END)
    got = _p5_stress_metrics(panel, name)
    for path, (cagr_pub, dd_pub, sr_pub) in P5_STRESS[name].items():
        cagr, dd, sr = got[path]
        assert abs(cagr - cagr_pub) < 0.005, f"{name}/{path}: CAGR {cagr:.2f}% != {cagr_pub}%"
        assert abs(dd - dd_pub) < 0.005, f"{name}/{path}: MaxDD {dd:.2f}% != {dd_pub}%"
        assert abs(sr - sr_pub) < 0.0006, f"{name}/{path}: Sharpe {sr:.3f} != {sr_pub}"


def test_published_p5_delay_cell_reconciles(monkeypatch):
    """Pin the +1-session execution-delay cell. The generator shifts every
    order's fill one session later by patching settlement_days +1 in BOTH the
    ledger and the runner modules (the runner imported it at module load)."""
    import research.baselines.runner as runner_mod
    import research.execution.ledger as ledger_mod
    panel = load_panel(end=END)
    orig = ledger_mod.settlement_days

    def delayed(d):
        return orig(d) + 1

    monkeypatch.setattr(ledger_mod, "settlement_days", delayed)
    monkeypatch.setattr(runner_mod, "settlement_days", delayed, raising=False)
    got = _p5_stress_metrics(panel, "delay-1")
    for path, (cagr_pub, dd_pub, sr_pub) in P5_STRESS["delay-1"].items():
        cagr, dd, sr = got[path]
        assert abs(cagr - cagr_pub) < 0.005, f"delay-1/{path}: CAGR {cagr:.2f}% != {cagr_pub}%"
        assert abs(dd - dd_pub) < 0.005, f"delay-1/{path}: MaxDD {dd:.2f}% != {dd_pub}%"
        assert abs(sr - sr_pub) < 0.0006, f"delay-1/{path}: Sharpe {sr:.3f} != {sr_pub}"


# P5_H3_COMBINED.md §"2020/2022 slices": the time-underwater sentence (static
# 669 sessions / 90.3%, asymmetric 650 / 89.4%) IS computed on the current
# panel even though the adjacent slice CAGR/Sharpe rows are vintage-stale.
# Pin it so the "trims depth, not duration" claim stays anchored.
P5_UNDERWATER = {"B4": (669, 90.3), "A3[asymmetric]": (650, 89.4)}


@pytest.mark.parametrize("label", sorted(P5_UNDERWATER))
def test_published_p5_time_underwater_reconciles(replay, label):
    """Pin longest underwater run + fraction for the two arms the P5 record
    quotes. These reproduce on the current panel (unlike the slice table)."""
    longest_pub, frac_pub = P5_UNDERWATER[label]
    m = replay[label]
    assert m["underwater_longest_sessions"] == longest_pub, \
        f"{label}: longest underwater {m['underwater_longest_sessions']} != {longest_pub}"
    assert abs(m["underwater_fraction"] * 100 - frac_pub) < 0.06, \
        f"{label}: underwater fraction {m['underwater_fraction']*100:.1f}% != {frac_pub}%"
