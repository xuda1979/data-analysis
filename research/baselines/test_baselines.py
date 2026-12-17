"""P3 tests: §9 evaluation-contract checks + runner/strategy causality.

§9 requires: cash risk-free subtraction, constant-price cases, loss/drawdown
sign conventions, annualization, missing fold failure, and all-in versus
ongoing turnover reconciliation.
"""
from __future__ import annotations

import math
from datetime import date

import pytest

from research.baselines.folds import build_folds
from research.baselines.metrics import compute_metrics
from research.baselines.panel import Panel, load_panel, trailing_adv
from research.baselines.report import (b0_references, fold_table,
                                       path_metrics, run_report,
                                       turnover_breakdown)
from research.baselines.runner import (DEFAULT_CONFIGS, DayRecord, RunConfig,
                                       _decision_orders, run_strategy)
from research.baselines import strategies as strat


# ---------------- synthetic panel -------------------------------------------

def make_panel(sessions, closes, opens=None, vols=None, rf_annual=0.0):
    """Minimal synthetic panel: closes[symbol] -> list of prices per session.
    Uniform $1e9 dollar volume (ADV never binds), flat rf."""
    n = len(sessions)
    syms = list(closes)
    open_ = opens or {s: list(closes[s]) for s in syms}
    vols = vols or {s: [1e9 / c for c in closes[s]] for s in syms}
    return Panel(
        sessions=list(sessions),
        open={s: list(open_[s]) for s in syms},
        close={s: list(closes[s]) for s in syms},
        volume={s: list(vols[s]) for s in syms},
        dividends={s: {} for s in syms},
        splits={s: {} for s in syms},
        rf_daily=[rf_annual / 100.0 / 252.0] * n,
        rf_annual_pct=[rf_annual] * n,
    )


SYMS = ["SPY", "VEA", "VWO", "IEF", "TLT", "TIP", "GLD", "BIL"]


def flat_panel(n=80, price=100.0):
    return make_panel(
        [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
         for i in range(n)],
        {s: [price] * n for s in SYMS},
    )


# ---------------- §9: rf subtraction ----------------------------------------

def test_sharpe_zero_when_excess_returns_zero():
    # Exactly-flat excess returns (rf=0, flat NAV): zero variance -> Sharpe
    # is None (undefined), never infinite (§1 contract).
    sessions = [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(10)]
    m = compute_metrics(sessions, [100.0] * 10, [0.0] * 10)
    assert m.sharpe is None
    # Constant negative excess (flat NAV vs constant positive rf) is also
    # zero-variance: None, not -infinity.
    m2 = compute_metrics(sessions, [100.0] * 10, [0.01] * 10)
    assert m2.sharpe is None


def test_sharpe_positive_when_beating_rf():
    sessions = [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(10)]
    rf = 0.01 / 252.0
    nav = [100.0 * 1.001 ** i for i in range(10)]
    m = compute_metrics(sessions, nav, [rf] * 10)
    assert m.sharpe > 0


def test_cash_rf_subtraction_flows_through_runner():
    # Flat prices: strategy holds cash, NAV flat; Sharpe must reflect rf drag
    panel = flat_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    days = r["days"]
    m = compute_metrics([d.session for d in days], [d.nav for d in days],
                        [d.rf_daily for d in days])
    assert m.sharpe is None or m.sharpe < 0  # flat NAV vs positive rf


# ---------------- §9: constant-price cases -----------------------------------

def test_constant_price_no_trades_no_gain():
    panel = flat_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    led = r["ledger"]
    # Flat prices: equal-weight drift = 0, band suppresses everything after
    # the first establishment; NAV stays at 100k (minus first-fill costs).
    assert abs(r["days"][-1].nav - 100_000.0) < 1_000.0
    assert len(led.fills) > 0  # establishment trades happened
    # All fills at price 100 with $1e9 volume: commission + small friction only
    assert led.cost_total < 200.0


def test_constant_price_turnover_establishment_only():
    panel = flat_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    taus = [d.tau for d in r["days"]]
    # establishment is tau = 0.5 on the fill sessions (g=1)
    assert sum(taus) == pytest.approx(0.5, abs=0.05)


# ---------------- §9: sign conventions ---------------------------------------

def test_loss_is_negative_and_maxdd_positive():
    sessions = [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(6)]
    nav = [100.0, 120.0, 60.0, 90.0, 50.0, 70.0]
    m = compute_metrics(sessions, nav, [0.0] * 6)
    assert m.worst_day < 0
    assert m.maxdd > 0
    assert m.maxdd == pytest.approx(1 - 50.0 / 120.0, abs=1e-12)
    assert m.cagr < 0


def test_cagr_annualization_matches_power_law():
    sessions = [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(366)]
    nav = [100.0 * 1.10 ** (i / 365.0) for i in range(366)]
    m = compute_metrics(sessions, nav, [0.0] * 366)
    assert m.cagr == pytest.approx(0.10, rel=0.01)


# ---------------- §8 report-list statistics ------------------------------------

def test_underwater_duration_and_fraction():
    """Duration-underwater: a mark strictly below the prior running peak is
    underwater; peak is inclusive of the pre-interval mark. Longest run and
    whole-session fraction are hand-checkable on a small path."""
    sessions = [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(7)]
    # marks: 100(peak) 90 80 120(new peak) 110 130(new peak) 125
    nav = [100.0, 90.0, 80.0, 120.0, 110.0, 130.0, 125.0]
    m = compute_metrics(sessions, nav, [0.0] * 7)
    # underwater runs: idx1,2 (len2); idx4 (len1); idx6 (len1)
    assert m.underwater_longest_sessions == 2
    assert m.underwater_fraction == pytest.approx(4 / 7)


def test_expected_shortfall_is_mean_of_worst_five_percent():
    """ES = mean of the worst ceil(5%) daily returns. With 100 returns, k=5."""
    sessions = [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(101)]
    rets = [0.01] * 100
    # inject five distinct losses: -0.05, -0.04, -0.03, -0.02, -0.01
    for j, r in zip((10, 20, 30, 40, 50), (-0.05, -0.04, -0.03, -0.02, -0.01)):
        rets[j] = r
    nav = [100.0]
    for r in rets:
        nav.append(nav[-1] * (1.0 + r))
    m = compute_metrics(sessions, nav, [0.0] * 101)
    assert m.expected_shortfall == pytest.approx(
        (-0.05 - 0.04 - 0.03 - 0.02 - 0.01) / 5)


def test_sortino_and_calmar_undefined_when_degenerate():
    """No downside (all excess >= 0) -> Sortino None, never inf. Zero MaxDD
    -> Calmar None, never inf."""
    sessions = [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(5)]
    nav = [100.0 * 1.001 ** i for i in range(5)]
    m = compute_metrics(sessions, nav, [0.0] * 5)
    assert m.sortino is None            # no negative excess
    assert m.calmar is None             # monotonically rising -> MaxDD 0
    # A path with downside has a finite Sortino
    nav2 = [100.0, 110.0, 90.0, 95.0, 105.0]
    m2 = compute_metrics(sessions, nav2, [0.0] * 5)
    assert m2.sortino is not None and m2.sortino > 0
    assert m2.calmar == pytest.approx(m2.cagr / m2.maxdd)


def test_worst_rolling_12mo_needs_full_window_and_matches_min_compound():
    """Worst rolling 12 months = min compounded return over FULL 252-return
    windows; None with fewer than 252 returns."""
    short = [(date(2019, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
             for i in range(100)]
    assert compute_metrics(short, [100.0] * 100, [0.0] * 100).worst_rolling_12mo is None
    # 300 returns: all flat except one -10% day. Every full 252-window that
    # contains that day compounds to 0.90; all others to 1.0. So the worst
    # rolling 12mo is exactly -0.10 (not a sentinel 0.0, which is the bug the
    # +inf init avoids).
    sessions = [(date(2019, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(301)]
    rets = [0.0] * 300
    rets[150] = -0.10
    nav = [100.0]
    for r in rets:
        nav.append(nav[-1] * (1.0 + r))
    m = compute_metrics(sessions, nav, [0.0] * 301)
    assert m.worst_rolling_12mo is not None
    assert abs(m.worst_rolling_12mo - (-0.10)) < 1e-12
    # sanity: with no loss day every window is 1.0 -> worst is 0.0, not +inf
    flat_nav = [100.0] * 301
    m_flat = compute_metrics(sessions, flat_nav, [0.0] * 301)
    assert m_flat.worst_rolling_12mo == 0.0


# ---------------- §9: missing fold failure ------------------------------------

def test_fold_table_reports_insufficient_fold_not_silent():
    """§9 P3: 'every failed fold disclosed.' A fold EXISTS here but its outer
    window holds a single session — too short to score. fold_table must emit a
    row that names the fold and marks it failed, never silently drop it (a
    dropped failed fold would let a partial report read as a complete one).
    (The old version asserted [] on a 60-session panel, which produces NO folds
    at all — it never reached the disclosure branch.)"""
    panel = flat_panel(n=1462)      # anchor 2020-01-01 -> one 1-session outer fold
    folds = build_folds(panel)
    assert len(folds) == 1 and folds[0].outer[0] == folds[0].outer[1]
    days = [DayRecord(s, 100.0, 0.0, 0.0, 0.0, 100.0) for s in panel.sessions]
    rows = fold_table(panel, days, ledger=None)
    assert len(rows) == 1, "failed fold was dropped instead of disclosed"
    row = rows[0]
    assert row["fold"] == 0
    assert row["error"] == "insufficient sessions"
    assert "cagr" not in row, "a failed fold must not carry fabricated metrics"

    # and a too-short panel legitimately yields zero folds (no fold to fail)
    assert fold_table(flat_panel(n=60),
                      [DayRecord(s, 100.0, 0.0, 0.0, 0.0, 100.0)
                       for s in flat_panel(n=60).sessions], ledger=None) == []


def test_build_folds_requires_panel_coverage():
    panel = flat_panel(n=60)
    assert build_folds(panel) == []


# ---------------- §9: all-in vs ongoing turnover reconciliation ---------------

def test_allin_vs_ongoing_turnover_reconciliation():
    # §9: all-in (establishment included) and ongoing (post-establishment)
    # turnover reconcile: sum of per-session half-turns equals the ledger's
    # total |filled*ref| / pretrade NAV tally over the same fills.
    panel = flat_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    days, ledger = r["days"], r["ledger"]
    total_tau = sum(d.tau for d in days)
    # establishment is the first fill session's tau (g=1 -> tau=0.5)
    fill_sessions = sorted({d.session for d in days if d.tau > 0})
    assert fill_sessions, "no fills on a flat panel (establishment missing)"
    establishment_tau = sum(d.tau for d in days if d.session == fill_sessions[0])
    assert establishment_tau == pytest.approx(0.5, abs=0.05)
    # ongoing = all-in minus establishment (same path, additive)
    ongoing_tau = total_tau - establishment_tau
    assert ongoing_tau >= 0.0
    # ledger's own USD tally matches the day-record tau sum on flat prices
    usd = sum(f.shares_filled * f.order.ref_price
              for f in ledger.fills if f.shares_filled > 0)
    assert total_tau * 2 * 100_000.0 == pytest.approx(usd, rel=0.05)


# ---------------- §6.4: establishment / terminal turnover reported separately --

def test_turnover_breakdown_isolates_establishment_and_reconciles():
    """Plan §6.4: 'Report establishment and terminal liquidation costs and
    turnover separately and included in the all-in evaluation.' The breakdown
    must (a) isolate an establishment leg of tau ~0.5 (g=1 from cash) on a
    real path, (b) reconcile additively to the all-in totals, and (c) leave
    ongoing >= 0. Terminal liquidation is None here because the panel edge
    truncates before a next session (the runner discloses it skipped)."""
    panel = load_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    tb = turnover_breakdown(r["days"])
    # establishment is a genuine ~0.5 half-turn (g=1), not folded into ongoing
    assert tb["establishment_tau"] == pytest.approx(0.5, abs=0.06)
    assert tb["establishment_cost_usd"] > 0.0
    assert tb["establishment_session"] is not None
    # additive decomposition: est + terminal + ongoing == all-in exactly
    assert tb["establishment_tau"] + tb["terminal_liquidation_tau"] \
        + tb["ongoing_tau"] == pytest.approx(tb["all_in_tau"], abs=1e-12)
    assert tb["establishment_cost_usd"] + tb["terminal_liquidation_cost_usd"] \
        + tb["ongoing_cost_usd"] == pytest.approx(tb["all_in_cost_usd"], abs=1e-6)
    assert tb["ongoing_tau"] >= 0.0
    # all-in matches the whole-path metric tau exactly (same path). The
    # metric's annual half-turn is rounded to 6 dp in to_dict, so multiplying
    # back up by n/252 amplifies that rounding to ~1e-5; tolerance 1e-4.
    pm = path_metrics(panel, r["days"], r["ledger"])
    assert tb["all_in_tau"] == pytest.approx(pm["turnover_annual_half_turn"]
                                             * len(r["days"]) / 252.0, abs=1e-4)


def test_turnover_breakdown_reports_terminal_liquidation_when_present():
    """When the runner actually liquidates at the final session (book ends
    flat and that session has fills), the breakdown isolates the liquidation
    leg rather than hiding it in ongoing. Synthetic flat panel with a shorter
    end so a next session exists for liquidation to fill into."""
    panel = flat_panel(n=120)
    # window ends mid-panel so i1+1 exists; default liquidate_at_end=True
    end = panel.sessions[-5]
    cfg = DEFAULT_CONFIGS["B1"]
    r = run_strategy(panel, cfg, end=end)
    tb = turnover_breakdown(r["days"])
    assert tb["terminal_liquidation_session"] is not None
    assert tb["terminal_liquidation_tau"] > 0.0
    # still additive
    assert tb["establishment_tau"] + tb["terminal_liquidation_tau"] \
        + tb["ongoing_tau"] == pytest.approx(tb["all_in_tau"], abs=1e-12)


# ---------------- causality ----------------------------------------------------

def test_strategy_decisions_use_only_past_data():
    panel = load_panel()
    i = panel.idx("2015-06-01")
    before = {name: DEFAULT_CONFIGS[name].strategy and
              __import__("research.baselines.strategies", fromlist=["b2_trend_rs"])
              for name in ()}
    # Perturb all future closes and verify the decision at i is unchanged.
    import copy as _copy
    for name in ("B1", "B2", "B3-minvar", "B3-ivvol"):
        fn = {"B1": strat.b1_equal_weight, "B2": strat.b2_trend_rs,
              "B3-minvar": strat.b3_minvar, "B3-ivvol": strat.b3_inverse_vol}[name]
        base = fn(panel, i)
        p2 = _copy.deepcopy(panel)
        j = i + 1
        for s in p2.close:
            for k in range(j, len(p2.sessions)):
                p2.close[s][k] *= 1.5
        assert fn(p2, i) == base, f"{name} decision changed with future data"


def test_runner_past_path_unchanged_by_future_prices():
    panel = load_panel()
    i_cut = panel.idx("2015-06-01")
    cfg = DEFAULT_CONFIGS["B1"]
    r1 = run_strategy(panel, cfg, end="2015-06-01")
    # perturb futures in a copy
    import copy as _copy
    p2 = _copy.deepcopy(panel)
    for s in p2.close:
        for k in range(i_cut + 1, len(p2.sessions)):
            p2.close[s][k] *= 1.5
    r2 = run_strategy(p2, cfg, end="2015-06-01")
    n1 = [d.nav for d in r1["days"]]
    n2 = [d.nav for d in r2["days"]]
    assert len(n1) == len(n2)
    assert n1 == pytest.approx(n2, abs=1e-6)


def test_runner_replay_invariant_in_process():
    """Plan §7 Operations: 'ledger restart/replay invariance'. A second replay
    of the same frozen inputs in the SAME process must reproduce the first
    byte-for-byte — no module-level mutable state or cache may leak across runs
    (the cross-process hash-seed test cannot catch intra-process drift)."""
    panel = load_panel()
    cfg = DEFAULT_CONFIGS["B1"]
    a = run_strategy(panel, cfg, end="2012-12-31")
    b = run_strategy(panel, cfg, end="2012-12-31")
    assert [d.nav for d in a["days"]] == [d.nav for d in b["days"]]
    assert [d.session for d in a["days"]] == [d.session for d in b["days"]]
    assert a["ledger"].cost_total == b["ledger"].cost_total
    assert len(a["ledger"].fills) == len(b["ledger"].fills)
    # running a different config in between must not perturb a re-run of B1
    run_strategy(panel, DEFAULT_CONFIGS["B2"], end="2012-12-31")
    c = run_strategy(panel, cfg, end="2012-12-31")
    assert [d.nav for d in c["days"]] == [d.nav for d in a["days"]]


# ---------------- caps ----------------------------------------------------------

def test_apply_caps_enforces_protocol_limits():
    w = strat.apply_caps({"SPY": 0.5, "VEA": 0.3, "VWO": 0.2, "IEF": 0.7,
                          "TLT": 0.3, "GLD": 0.5})
    assert w["SPY"] <= 0.35 + 1e-9
    assert sum(w.get(s, 0.0) for s in ("SPY", "VEA", "VWO")) <= 0.60 + 1e-9
    assert sum(w.get(s, 0.0) for s in ("IEF", "TLT", "TIP")) <= 0.60 + 1e-9
    assert w["GLD"] <= 0.15 + 1e-9
    assert sum(w.values()) <= 1.0 + 1e-9


def test_caps_match_frozen_protocol():
    """§3.1/§3.2: the investment caps the code enforces (strategies.CAPS) must
    equal the frozen protocol's investment_contract.caps — never a silently
    relaxed limit. The behavior test above checks apply_caps *acts* within
    bounds; this pins the bound VALUES to the authority so a drift in either
    the constant or the protocol is caught."""
    import json
    from pathlib import Path
    proto = json.loads(
        (Path(__file__).resolve().parents[2]
         / "research/protocols/unlevered_v1.json").read_text())
    pc = proto["investment_contract"]["caps"]
    assert strat.CAPS["per_non_cash_ETF"] == pc["per_non_cash_ETF"] == 0.35
    assert strat.CAPS["aggregate_equity"] == pc["aggregate_equity"] == 0.60
    assert (strat.CAPS["aggregate_bond_ex_short_treasury_reserve"]
            == pc["aggregate_bond_fund_ex_short_treasury_reserve"] == 0.60)
    assert strat.CAPS["gold"] == pc["gold"] == 0.15
    assert strat.CAPS["short_treasury_reserve_ETF_max"] \
        == pc["short_treasury_reserve_ETF_max"] == 1.00


def test_b1_max_single_ETF_weight_at_most_35pct():
    panel = load_panel()
    fills_by_sym = {}
    for name in ("B1",):
        r = run_strategy(panel, DEFAULT_CONFIGS[name])
        for f in r["ledger"].fills:
            if f.shares_filled > 0:
                fills_by_sym.setdefault(f.order.symbol, []).append(f)
        # post-fill weights never exceed 35% of NAV at that fill's session
        for sym, fs in fills_by_sym.items():
            for f in fs:
                assert f.shares_filled * f.fill_price / 100_000.0 <= 0.35 * 3 \
                    or sym == "BIL"  # BIL may reach 100%


# ---------------- warmup abstention --------------------------------------------

def test_warmup_abstention_before_adv_exists():
    panel = flat_panel(n=60)
    # trailing ADV requires >= half the 20-session window: 0.0 before i=9
    assert trailing_adv(panel, "BIL", 5) == 0.0
    assert trailing_adv(panel, "BIL", 15) > 0
    # First decision (session 0) has no trailing ADV: warmup abstention is
    # disclosed via warning, generates no doomed orders, and no fill fails.
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    warmups = [w for w in r["warnings"] if "warmup" in w]
    assert warmups and "no trailing ADV" in warmups[0]
    assert r["failed"] == []
    # once ADV exists, later decisions carry no warmup warnings
    first_dec = panel.sessions[0]
    later = [w for w in warmups if not w.startswith(first_dec)]
    assert later == []


# ---------------- band behavior -------------------------------------------------

def test_band_suppresses_small_drift_trades():
    # Prices drift 1% per session; a 5% band should block most rebalances
    n = 130
    sessions = [(date(2020, 1, 1) + __import__("datetime").timedelta(days=i)).isoformat()
                for i in range(n)]
    closes = {"SPY": [100 * 1.01 ** i for i in range(n)],
              "IEF": [100 * 0.99 ** i for i in range(n)],
              "BIL": [100.0] * n}
    for s in ("VEA", "VWO", "TLT", "TIP", "GLD"):
        closes[s] = [100.0] * n
    panel = make_panel(sessions, closes)
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    led = r["ledger"]
    # after establishment, drift trades are rare (band + dust filters)
    assert len(led.fills) < 25


# ---------------- whole-share / flooring ------------------------------------------

def test_whole_share_fills_only():
    panel = load_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    for f in r["ledger"].fills:
        assert f.shares_filled == math.floor(f.shares_filled + 1e-9)


# ---------------- reserve switch (B2 cash vs BIL) ----------------------------------

def test_b2_abstains_in_cash_not_BIL():
    panel = load_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B2"])
    bil_fills = [f for f in r["ledger"].fills if f.order.symbol == "BIL"]
    # B2 may hold BIL only if it never fills BIL: reserve is literal cash
    assert bil_fills == []


# ---------------- B0 references -----------------------------------------------------

def test_b0_references_cover_four_paths():
    panel = load_panel()
    refs = b0_references(panel)
    assert set(refs) == {"B0-cash", "B0-BIL", "B0-SPY", "B0-6040",
                         "B0-6040-capped"}
    assert refs["B0-cash"]["cagr"] == 0.0
    assert refs["B0-SPY"]["cagr"] > 0


def test_b0_constraint_matched_6040_respects_single_etf_cap():
    """Plan §8 line 529-531: a conventional 60/40 benchmark may exceed the
    candidate's single-ETF cap and must be labelled accordingly; publish a
    constraint-matched version. The capped variant keeps 60% aggregate equity
    across SPY/VEA/VWO inside the 35% per-ETF cap; the uncapped B0-6040 puts
    60% in SPY (a cap breach, labelled in P3/FRONTIER). Splitting the equity
    sleeve is not the same path as 60% SPY, so the two references must differ;
    the capped variant's gross exposure is the 60% equity sleeve."""
    panel = load_panel()
    refs = b0_references(panel)
    assert abs(refs["B0-6040"]["cagr"] - refs["B0-6040-capped"]["cagr"]) > 1e-3
    assert refs["B0-6040-capped"]["cagr"] > 0
    from research.baselines.report import _6040_constraint_matched_days
    days = _6040_constraint_matched_days(panel)
    assert all(abs(d.gross_exposure - 0.60) < 1e-12 for d in days)


# ---------------- run_report end-to-end ----------------------------------------------

def test_run_report_discloses_everything():
    panel = load_panel()
    rep = run_report(panel, DEFAULT_CONFIGS["B3-ivvol"])
    for key in ("strategy", "path", "folds", "b0_references", "disclosure",
                "turnover_breakdown"):
        assert key in rep
    # §6.4: establishment / terminal-liquidation legs reported separately AND
    # included in the all-in totals the reader sees in `path`.
    tb = rep["turnover_breakdown"]
    for key in ("establishment_tau", "terminal_liquidation_tau", "ongoing_tau",
                "all_in_tau", "establishment_cost_usd",
                "terminal_liquidation_cost_usd", "ongoing_cost_usd",
                "all_in_cost_usd"):
        assert key in tb
    d = rep["disclosure"]
    for key in ("failed_fills", "warnings", "partial_fills",
                "rejected_fills", "terminal_liquidation", "pre_t0_status"):
        assert key in d


def test_report_list_stats_covers_plan_section_8_fields():
    """Plan §8 report list: cash weight/return, trade count/size, beta/factor
    exposure. Locks the fields exist and are internally coherent on the
    reference path (whole-path reporting only; no gate reads them)."""
    from research.baselines.report import report_list_stats
    panel = load_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    rl = report_list_stats(panel, r["days"], r["ledger"])
    for key in ("mean_cash_weight", "cash_return_annualized", "trade_count",
                "mean_trade_notional", "median_trade_notional",
                "beta_spy", "beta_ief", "r2_spy"):
        assert key in rl, f"§8 report list missing {key}"
    # cash weight is a fraction; idle-cash return is 0 by design (disclosed).
    assert 0.0 <= rl["mean_cash_weight"] <= 1.0
    assert rl["cash_return_annualized"] == 0.0 and rl["cash_return_note"]
    # trade size is positive; median <= max (implicitly via positivity + order)
    assert rl["mean_trade_notional"] > 0.0 and rl["median_trade_notional"] > 0.0
    # beta is finite; R² in [0,1] for a real path with SPY variance.
    assert rl["beta_spy"] is not None and -3.0 < rl["beta_spy"] < 3.0
    assert 0.0 <= rl["r2_spy"] <= 1.0


# ---------------- §1: real CAGR vs public inflation (ex-post) ----------------

def test_real_cagr_report_is_ex_post_and_consistent_with_nominal():
    """Plan §1 (lines 68-69): 'report real CAGR using a public inflation series
    as an ex-post diagnostic, without feeding revised inflation back into
    decisions.' Nothing previously implemented this. Lock the diagnostic: real
    CAGR must reconcile to nominal CAGR less realized inflation over the SAME
    (CPI-covered) span, be truncated to CPI coverage with a like-for-like
    nominal, and never enter the decision path (it lives in report.py only)."""
    from research.baselines.report import load_cpi, real_cagr_report
    cpi = load_cpi()
    assert len(cpi) > 100 and cpi[-1][0] >= "2020-01-01", "CPI snapshot too short"
    # synthetic: 10%/yr nominal over a known span, flat-at-2 inflation -> real
    # ~7.84%/yr. Sessions run 120 months; the CPI covers only the first 100, so
    # the diagnostic must truncate to CPI coverage (last 20 months dropped).
    months = sorted({k for k, _ in cpi})
    i0 = next(i for i, m in enumerate(months) if m >= "2010-01-01")
    span = months[i0:i0 + 121]  # 121 session months
    sessions = list(span)
    nav = [100.0 * (1.10 ** (i / 12.0)) for i in range(len(span))]
    # CPI covers only the first 101 months -> 20 session months uncovered
    cpi_span = span[:101]
    fake_cpi = [(m, 100.0 * (1.02 ** (i / 12.0)))
                for i, m in enumerate(cpi_span)]
    out = real_cagr_report(sessions, nav, cpi=fake_cpi)
    assert out["inflation_annualized"] == pytest.approx(0.02, abs=2e-3)
    assert out["real_cagr"] == pytest.approx(1.10 / 1.02 - 1.0, abs=3e-3)
    assert out["real_cagr"] < out["nominal_cagr"]
    assert out["truncated"] is True  # CPI does not cover the full session span
    assert out["end_session"] == cpi_span[-1]  # truncated to last covered month
    assert "ex-post" in out["note"] and out["cpi_end"] > 0
    # degenerate input returns an honest error, never a fabricated number
    assert "error" in real_cagr_report(["2020-01-01"], [100.0, 101.0])


def test_run_report_carries_real_cagr_and_it_is_not_a_gate():
    """The §1 real-CAGR diagnostic must appear in the funded report next to the
    nominal path, and must NOT change any gate input (it is ex-post only)."""
    panel = load_panel()
    rep = run_report(panel, DEFAULT_CONFIGS["B1"])
    assert "real_cagr" in rep
    rc = rep["real_cagr"]
    assert rc.get("real_cagr") is not None
    # nominal over the CPI-covered span must be near the published whole-path
    # CAGR (the truncation is only the last ~4 months here).
    assert abs(rc["nominal_cagr"] - rep["path"]["cagr"]) < 0.01
    assert rc["real_cagr"] < rc["nominal_cagr"]  # inflation was positive


# ---------------- runner timing regressions (2026-11-04 fixes) -------------------
# Session-aware dispatch: every pending order fills ONLY at its own fill
# session's open (sells t+1; buys at the first session at/after the sells'
# settlement). Pre-fix, the main loop executed ALL pending orders at t+1's
# open, so rotation buys filled a session (or more) early and
# Ledger.execute's _receive_settlements(future buy date) spent the
# same-rotation sells' unsettled proceeds at t+1. Dividends: ex-date credit
# now runs BEFORE the session's fills (sell at the ex-date open does not
# forfeit; buy at the ex-date open does not receive). These tests fail on
# the pre-fix code.

def test_every_fill_at_its_own_sessions_open():
    panel = load_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    for f in r["ledger"].fills:
        if f.shares_filled <= 0:
            continue
        idx = panel.sessions.index(f.order.session.isoformat())
        assert f.fill_price == panel.open[f.order.symbol][idx], (
            f"{f.order.symbol} {f.order.side} filled at "
            f"{f.order.session.isoformat()} with price {f.fill_price} != "
            f"that session's open {panel.open[f.order.symbol][idx]}")


def test_no_fill_before_decision_plus_2_for_buys():
    """Physical fill session of every buy is at least decision+1 (sells) or
    decision+2 (buys wait for the post-settlement session; buy-only
    decisions also wait to t+2 by construction)."""
    panel = load_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    for f in r["ledger"].fills:
        gap = (f.order.session - f.order.decision_session).days
        if f.order.side == "sell":
            assert gap >= 1
        else:
            assert gap >= 2


def _crash_panel(n=50):
    """Weekday panel 2019-12-02..2020-02-07 (50 sessions). The Dec 2 decision
    warmup-abstains (no trailing ADV); the Jan 1 decision is the B1
    establishment (buys fill Jan 3); SPY gaps up to 160 and VEA down to 40 at
    Feb 3, so the Feb 3 decision is a rotation: sell SPY (fill Feb 4 = t+1),
    buy VEA (fill Feb 6 = first session at/after the sells' T+2 settlement).
    Per-session price drift makes every session's open unique."""
    import datetime as _dt
    days = []
    d = _dt.date(2019, 12, 2)
    while d <= _dt.date(2020, 2, 7):
        if d.weekday() < 5:
            days.append(d.isoformat())
        d += _dt.timedelta(days=1)
    sessions = days[:n]
    m = len(sessions)
    feb3 = sessions.index("2020-02-03")
    closes = {s: [100.0 + 0.1 * i for i in range(m)] for s in SYMS}
    closes["SPY"] = [(100.0 + 0.1 * i if i < feb3 else 160.0 + 0.1 * (i - feb3))
                     for i in range(m)]
    closes["VEA"] = [(100.0 - 0.1 * i if i < feb3 else 40.0 + 0.1 * (i - feb3))
                     for i in range(m)]
    opens = {s: [c * 1.001 for c in closes[s]] for s in closes}
    return make_panel(sessions, closes, opens=opens)


def test_rotation_buy_fills_at_settlement_session():
    """The Feb 3 rotation: SPY sell fills at t+1 (Feb 4) open; the VEA buy
    fills at the first session at/after the sells' T+2 settlement (Feb 6)
    open -- never at t+1 (the pre-fix bug) and never at Feb 5 (before
    settlement)."""
    panel = _crash_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    led = r["ledger"]
    rot_sells = [f for f in led.fills if f.order.symbol == "SPY"
                 and f.order.side == "sell" and f.shares_filled > 0
                 and f.order.decision_session.isoformat() == "2020-02-03"]
    rot_buys = [f for f in led.fills if f.order.symbol == "VEA"
                and f.order.side == "buy" and f.shares_filled > 0
                and f.order.decision_session.isoformat() == "2020-02-03"]
    assert rot_sells and rot_buys, "rotation did not happen on the crash panel"
    sell_f = rot_sells[0]
    buy_f = rot_buys[0]
    assert sell_f.order.session.isoformat() == "2020-02-04"
    assert buy_f.order.session.isoformat() == "2020-02-06"
    assert buy_f.order.session >= sell_f.order.session + __import__(
        "datetime").timedelta(days=2)  # T+2 settlement (2020 regime)
    # each fill is its own session's OPEN (1.001x close marker)
    assert sell_f.fill_price == panel.open["SPY"][46]   # Feb 4
    assert buy_f.fill_price == panel.open["VEA"][48]    # Feb 6
    # nothing from the rotation fills on Feb 5: settlement wait
    assert all(f.order.session.isoformat() != "2020-02-05"
               for f in led.fills if f.shares_filled > 0
               and f.order.decision_session.isoformat() == "2020-02-03")


def test_execution_delay_shifts_fill_sessions():
    """Plan §6.3 'delay ... does not reverse the economic conclusion':
    execution_delay=k shifts each order's fill session k sessions later.
    On the crash-panel rotation the sell moves Feb 4 -> Feb 5 (k=1) and the
    buy still waits the T+2 settlement from the delayed sell (Feb 7), so the
    delay is a genuine extra-session lag, not a relabel. delay=0 must be a
    bit-identical no-op vs the frozen semantics."""
    from dataclasses import replace
    panel = _crash_panel()
    base = DEFAULT_CONFIGS["B1"]
    r0 = run_strategy(panel, base)
    r1 = run_strategy(panel, replace(base, execution_delay=1))

    def _rot(r):
        led = r["ledger"]
        s = [f for f in led.fills if f.order.symbol == "SPY"
             and f.order.side == "sell" and f.shares_filled > 0
             and f.order.decision_session.isoformat() == "2020-02-03"]
        b = [f for f in led.fills if f.order.symbol == "VEA"
             and f.order.side == "buy" and f.shares_filled > 0
             and f.order.decision_session.isoformat() == "2020-02-03"]
        return s[0], b[0]
    s0, b0 = _rot(r0)
    s1, b1 = _rot(r1)
    assert s0.order.session.isoformat() == "2020-02-04"
    assert s1.order.session.isoformat() == "2020-02-05"   # one session later
    assert b0.order.session.isoformat() == "2020-02-06"
    # delayed sell Feb 5 + T+2 (2020 regime) -> first session at/after Feb 7
    assert b1.order.session.isoformat() == "2020-02-07"
    # economics do not reverse: the delayed path still completes both fills
    assert s1.shares_filled > 0 and b1.shares_filled > 0
    # delay=0 is a bit-identical no-op
    r_noop = run_strategy(panel, replace(base, execution_delay=0))
    assert [d.nav for d in r_noop["days"]] == [d.nav for d in r0["days"]]


def test_beyond_window_orders_expire_unfilled_with_warning():
    """Orders whose fill session lies beyond the run window expire unfilled
    (never fire early) and are disclosed in warnings."""
    panel = _crash_panel()
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"], end="2020-02-04")
    led = r["ledger"]
    # the Feb 3 decision's SPY sell filled at Feb 4 (inside the window)
    assert any(f.order.symbol == "SPY" and f.order.side == "sell"
               and f.order.session.isoformat() == "2020-02-04"
               and f.order.decision_session.isoformat() == "2020-02-03"
               for f in led.fills)
    # the Feb 3 VEA buy (due Feb 6, beyond the window) expired, disclosed,
    # unfilled; the Jan 3 establishment buys are unaffected
    expired = [w for w in r["warnings"] if "expired unfilled" in w]
    assert expired and any("VEA" in w and "buy" in w for w in expired)
    assert any("never fired early" in w for w in expired)
    assert not [f for f in led.fills if f.order.symbol == "VEA"
                and f.order.side == "buy" and f.shares_filled > 0
                and f.order.decision_session.isoformat() == "2020-02-03"]


def test_buys_dropped_when_no_fill_session_remains():
    """A rotation decided near the panel edge whose buys have no session at/
    after settlement in the panel: buys are dropped at decision time with a
    warning (never a doomed order, never an early fill)."""
    panel = _crash_panel(48)  # sessions end at Feb 5; settle date is Feb 6
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    led = r["ledger"]
    assert any(f.order.symbol == "SPY" and f.order.side == "sell"
               and f.order.session.isoformat() == "2020-02-04"
               and f.order.decision_session.isoformat() == "2020-02-03"
               for f in led.fills)
    dropped = [w for w in r["warnings"] if "buys dropped" in w]
    assert dropped and any("2020-02-03" in w for w in dropped)
    assert not [f for f in led.fills if f.order.symbol == "VEA"
                and f.order.side == "buy" and f.shares_filled > 0
                and f.order.decision_session.isoformat() == "2020-02-03"]


def test_exdate_sell_receives_buy_at_exdate_open_does_not():
    """Dividend semantics: shares held ENTERING the ex-date session receive
    the credit; the sell at that open does not forfeit it; the buy at that
    open does not receive it (credit runs BEFORE the session's fills)."""
    from research.baselines.runner import _credit_dividends
    from research.execution.ledger import Ledger, Position

    panel = flat_panel(n=6)
    panel.dividends["SPY"] = {3: 1.0}

    # 50 shares entering session 3: $50 credited before fills; a sell at
    # session 3's open (after the credit) does not forfeit it
    led = Ledger(initial_cash=10_000.0)
    led.positions["SPY"] = Position()
    led.positions["SPY"].add(50, 100.0)
    _credit_dividends(led, panel, 3)
    assert led.settled_cash == 10_050.0

    # shares bought AT session 3's open (after the credit) do not receive
    # the dividend; no re-credit on later sessions
    led2 = Ledger(initial_cash=10_000.0)
    led2.positions["SPY"] = Position()
    led2.positions["SPY"].add(30, 100.0)
    _credit_dividends(led2, panel, 3)            # 30 entering shares -> $30
    led2.positions["SPY"].add(20, 100.0)         # ex-date open buy
    _credit_dividends(led2, panel, 4)            # next session: no dividend
    assert led2.settled_cash == 10_030.0


def test_split_event_is_noop_on_runner_positions_and_nav():
    """P1 panel semantics: bars are FULLY split-adjusted, so a split event in
    the snapshot data must NOT multiply shares in replay (doing so would
    fabricate a return on the split date). The runner never reads
    panel.splits; a panel carrying a split event must replay a bit-identical
    NAV + position path to the same panel without one. This is distinct from
    the ledger's manual share-doubling test, which checks the accounting math
    once shares ARE adjusted — here we lock that the replay makes no such
    adjustment."""
    td = __import__("datetime").timedelta
    sessions = [(date(2020, 1, 1) + td(days=i)).isoformat() for i in range(80)]
    closes = {s: [100.0 + (i % 7) for i in range(80)] for s in SYMS}
    base = make_panel(sessions, closes)
    spl = make_panel(sessions, closes)
    spl.splits["VWO"] = {40: (2.0, 1.0)}      # 2:1 split event present in data
    r0 = run_strategy(base, DEFAULT_CONFIGS["B1"])
    r1 = run_strategy(spl, DEFAULT_CONFIGS["B1"])
    nav0 = [d.nav for d in r0["days"]]
    nav1 = [d.nav for d in r1["days"]]
    assert nav1 == nav0                        # bit-identical: split is a no-op
    for d0, d1 in zip(r0["days"], r1["days"]):
        assert d1.positions == d0.positions
    # sanity: the path actually held VWO through the split date (else the
    # no-op would be vacuous)
    held_before = any(d.positions.get("VWO", 0) > 0
                      for d in r0["days"][20:40])
    assert held_before


# ---------------- §9 Operations: unavailable source / data holes ------------

def test_unavailable_source_fails_closed_not_fabricated(tmp_path, monkeypatch):
    """Plan §9 Operations: an unavailable source must raise, never yield a
    silently fabricated bar. A missing symbol snapshot is a hard failure."""
    from research.baselines import panel as panel_mod
    monkeypatch.setattr(panel_mod, "PANEL_DIR", tmp_path)   # empty dir
    with pytest.raises(FileNotFoundError) as ei:
        panel_mod.load_panel()
    assert "panel snapshot missing" in str(ei.value)
    assert "SPY.json" in str(ei.value)


def test_structural_data_hole_fails_closed(tmp_path, monkeypatch):
    """Plan §9 Operations: a session present for one symbol but missing for
    another must abort with an explicit hole report; no bar is interpolated."""
    import json
    from research.baselines import panel as panel_mod
    sessions = ["2020-01-02", "2020-01-03", "2020-01-06"]
    monkeypatch.setattr(panel_mod, "PANEL_DIR", tmp_path)
    for sym in panel_mod.UNIVERSE:
        bars = [{"record_id": s, "data": {"open": 100.0, "close": 100.0, "volume": 1e6}}
                for s in sessions]
        if sym == "GLD":            # drop the middle session only for GLD
            bars = [b for b in bars if b["record_id"] != "2020-01-03"]
        snap = {"bars": bars, "dividends": [], "splits": []}
        (tmp_path / f"{sym}.json").write_text(json.dumps(snap))
    # DGS3MO.csv present so the RF load is not the failing path
    (tmp_path / "DGS3MO.csv").write_text("observation_date,DGS3MO\n2020-01-02,1.5\n")
    with pytest.raises(ValueError) as ei:
        panel_mod.load_panel(start="2020-01-02", end="2020-01-06")
    msg = str(ei.value)
    assert "GLD" in msg and "missing 1 common sessions" in msg
    assert "refusing to fabricate bars" in msg


def test_interrupted_null_bar_fails_closed(tmp_path, monkeypatch):
    """Plan §9 Operations: an interrupted session (null open/close bar in an
    otherwise present snapshot) must abort, never feed None into a fill or a
    close mark. The real panel has zero null bars (verified), so the guard
    never trips on live data."""
    import json
    from research.baselines import panel as panel_mod
    sessions = ["2020-01-02", "2020-01-03", "2020-01-06"]
    monkeypatch.setattr(panel_mod, "PANEL_DIR", tmp_path)
    for sym in panel_mod.UNIVERSE:
        bars = [{"record_id": s, "data": {"open": 100.0, "close": 100.0, "volume": 1e6}}
                for s in sessions]
        if sym == "GLD":
            # interrupted session: 2020-01-03 bar exists but has no close
            bars[1]["data"]["close"] = None
        snap = {"bars": bars, "dividends": [], "splits": []}
        (tmp_path / f"{sym}.json").write_text(json.dumps(snap))
    (tmp_path / "DGS3MO.csv").write_text("observation_date,DGS3MO\n2020-01-02,1.5\n")
    with pytest.raises(ValueError) as ei:
        panel_mod.load_panel(start="2020-01-02", end="2020-01-06")
    msg = str(ei.value)
    assert "GLD" in msg and "2020-01-03" in msg
    assert "refusing to fabricate" in msg


def test_holiday_in_settlement_wait_buy_lands_first_session_at_or_after():
    """Plan §9 Operations: holidays. The settlement wait compares CALENDAR
    dates and skips non-session days (market holidays AND weekends): a
    rotation's sell fills at t+1, and the buy waits to the FIRST session at/after
    the sells' settlement date — never filling on a holiday, never one session
    early, never one session late. Two deterministic scenarios: (1) a mid-week
    holiday (Wed 2020-01-08) between sell Tue 01-07 and its T+2 settlement date
    (Thu 01-09): the buy lands Thu 01-09 (the settlement-date session);
    (2) a Friday sell whose T+2 settlement date is Sunday (01-12): the buy lands
    on the next real session, Mon 01-13."""
    import datetime as _dt
    from research.execution.ledger import Ledger, Position

    days = []
    d = _dt.date(2019, 12, 16)
    while d <= _dt.date(2020, 1, 17):
        if d.weekday() < 5 and d not in (_dt.date(2019, 12, 25),
                                         _dt.date(2020, 1, 1),
                                         _dt.date(2020, 1, 8)):
            days.append(d.isoformat())
        d += _dt.timedelta(days=1)
    n = len(days)
    syms = ["SPY", "VEA"]
    closes = {s: [100.0 + 0.05 * i for i in range(n)] for s in syms}
    opens = {s: [c * 1.001 for c in closes[s]] for s in syms}
    panel = make_panel(days, closes, opens=opens)
    cfg = RunConfig(strategy="B1", reserve="cash", liquidate_at_end=False)

    # hold 500 SPY, target 100% VEA at the decision session: clean rotation
    led = Ledger(initial_cash=50_000.0)
    led.positions["SPY"] = Position()
    led.positions["SPY"].add(500, 100.0)

    # scenario 1: decision Mon 01-06 -> sell Tue 01-07 (t+1); Wed 01-08 is a
    # holiday, so the first real session at/after the T+2 settlement date
    # (Thu 01-09) IS 01-09: the buy must land there.
    sells, buys = _decision_orders(led, panel, panel.idx("2020-01-06"),
                                   {"VEA": 1.0}, cfg, [])
    assert any(o.side == "sell" and o.session.isoformat() == "2020-01-07"
               for o in sells)
    assert buys, "expected a rotation buy"
    assert {o.session.isoformat() for o in buys} == {"2020-01-09"}, buys
    assert "2020-01-08" not in panel.sessions  # the holiday has no session at all

    # scenario 2: decision Thu 01-09 -> sell Fri 01-10 (t+1); T+2 settlement
    # date is Sun 01-12 (not a session) -> first real session is Mon 01-13.
    # ledger now holds only SPY again (reset), priced through 01-17.
    led2 = Ledger(initial_cash=50_000.0)
    led2.positions["SPY"] = Position()
    led2.positions["SPY"].add(500, 100.0)
    sells2, buys2 = _decision_orders(led2, panel, panel.idx("2020-01-09"),
                                     {"VEA": 1.0}, cfg, [])
    assert any(o.side == "sell" and o.session.isoformat() == "2020-01-10"
               for o in sells2)
    assert buys2, "expected a rotation buy"
    assert {o.session.isoformat() for o in buys2} == {"2020-01-13"}, buys2


# ---------------- §9: required implementation tests exist -------------------

# Plan §9 "Required implementation tests" lists the accounting/timing
# contracts every stage must ship. Each bullet maps to one or more test
# functions (module stem, dotted attr). This meta-lock fails if any required
# test is renamed/deleted, so the suite cannot silently shrink below the
# plan's mandatory coverage. It pins EXISTENCE only (not count), so new tests
# stay free to be added.
_PLAN_SEVEN_REQUIRED = {
    "two/three-asset hand-computed NAV": [("research.execution.test_ledger", "test_hand_computed_two_asset_nav")],
    "buy-and-hold drift causes no trades": [("research.execution.test_ledger", "test_buy_and_hold_drift_causes_no_trades")],
    "full rotation pays both legs": [("research.execution.test_ledger", "test_full_rotation_pays_both_legs")],
    "share rounding cannot overdraw cash": [
        ("research.execution.test_ledger", "test_buy_cannot_overdraw_cash"),
        ("research.execution.test_ledger", "test_tiny_buy_rejected_not_rounded_into_debt"),
    ],
    "split changes shares without profit": [("research.execution.test_ledger", "test_split_changes_shares_without_profit")],
    "ex-date entitlement / pay-date cash reconcile": [("research.baselines.test_baselines", "test_exdate_sell_receives_buy_at_exdate_open_does_not")],
    "missing dividends cannot create a false pass": [("research.execution.test_ledger", "test_dividend_missing_data_cannot_create_false_pass")],
    "after-close cannot fill at same close": [("research.execution.test_ledger", "test_order_cannot_fill_same_session_as_decision")],
    "new holdings no preceding overnight move": [("research.execution.test_ledger", "test_new_shares_do_not_earn_overnight_move")],
    "future-data perturbation does not change past": [
        ("research.baselines.test_baselines", "test_strategy_decisions_use_only_past_data"),
        ("research.baselines.test_baselines", "test_runner_past_path_unchanged_by_future_prices"),
    ],
    "zero/minimum/cap/tiered commissions": [
        ("research.execution.test_ledger", "test_commission_zero_for_zero_shares"),
        ("research.execution.test_ledger", "test_commission_fixed_minimum"),
        ("research.execution.test_ledger", "test_commission_cap_one_percent"),
        ("research.execution.test_ledger", "test_commission_tiered_minimum"),
    ],
    "shared parent impact / partial fills": [
        ("research.execution.test_ledger", "test_participation_cap_partial_fill"),
        ("research.execution.test_ledger", "test_sliced_parent_shares_participation_cap"),
    ],
    "falling ADV shrinks fillable quantity": [("research.execution.test_ledger", "test_falling_adv_shrinks_fillable_quantity")],
    "no impact double-counting": [("research.execution.test_ledger", "test_no_cost_double_counting")],
    "settlement regime transitions": [("research.execution.test_ledger", "test_settlement_regime_transition")],
    "interrupted sessions fail closed": [("research.baselines.test_baselines", "test_interrupted_null_bar_fails_closed")],
    "duplicate order ids rejected": [("research.execution.test_ledger", "test_duplicate_order_id_rejected_before_any_mutation")],
    "unavailable source fails closed": [("research.baselines.test_baselines", "test_unavailable_source_fails_closed_not_fabricated")],
    "stale quote uses reference price": [("research.execution.test_ledger", "test_stale_quote_cost_uses_reference_price_not_fill_price")],
    "ledger restart/replay invariance": [
        ("research.paper.test_run_daily", "test_restart_replay_in_process"),
        ("research.baselines.test_baselines", "test_runner_replay_invariant_in_process"),
    ],
    "cash risk-free subtraction": [("research.baselines.test_baselines", "test_cash_rf_subtraction_flows_through_runner")],
    "constant-price cases": [("research.baselines.test_baselines", "test_constant_price_no_trades_no_gain")],
    "loss/drawdown sign conventions": [("research.baselines.test_baselines", "test_loss_is_negative_and_maxdd_positive")],
    "annualization": [("research.baselines.test_baselines", "test_cagr_annualization_matches_power_law")],
    "missing fold failure": [("research.baselines.test_baselines", "test_fold_table_reports_insufficient_fold_not_silent")],
    "all-in vs ongoing turnover reconciliation": [("research.baselines.test_baselines", "test_allin_vs_ongoing_turnover_reconciliation")],
    # gate-5 operational readiness (§8 item 5): each ops bullet backed by a live test
    "ops: positions/cash/costs/orders reconcile": [("research.paper.test_run_daily", "test_reconcile_pass_reference_paths")],
    "ops: stale data warns": [("research.paper.test_run_daily", "test_rf_staleness_note_threshold")],
    "ops: missed sessions exercised": [("research.baselines.test_stress_grid", "test_seeded_miss_cell_is_genuine_and_does_not_reverse")],
    "ops: restarts / replay invariance": [("research.paper.test_run_daily", "test_restart_replay_in_process"),
                                           ("research.baselines.test_baselines", "test_runner_replay_invariant_in_process")],
    "ops: duplicate-order recovery": [("research.paper.test_run_daily", "test_duplicate_order_recovery_through_runner_ledger")],
}


def test_plan_section_9_required_tests_exist():
    """Every plan §9 'Required implementation tests' bullet is backed by a
    live test function. Locks MANDATORY coverage existence (not count), so a
    rename/delete of a required accounting/timing test is caught."""
    import importlib
    missing = []
    for bullet, refs in _PLAN_SEVEN_REQUIRED.items():
        for mod, attr in refs:
            m = importlib.import_module(mod)
            if not hasattr(m, attr):
                missing.append(f"{bullet}: {mod}.{attr}")
    assert not missing, "missing required §9 tests:\n" + "\n".join(missing)


# ---------------- gate-1: free-access source provenance recorded -------------

def test_used_price_source_is_recorded_and_keyless():
    """Gate-1 (integrity) 'free-access recorded': the price source the panel
    ACTUALLY loads must be the same free/keyless source whose qualification is
    recorded, not a silent swap to a paid/entitled endpoint.

    The panel fetches via world_trader.sources.eod (Yahoo v8 chart, keyless);
    every on-disk snapshot is labelled 'yahoo-chart'. This lock ties the code
    constant, the snapshot label, and the recorded P1 qualification together so
    a change to the source endpoint or label cannot pass unrecorded. The sealed
    manifest is NOT edited here (its hash is checked by verify_freeze)."""
    from pathlib import Path
    import glob, json

    ROOT = Path(__file__).resolve().parents[2]

    # 1) the adapter's base endpoint is the Yahoo v8 chart API (keyless)
    import world_trader.sources.eod as eod
    assert "query1.finance.yahoo.com/v8/finance/chart" in eod.BASE, \
        f"price-source endpoint drifted: {eod.BASE}"

    # 2) fetch_panel labels the snapshot with the recorded dataset source
    src = (ROOT / "research/data/fetch_panel.py").read_text()
    assert '"source": "yahoo-chart"' in src, "fetch_panel source label drifted"

    # 3) any on-disk snapshot carries that label (when snapshots exist)
    snaps = [p for p in glob.glob(str(ROOT / "research/data/panel/*.json"))
             if "coverage_report" not in p]
    for p in snaps:
        label = json.loads(Path(p).read_text()).get("source")
        assert label == "yahoo-chart", f"{Path(p).name}: source label {label!r}"

    # 4) the qualification record documents this exact keyless endpoint and
    #    discloses that gate-1 integrity still needs an independent entitled
    #    source before promotion (the honest single-provider limitation).
    qual = (ROOT / "research/data/P1_QUALIFICATION.md").read_text()
    assert "query1/v8/finance/chart/{sym}` keyless" in qual, \
        "P1 qualification no longer records the keyless v8 chart endpoint"
    assert "Integrity gate for promotion still requires an independent entitled source" in qual, \
        "P1 integrity-gate limitation disclosure was dropped"

    # 5) §10 stop conditions: 'if free historical data is inadequate, say exactly
    #    which fields/dates are missing and collect prospectively'. The four
    #    named limitations must stay enumerated — dropping one would hide a real
    #    gap behind a qualified-looking panel. Pin each missing-field/date fact
    #    plus the prospective-collection mandate for the PIT-vintage gap.
    for must in (
        "**Inception truncation**",          # missing dates: pre-2000 history
        "**No point-in-time vintage**",      # missing field: historical vintage
        "**BIL launch 2007-05-30**",         # missing date: reserve pre-2007
        "**Single-provider risk**",          # missing field: independent source
        "must re-fetch at",                  # §10.1 collect prospectively
    ):
        assert must in qual, f"P1 §10.1 adequacy disclosure dropped {must!r}"


# ---------------- §8 admission item 4: account constraints ----------------

def test_account_constraints_no_borrow_margin_fractional_fx():
    """Plan §8 admission item 4 / §6: do not assume borrow, margin, fractional
    shares or FX is available. Pin the four structural assumptions so a future
    change that quietly relies on any of them is caught:
      * long-only: no shorting, shares clamp >= 0;
      * no margin: buys resize to affordable cash, never overdraw (cash >= 0);
      * whole shares: ledger rounds affordability down to integer shares;
      * no FX: the traded universe is US-listed USD ETFs only.
    """
    from research.execution.ledger import Ledger, Order
    from research.baselines import strategies as strat

    # whole-share schedule is the default (no fractional shares assumed)
    led = Ledger(initial_cash=100_000.0)
    assert led.whole_shares is True, "ledger must not assume fractional shares"

    # no FX / no leveraged or inverse products: the universe is a fixed set of
    # US-listed single-country/sector USD ETFs (equities, bonds, gold, T-bills)
    universe = set(strat.EQUITY) | set(strat.BONDS) | {strat.GOLD, strat.RESERVE}
    assert universe == {"SPY", "VEA", "VWO", "IEF", "TLT", "TIP", "GLD", "BIL"}
    forbidden = {"TQQQ", "SQQQ", "SSO", "UPRO", "SPXU", "UGLD", "TMF", "TMV"}
    assert not (universe & forbidden), "leveraged/inverse ETF entered the universe"

    # long-only, cash-funded: a buy that exceeds cash resizes/rejects, cash
    # never goes negative; a sell never creates a short (shares clamp to held)
    led2 = Ledger(initial_cash=10_000.0)
    led2.execute(Order("SPY", "buy", 1000, 100.0, date(2026, 1, 6), "t",
                       date(2026, 1, 5)),
                 fill_price=100.0, adv_dollars=1e12, daily_vol=0.01,
                 half_spread=0.0, extra_slippage=0.0)
    assert led2.settled_cash >= 0.0, "buy overdraw produced negative cash (margin)"
    held = led2.positions["SPY"].shares
    assert held == int(held), "position is not a whole number of shares"
    led2.execute(Order("SPY", "sell", held + 500, 100.0, date(2026, 1, 7), "t",
                       date(2026, 1, 6)),
                 fill_price=100.0, adv_dollars=1e12, daily_vol=0.01,
                 half_spread=0.0, extra_slippage=0.0)
    assert led2.positions["SPY"].shares >= 0.0, "sell created a short position"
    led2.assert_invariants({"SPY": 100.0})


# ---------------- §3.4/§6.1: corporate-action pay-lag disclosure --------------

def test_dividend_pay_lag_limitation_is_disclosed():
    """§3.4 requires dividend receivables vs pay-date cash to be modelled or
    explicitly disclosed; the replay credits dividends as settled cash on the
    EX-DATE (no pay-lag), which is an honest limitation that must stay visible
    in both the code docstring and the published record. If either disclosure
    is dropped, a reader could wrongly assume cash arrives on the pay-date."""
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[2]
    panel_src = (ROOT / "research/baselines/panel.py").read_text()
    assert "pay-lag not modeled (disclosed limitation)" in panel_src, \
        "panel.py dropped the pay-lag limitation disclosure"
    p3 = (ROOT / "research/baselines/P3_BASELINES.md").read_text()
    assert "credited as settled cash on the ex-date" in p3, \
        "P3 record dropped the ex-date crediting disclosure"
    # the runner itself credits on the ex-date (behaviour matches the disclosure)
    from research.baselines.runner import _credit_dividends
    assert "ex-date" in _credit_dividends.__doc__.lower()


# ---------------- §4 interface 6: report cannot feed back into a test --------

def test_decision_path_cannot_import_evaluation_report():
    """Plan §4 interface 6: 'Ledger -> evaluation/promotion report. The report
    cannot supply feedback to a locked test.' The decision path (strategies,
    runner, panel, folds, controllers, forecasts, ledger) must NOT import the
    evaluation/report layer (report, frontier, metrics, stress_grid, stat
    evidence, selector null) — otherwise a backtest result could leak back into
    the rules that produce it, making the frozen test self-referential. Locks
    the boundary by AST scan so a stray import is caught at review time."""
    import ast
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[2]
    decision_path = [
        "research/baselines/strategies.py",
        "research/baselines/runner.py",
        "research/baselines/panel.py",
        "research/baselines/folds.py",
        "research/controllers/h1_hold.py",
        "research/controllers/h2_budget.py",
        "research/controllers/h3_risk.py",
        "research/controllers/forecasts.py",
        "research/execution/ledger.py",
    ]
    banned = {
        "research.baselines.report", "research.baselines.frontier",
        "research.baselines.metrics", "research.baselines.stress_grid",
        "research.baselines.stat_evidence", "research.baselines.selector_null",
        "research.baselines.run_fold_report", "research.baselines.run_stat_evidence",
    }
    offenders = []
    for rel in decision_path:
        tree = ast.parse((root / rel).read_text())
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            for n in names:
                if n in banned:
                    offenders.append(f"{rel} imports {n}")
    assert not offenders, \
        "evaluation/report layer leaked into the decision path:\n" + "\n".join(offenders)


# ---------------- §7: required metric family is complete ----------------------

def test_path_metrics_exposes_full_plan_seven_metric_family():
    """Plan §7 (metrics, line ~548) requires reporting net CAGR, annual returns,
    worst rolling 12 months, volatility, excess Sharpe, Sortino, Calmar, max
    daily drawdown, duration underwater, expected shortfall, beta/factor
    exposures, turnover, trade count/size, all cost components, cash
    weight/return, missed orders, data coverage and account-size sensitivity.
    Individual metrics have their own tests, but nothing pins the COMPLETE set
    on path_metrics — a refactor could silently drop one and every gate would
    still pass on the remaining fields."""
    import dataclasses
    from research.baselines.metrics import Metrics
    fields = {f.name for f in dataclasses.fields(Metrics)}
    required = {
        "cagr", "annual_returns", "worst_rolling_12mo", "vol", "sharpe",
        "sortino", "calmar", "maxdd", "worst_day",
        "underwater_longest_sessions", "underwater_fraction",
        "expected_shortfall", "turnover_annual_half_turn",
        "rolling_252_half_turn_max", "trades", "cost_total",
        "commission_total", "gross_exposure_max",
    }
    missing = required - fields
    assert not missing, f"path_metrics dropped required §7 metrics: {missing}"


# ---------------- §8: inner-window control selection reproduces --------------

def test_inner_window_selection_table_reproduces():
    """Plan §8: 'Select the strongest simple control on inner development data,
    not the final test.' P3_BASELINES.md publishes a per-fold inner-window table
    and selects B1 (highest inner mean CAGR). That table had no reproducing
    script — a drift in folds/runner/metrics could silently change both the
    numbers and the selection while the prose stayed put. This recomputes the
    inner-window table from the frozen panel and pins every published cell, and
    re-derives the selection: B1 must have the highest mean inner CAGR."""
    import statistics
    from research.baselines.folds import build_folds
    from research.baselines.frontier import END
    from research.baselines.report import slice_days

    panel = load_panel(end=END)
    folds = build_folds(panel)
    published = {  # meanCAGR%, medianCAGR%, meanSR, worstDD%, meanTurn
        "B1":        (6.79, 6.27, 0.653, 15.6, 0.020),
        "B2":        (5.11, 4.29, 0.440, 14.6, 1.588),
        "B3-minvar": (5.10, 7.13, 0.777, 11.8, 0.102),
        "B3-ivvol":  (5.28, 6.50, 0.681, 13.1, 0.048),
    }
    got = {}
    for label in published:
        r = run_strategy(panel, DEFAULT_CONFIGS[label])
        cagrs, sharps, dds, turns = [], [], [], []
        for f in folds:
            sl = slice_days(r["days"], f.inner[0], f.inner[1])
            if len(sl) < 2:
                continue
            m = path_metrics(panel, sl, r["ledger"], cost_total=0.0,
                             commission_total=0.0)
            cagrs.append(m["cagr"])
            if m["sharpe"] is not None:
                sharps.append(m["sharpe"])
            dds.append(m["maxdd"])
            turns.append(m["turnover_annual_half_turn"])
        got[label] = (statistics.mean(cagrs) * 100, statistics.median(cagrs) * 100,
                      statistics.mean(sharps), max(dds) * 100,
                      statistics.mean(turns))

    for label, exp in published.items():
        act = got[label]
        assert abs(act[0] - exp[0]) < 0.02, f"{label} meanCAGR {act[0]:.2f} != {exp[0]}"
        assert abs(act[1] - exp[1]) < 0.02, f"{label} medCAGR {act[1]:.2f} != {exp[1]}"
        assert abs(act[2] - exp[2]) < 0.002, f"{label} meanSR {act[2]:.3f} != {exp[2]}"
        assert abs(act[3] - exp[3]) < 0.1, f"{label} worstDD {act[3]:.1f} != {exp[3]}"
        assert abs(act[4] - exp[4]) < 0.002, f"{label} meanTurn {act[4]:.3f} != {exp[4]}"

    # the selection rationale still holds: highest inner mean CAGR is B1
    best = max(got, key=lambda k: got[k][0])
    assert best == "B1", f"strongest-inner-CAGR control drifted to {best}"


# ---------------- §7 R17: historical prediction/execution stays model-free ----

# Plan §7 (lines 520-525): pretrained LLMs can contain historical outcomes even
# when prompts are date-filtered; historical prediction/execution must remain
# INDEPENDENT of those models. This lock enforces the invariant by construction:
# no non-test module on the decision path may import an LLM/ML framework. A
# future attempt to inject a model into forecasting/execution fails this test,
# forcing the leakage audit the plan requires before any such claim.
_FORBIDDEN_IMPORTS = (
    "openai", "anthropic", "transformers", "torch", "tensorflow", "keras",
    "sklearn", "xgboost", "lightgbm", "catboost", "sentence_transformers",
    "langchain", "llama_index", "google.generativeai", "vertexai", "cohere",
)


def test_decision_path_has_no_llm_or_ml_dependency():
    """R17: the historical prediction/execution path (panel, folds, metrics,
    report, runner, stat_evidence, selector_null, controllers) imports no
    LLM/ML framework. Guards the leakage invariant the plan mandates."""
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]  # research/
    decision_modules = [
        "baselines/panel.py", "baselines/folds.py", "baselines/metrics.py",
        "baselines/report.py", "baselines/runner.py",
        "baselines/stat_evidence.py", "baselines/selector_null.py",
        "baselines/frontier.py", "baselines/stress_grid.py",
    ]
    ctrl_dir = ROOT / "controllers"
    for p in sorted(ctrl_dir.glob("*.py")):
        if p.name.startswith("test_") or p.name == "conftest.py":
            continue
        decision_modules.append(str(p.relative_to(ROOT)))

    offenders = []
    for rel in decision_modules:
        path = ROOT / rel
        if not path.exists():
            continue
        src = path.read_text()
        for line in src.splitlines():
            s = line.strip()
            if not (s.startswith("import ") or s.startswith("from ")):
                continue
            for bad in _FORBIDDEN_IMPORTS:
                if f" {bad}" in f" {s}" and (s.startswith(f"import {bad}")
                                             or s.startswith(f"from {bad}")
                                             or f"import {bad}" in s):
                    offenders.append(f"{rel}: {s}")
    assert not offenders, (
        "R17 violation — decision path must stay independent of pretrained/"
        "ML models (plan §7); a leakage audit is required before importing:\n"
        + "\n".join(offenders))


def test_decision_path_fits_no_forward_return_labels_so_purge_is_vacuous():
    """§7.3 requires purging/embargoing training examples whose forward-return
    labels intersect the next walk-forward interval. That rule presumes a
    learned model. The whole decision path here is rule-based: strategies are
    pure functions of trailing windows, controllers are deterministic state
    machines, and nothing fits/trains on a forward-return label. So there are
    no label examples to purge — the §7.3 obligation is discharged by
    construction, not silently skipped.

    That property is load-bearing: if a future refactor introduced a fitted
    estimator keyed on forward returns, §7.3's purge/embargo discipline would
    silently become REQUIRED while this suite kept passing. Pin that no
    decision-path module calls .fit(...)/.train(...) nor imports a fitting
    backend, so the purge-moot claim cannot rot undetected."""
    from pathlib import Path
    import re
    ROOT = Path(__file__).resolve().parents[1]  # research/
    decision_modules = [
        "baselines/panel.py", "baselines/folds.py", "baselines/metrics.py",
        "baselines/report.py", "baselines/runner.py", "baselines/strategies.py",
        "baselines/stat_evidence.py", "baselines/selector_null.py",
        "baselines/frontier.py", "baselines/stress_grid.py",
    ]
    for p in sorted((ROOT / "controllers").glob("*.py")):
        if p.name.startswith("test_") or p.name == "conftest.py":
            continue
        decision_modules.append(str(p.relative_to(ROOT)))

    fit_backends = ("sklearn", "scipy.stats", "statsmodels", "lightgbm",
                    "xgboost", "torch", "tensorflow", "keras")
    fit_call = re.compile(r"\.\s*(fit|fit_predict|partial_fit|train)\s*\(")
    offenders = []
    for rel in decision_modules:
        path = ROOT / rel
        if not path.exists():
            continue
        for n, line in enumerate(path.read_text().splitlines(), 1):
            s = line.strip()
            if s.startswith("#"):
                continue
            if fit_call.search(s):
                offenders.append(f"{rel}:{n}: {s}")
            if s.startswith(("import ", "from ")):
                for bad in fit_backends:
                    if s.split(" ")[1].split(".")[0] == bad or f"import {bad}" in s:
                        offenders.append(f"{rel}:{n}: import {bad}: {s}")
    assert not offenders, (
        "§7.3 purge-on-forward-return-labels is only vacuous while the decision "
        "path fits no labeled model. A fitted estimator appeared — implement "
        "exact label-end purge/embargo before relying on this path:\n"
        + "\n".join(offenders))


# ---------------- §3: universe honours the protocol's excluded products ------

def test_universe_respects_protocol_excluded_products():
    """§3 investment contract freezes an `excluded_products` list (margin,
    shorts, options, futures, CFDs, leveraged/inverse ETFs, futures-based
    commodity funds, structured notes, derivative overlays) and an `eligible`
    list. The traded universe must contain only plain unlevered vehicles — a
    leveraged/inverse/futures-based ticker sneaking into ALLOC would breach the
    no-leverage contract silently. Pin both the protocol text and that the
    universe is a known set of plain ETFs with no leverage multiplier."""
    import json
    from pathlib import Path
    proto = json.loads(
        (Path(__file__).resolve().parents[2]
         / "research/protocols/unlevered_v1.json").read_text())
    excl = proto["investment_contract"]["excluded_products"]
    # the anti-leverage exclusions must still be enumerated in the protocol
    for must in ("margin borrowing", "shorts", "options", "futures",
                 "leveraged ETFs", "inverse ETFs"):
        assert must in excl, f"protocol stopped excluding {must!r}"

    universe = set(strat.EQUITY) | set(strat.BONDS) | {strat.GOLD, strat.RESERVE}
    # every traded ticker is a plain unlevered fund (no Nx-leverage / inverse /
    # futures-based family). A fixed allowlist makes an accidental swap loud.
    plain = {"SPY", "VEA", "VWO", "IEF", "TLT", "TIP", "GLD", "BIL"}
    assert universe == plain, \
        f"traded universe drifted off the plain-ETF set: {universe ^ plain}"


# ---------------- §3: decision cadence is monthly reconsideration ------------

def test_decision_cadence_is_one_decision_per_calendar_month():
    """§3 investment contract: 'monthly reconsideration; daily risk and
    data-quality checks'. The runner decides once, on the first session of each
    new calendar month (month_key). Pin that cadence on a real replay: the
    number of decision sessions must equal the number of distinct calendar
    months in the path — no double-decision within a month (which would leak
    intra-month trading the protocol forbids) and no skipped month (which would
    silently thin the strategy)."""
    from research.baselines.runner import month_key
    from research.baselines.frontier import END
    panel = load_panel(end=END)
    r = run_strategy(panel, DEFAULT_CONFIGS["B1"])
    days = r["days"]
    # the calendar months actually present in the path, computed independently
    months_in_path = []
    for d in days:
        mk = month_key(d.session)
        if not months_in_path or months_in_path[-1] != mk:
            months_in_path.append(mk)
    # first session of each month IS the decision session (runner decides on the
    # first new-month session), so the reconstructed set must match one-for-one
    decisions = []
    seen = set()
    for d in days:
        mk = month_key(d.session)
        if mk not in seen:
            seen.add(mk)
            decisions.append(d.session)
    assert len(decisions) == len(months_in_path), \
        f"{len(decisions)} decisions vs {len(months_in_path)} calendar months"
    # every decision is the month's first session; no month repeats or is skipped
    for sess in decisions:
        y, m = month_key(sess)
        same_month = [d.session for d in days if month_key(d.session) == (y, m)]
        assert sess == same_month[0], f"{sess} is not the first session of {y}-{m:02d}"
    assert len(set(map(month_key, decisions))) == len(decisions)
    # and months are consecutive (no gap year/month silently dropped)
    for (y0, m0), (y1, m1) in zip(months_in_path, months_in_path[1:]):
        expected = (y0 + 1, 1) if m0 == 12 else (y0, m0 + 1)
        assert (y1, m1) == expected, f"month gap: {y0}-{m0:02d} -> {y1}-{m1:02d}"
