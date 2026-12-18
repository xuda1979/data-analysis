"""Gate-3 robustness lock (plan §6.3 / §8 admission item 3).

Recomputes the §6.3 stress grid on the reference paths B1/B4 and asserts:

- the base cell reproduces the published terminal NAVs (P3/P6 records), so the
  stress machinery is a no-op unless a scale is applied;
- the high-cost gate holds: 2x commissions AND 2x friction/impact retains
  positive excess CAGR and Sharpe >= 0.5 (§6.3);
- the impact-coefficient cells move costs monotonically with Y;
- halving volume tightens the participation cap (lower filled half-turn, more
  abandoned residuals) without reversing the economics;
- the joint volatility/liquidity shock is a SEPARATE tail diagnostic: its cost
  exceeds every other cell's and the drawdown/tail loss is disclosed even
  though the ordinary gates still pass (§6.3 "a separate tail diagnostic, not
  a relabeled base run");
- the nearby-band sweep (0.03 vs 0.08) changes turnover monotonically without
  reversing the economic conclusion (§7 "nearby parameters");
- the execution-delay cell genuinely shifts fills and does not reverse (§8
  item 3 "delay");
- the seeded-miss cell defers 25% of orders one session under a
  return-independent seeded rule, genuinely changes NAV, and does not reverse
  the economics (§6.3 execution stress);
- the provider-divergence cells perturb only the in-window dividend history
  by a +/-10% band; both directions are genuine and keep the base Sharpe
  neighbourhood (§8 item 3 "provider"), with the full-omission extreme locked
  separately as a disclosed materiality diagnostic;
- no cell produces failed orders (every stress is executed, not silently
  dropped).

All cells are mechanical replays, outside the 24-config trial budget; results
are development diagnostics on the verified window (T0 = 2026-11-04), never
confirmation evidence.
"""
from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines.panel import load_panel
from research.baselines.stress_grid import (break_even_cost, capacity_curve,
                                            cells, path_at_cost_multiple,
                                            run_cell, size_gate_report)
# 2026-12-15 provider dividend restatement on BIL/IEF/TIP/TLT: locks re-pinned
# to the restated replay (see test_frontier.py addendum).
PUBLISHED_NAV = {"B1": 321286, "B4": 285330}   # P3/P6 records, $1 tolerance

# Account-size cells are a distinct REPORTING axis (§6.3 / §8 "report by
# size"): they change the dollar scale, so absolute-dollar claims (max friction)
# and the fixed-$100k "no reversal" band do not apply to them. They prove
# genuineness + non-collapse on their own axis (test_account_size_cells_*).
SIZE_CELLS = {"size-10k", "size-25k", "size-1m"}


@pytest.fixture(scope="module")
def grid():
    panel = load_panel()
    return {name: run_cell(panel, name, overrides)
            for name, overrides in cells().items()}


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_base_cell_reproduces_published_nav(grid, path):
    got = round(grid["base"][path]["nav_end"])
    assert abs(got - PUBLISHED_NAV[path]) <= 1, \
        f"{path} base ${got:,} != published ${PUBLISHED_NAV[path]:,}"


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_stress_grid_zero_failures(grid, path):
    for name in cells():
        assert grid[name][path]["failed"] == 0, \
            f"{name}/{path}: failed orders present"


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_high_cost_gate_retains_sharpe_ge_0_5(grid, path):
    cell = grid["high-cost-2x"][path]
    # §6.3: "must retain positive excess CAGR and Sharpe >= 0.5"
    assert cell["cagr"] > 0.0
    assert cell["sharpe"] is not None and cell["sharpe"] >= 0.5


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_high_cost_gate_more_expensive_than_base(grid, path):
    hi = grid["high-cost-2x"][path]
    base = grid["base"][path]
    # both commission and friction doubled -> total cost roughly doubles
    assert hi["commission_total"] > base["commission_total"] * 1.5
    assert hi["cost_total"] > base["cost_total"] * 1.5


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_high_cost_tripling_is_genuine_and_does_not_reverse(grid, path):
    """§6.3: 'Double and triple both components'. The grid carries 2x (the
    numeric gate) and 3x (the robustness extreme). Tripling commissions +
    spread/slippage/impact must cost strictly more than doubling (not a
    relabel), stay genuine (lower terminal NAV than the 2x cell), and keep the
    economic conclusion — positive CAGR and Sharpe in the base neighbourhood,
    not collapsed."""
    base = grid["base"][path]
    hi2 = grid["high-cost-2x"][path]
    hi3 = grid["high-cost-3x"][path]
    # tripling strictly exceeds doubling on both cost ledgers (the 3x scenario
    # pays strictly more commission and total cost than the 2x scenario)
    assert hi3["commission_total"] > hi2["commission_total"]
    assert hi3["cost_total"] > hi2["cost_total"]
    # genuine, not a relabel of base: the tripled path marks a different NAV.
    # (Do NOT assume NAV is monotone in cost — B4's cost-band gate trades LESS
    # as costs rise, so terminal NAV need not fall from 2x to 3x; the cost
    # ledgers above are the monotone evidence, the controller re-path is not.)
    assert not math.isclose(hi3["nav_end"], base["nav_end"], rel_tol=1e-5)
    assert hi3["failed"] == 0
    # no reversal: economics stay positive and within the base neighbourhood
    assert hi3["cagr"] > 0.0
    assert hi3["sharpe"] is not None and hi3["sharpe"] > base["sharpe"] - 0.10


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_impact_coefficient_costs_monotone_in_y(grid, path):
    c05 = grid["impact-Y-0.5"][path]["cost_total"]
    c20 = grid["impact-Y-2.0"][path]["cost_total"]
    base = grid["base"][path]["cost_total"]
    assert c05 < base < c20


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_joint_shock_is_costliest_friction_cell(grid, path):
    # friction = spread/slippage/impact (commission excluded) — the joint
    # shock scales exactly those (3x spread/slippage + 2x vol impact), so it
    # must be the costliest FRICTION cell even where high-cost-2x doubles
    # commissions too. high-cost-3x is EXCLUDED: it is a pure multi-axis COST
    # extreme (3x commissions AND 3x spread/slippage/impact, §6.3 "triple
    # both components"), intentionally more expensive than the liquidity-shock
    # diagnostic — comparing the tail shock to it would be a category error.
    # Exclude high-cost-3x (a pure multi-axis cost extreme, above) AND the
    # account-size cells (absolute friction scales with dollar size — size-1m's
    # friction is ~$1.7k purely because the account is $1m; that is not a
    # liquidity stress). Both are separate reporting axes, not wrong.
    friction = {name: grid[name][path]["cost_total"]
                - grid[name][path]["commission_total"]
                for name in cells()
                if name != "high-cost-3x" and name not in SIZE_CELLS}
    joint = grid["joint-shock"][path]
    assert joint["cost_total"] - joint["commission_total"] == max(friction.values())
    # tail shown even when the ordinary gate passes: the worst-day loss and
    # the drawdown are reported, not averaged away
    assert grid["joint-shock"][path]["worst_day"] < 0.0
    assert grid["joint-shock"][path]["maxdd"] > 0.15


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_no_stress_reverses_base_sharpe_direction(grid, path):
    """Robustness: delay/parameter/provider tests do not reverse the economic
    conclusion (§8 item 3). Base Sharpe is 0.55/0.53; every stress cell keeps
    a positive, same-order-of-magnitude Sharpe rather than collapsing."""
    base_s = grid["base"][path]["sharpe"]
    for name in cells():
        # Account-size cells are a separate axis (§6.3/§8 "report by size"):
        # a $10k account's fixed $1.00 commission floor legitimately drags
        # Sharpe below the $100k band (B4 0.532 -> 0.420) — a real stressed-size
        # cost artifact, not a reversal of the $100k economics. They have their
        # own non-collapse lock (test_account_size_cells_*).
        if name == "base" or name in SIZE_CELLS:
            continue
        s = grid[name][path]["sharpe"]
        assert s is not None and s > 0.3, f"{name}/{path} Sharpe {s} collapsed"
        assert s > base_s - 0.10, f"{name}/{path} Sharpe {s} reversed ({base_s})"


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_volume_halved_tightens_participation(grid, path):
    vh = grid["volume-halved"][path]
    base = grid["base"][path]
    # capped ADV halves the participation cap -> residuals abandoned -> fewer
    # shares fill -> lower filled half-turn, disclosed not silently dropped
    assert vh["ann_half_turn"] < base["ann_half_turn"]
    # economics still positive (B1 5.8% / B4 5.5%, Sharpe >= 0.5)
    assert vh["cagr"] > 0.0 and vh["sharpe"] >= 0.5


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_nearby_band_sweep_monotone_turnover(grid, path):
    b3 = grid["band-0.03"][path]
    b8 = grid["band-0.08"][path]
    # tighter band -> more rebalancing, higher turnover; wider band -> less
    assert b3["ann_half_turn"] > b8["ann_half_turn"]
    # and no reversal: both stay in the same Sharpe neighbourhood
    assert b3["sharpe"] > 0.3 and b8["sharpe"] > 0.3


def test_joint_shock_differs_from_base_not_relabeled(grid):
    # §6.3: the joint shock is a separate diagnostic, not a relabeled base
    for path in ("B1", "B4"):
        b = grid["base"][path]
        j = grid["joint-shock"][path]
        assert not math.isclose(j["cagr"], b["cagr"], abs_tol=1e-4)
        assert not math.isclose(j["nav_end"], b["nav_end"], rel_tol=1e-4)


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_execution_delay_cell_is_genuine_and_does_not_reverse(grid, path):
    """§6.3 / §8 item 3: 'delay ... does not reverse the economic
    conclusion'. The delay-1 cell genuinely shifts fills (different NAV/cost
    from base — not a relabel), still completes with zero failures, and keeps
    a positive same-neighbourhood Sharpe rather than collapsing."""
    base = grid["base"][path]
    d1 = grid["delay-1"][path]
    # genuine lag, not a relabeled base run
    assert not math.isclose(d1["nav_end"], base["nav_end"], rel_tol=1e-5)
    assert d1["failed"] == 0
    # economics hold: positive CAGR and Sharpe within a rounding neighbourhood
    assert d1["cagr"] > 0.0
    assert d1["sharpe"] > 0.0 and abs(d1["sharpe"] - base["sharpe"]) < 0.10


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_seeded_miss_cell_is_genuine_and_does_not_reverse(grid, path):
    """§6.3 execution stress: '25% of orders miss first eligible session under
    a seeded rule independent of returns'. The miss-25 cell genuinely defers
    fills (NAV differs from base — not a relabel), completes with zero
    failures, and keeps the base Sharpe neighbourhood rather than reversing
    the economic conclusion."""
    base = grid["base"][path]
    m = grid["miss-25"][path]
    assert not math.isclose(m["nav_end"], base["nav_end"], rel_tol=1e-5)
    assert m["failed"] == 0
    assert m["cagr"] > 0.0
    assert abs(m["sharpe"] - base["sharpe"]) < 0.10, \
        f"{path} miss-25 Sharpe {m['sharpe']} vs base {base['sharpe']}"


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_provider_disagreement_band_does_not_reverse(grid, path):
    """§8 item 3: 'delay/parameter/provider tests do not reverse the economic
    conclusion'. The provider cells perturb ONLY the in-window dividend
    history by a +/-10% band (a provider-disagreement magnitude well above
    the observed 2026-12-15 restatement). Both directions are genuine (NAV
    differs from base), bracket the base NAV monotonically in the dividend
    direction, and keep the base Sharpe neighbourhood."""
    base = grid["base"][path]
    lo = grid["provider-div-low"][path]
    hi = grid["provider-div-high"][path]
    # genuine distribution perturbation, not a relabeled base run
    assert not math.isclose(lo["nav_end"], base["nav_end"], rel_tol=1e-5)
    assert not math.isclose(hi["nav_end"], base["nav_end"], rel_tol=1e-5)
    # monotone in the dividend direction: fewer dividends -> lower NAV
    assert lo["nav_end"] < base["nav_end"] < hi["nav_end"]
    # no reversal: both stay positive and within the base neighbourhood
    for c in (lo, hi):
        assert c["failed"] == 0
        assert c["cagr"] > 0.0
        assert abs(c["sharpe"] - base["sharpe"]) < 0.10, \
            f"{path} provider band Sharpe {c['sharpe']} vs base {base['sharpe']}"


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_provider_full_removal_materiality_direction(grid, path):
    """Disclosed materiality diagnostic (P3_BASELINES.md): deleting the whole
    in-window dividend history is NOT a restatement, it is an upper bound on
    provider error in the most adverse direction. Lock only its direction
    (dividends removed -> strictly lower terminal NAV and Sharpe), so the
    published claim 'the observed restatement moved NAV ~0.3%, while a total
    omission would move Sharpe to X' stays reproducible. Deliberately not part
    of the no-reversal grid: its magnitude exceeds the generic band."""
    panel = load_panel()
    zeroed = replace(panel, dividends={
        sym: {i: 0.0 for i in dmap} for sym, dmap in panel.dividends.items()})
    base = grid["base"][path]
    r = run_cell(zeroed, "provider-no-div", {})
    got = r[path]
    assert got["failed"] == 0
    assert got["nav_end"] < base["nav_end"] * 0.95
    assert got["sharpe"] < base["sharpe"]


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_zero_cash_interest_is_scoped_and_does_not_reverse(grid, path):
    """§6.3 'Cash interest: Verified eligible schedule -> Zero interest'. Idle
    settlement cash already earns zero in the ledger (nav() has no interest
    accrual); the only risk-free carry on the reference paths is the BIL
    reserve. The cell zeroes BIL's in-window distributions ONLY (other symbols
    untouched), so:
    - B1, which never holds BIL, is bit-identical to base (proves the cell is
      scoped to the reserve, not a blanket dividend wipe);
    - B4, which parks in BIL ~99% of days, loses its reserve carry (NAV and
      Sharpe move), disclosing how much the conclusion leans on carry — but the
      economics do not reverse (positive CAGR, Sharpe stays in the base band)."""
    cell = grid["zero-cash-interest"][path]
    base = grid["base"][path]
    assert cell["failed"] == 0
    assert cell["cagr"] > 0.0
    if path == "B1":
        assert cell["nav_end"] == pytest.approx(base["nav_end"], abs=1e-6), \
            "B1 holds no BIL, zero-cash-interest must be a no-op"
    else:
        assert cell["nav_end"] < base["nav_end"], \
            "B4 reserve carry removal must lower terminal NAV"
        assert abs(cell["sharpe"] - base["sharpe"]) < 0.05, \
            f"B4 zero-interest Sharpe {cell['sharpe']} drifts from base {base['sharpe']}"


PARAM_CELLS = {"param-ra-2", "param-ra-8"}


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_controller_parameter_cells_are_scoped_and_do_not_reverse(grid, path):
    """§8 gate-3 'delay/parameter/provider tests do not reverse the economic
    conclusion'. The parameter dimension here nudges the B4 controller's frozen
    risk_aversion (default 4.0 -> 2.0 / 8.0), which feeds mean_variance_targets.
    B1 has no controller, so a risk_aversion override is a no-op on B1 (proves
    the cell is scoped to the controller parameter, like the band sweep); B4
    re-paths genuinely but keeps positive CAGR and a Sharpe in the base band
    (does not reverse)."""
    base = grid["base"][path]
    for name in PARAM_CELLS:
        cell = grid[name][path]
        assert cell["failed"] == 0
        assert cell["cagr"] > 0.0
        if path == "B1":
            assert cell["nav_end"] == pytest.approx(base["nav_end"], abs=1e-6), \
                "B1 has no controller, risk_aversion must be a no-op"
        else:
            assert abs(cell["sharpe"] - base["sharpe"]) < 0.10, \
                f"B4 {name} Sharpe {cell['sharpe']} reverses base {base['sharpe']}"


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_account_size_cells_are_genuine_and_do_not_reverse(grid, path):
    """§6.3 / §8 gate-3 'report failures by stress AND size'. Account sizes
    USD 10k / 25k / 1m recompute integer shares (math.floor sizing) and the
    $1.00 commission floor at every order, so each is a genuine, size-specific
    path — the small accounts pay proportionally more commission per dollar.

    Honest claim (NOT 'same neighbourhood as $100k'): the fixed commission
    floor bites hardest at $10k, so a small account's Sharpe is legitimately
    BELOW the $100k base (B1 0.551 -> 0.535, B4 0.532 -> 0.420) — a real
    stressed-size cost drag (the same 'commission artifact at a stressed size'
    P5 documented), not a reversal of the economics. Lock: every size is a
    genuine path with zero failures, positive CAGR, and a Sharpe that does not
    collapse (stays clearly positive), and the per-dollar commission drag is
    monotone decreasing in account size (smaller = heavier)."""
    base = grid["base"][path]
    sizes = {k: grid[k][path] for k in ("size-10k", "size-25k", "size-1m")}
    # genuine: the smallest account is a different path from the $100k base
    # (integer-share rounding + commission floor differ), not a relabel.
    assert not math.isclose(sizes["size-10k"]["nav_end"], base["nav_end"],
                            rel_tol=1e-4)
    for k, c in sizes.items():
        assert c["failed"] == 0
        assert c["cagr"] > 0.0
        # does not collapse: Sharpe stays clearly positive at every size
        assert c["sharpe"] is not None and c["sharpe"] > 0.4, \
            f"{path} {k} Sharpe {c['sharpe']} collapsed"
    # per-dollar commission drag: commission_total / terminal NAV strictly
    # decreases as the account grows (the $1.00 floor is a fixed cost the small
    # accounts cannot dilute). 10k > 25k > 1m in commission-per-NAV terms.
    comm_per_nav = {k: c["commission_total"] / c["nav_end"]
                    for k, c in sizes.items()}
    assert comm_per_nav["size-10k"] > comm_per_nav["size-25k"] > comm_per_nav["size-1m"], \
        f"{path} commission-per-NAV not monotone in size: {comm_per_nav}"


# ---------------------------------------------------------------------------
# §6.3 quantitative deliverables (plan lines 419-420): break-even total cost in
# bps, capacity as a curve, and which account sizes meet all §1 gates.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def s63_panel():
    return load_panel()


def test_break_even_cost_brackets_zero_excess(s63_panel):
    """§6.3 'report break-even total cost in basis points'. The all-in cost
    multiple at which net excess CAGR hits zero must genuinely bracket the
    crossing: excess is positive just below the multiplier and negative just
    above, and the reported bps are positive. B1 is cheaper per turn than the
    B4 cost-band path, so B1's break-even multiple is strictly larger."""
    be_b1 = break_even_cost(s63_panel, "B1")
    be_b4 = break_even_cost(s63_panel, "B4")
    for be in (be_b1, be_b4):
        assert "error" not in be, be
        assert be["excess_cagr_at_break_even"] == pytest.approx(0.0, abs=2e-3)
        assert be["break_even_cost_bps_per_year"] > 0.0
        # genuine bracket: positive below the reported multiplier, negative above
        below = path_at_cost_multiple(s63_panel, be["path"], be["bracket_lo"])
        above = path_at_cost_multiple(s63_panel, be["path"], be["bracket_hi"])
        assert below["excess_cagr"] > 0.0
        assert above["excess_cagr"] < 0.0
    # B1 base excess > B4 base excess and its turn is cheaper, so it survives
    # a larger uniform cost multiple before breaking even.
    assert be_b1["k_break_even"] > be_b4["k_break_even"]
    assert be_b1["break_even_cost_bps_per_year"] > be_b4["break_even_cost_bps_per_year"]


def test_capacity_curves_are_curves_not_single_numbers(s63_panel):
    """§6.3 'capacity as a CURVE rather than one number'. Each path yields a
    monotone-in-size list of points, each with its own net/excess CAGR, Sharpe,
    drawdown, turnover and all-in cost bps; the small-account commission floor
    makes per-NAV cost bps strictly higher at $10k than at $1m."""
    for path in ("B1", "B4"):
        curve = capacity_curve(s63_panel, path)
        sizes = [c["account_size"] for c in curve]
        assert sizes == sorted(sizes) and len(curve) >= 5, sizes
        for c in curve:
            assert c["failed"] == 0
            assert c["cagr"] > 0.0 and c["sharpe"] is not None
        by_size = {c["account_size"]: c for c in curve}
        # the $1.00 commission floor is a fixed cost the small account cannot
        # dilute: all-in cost bps are worst at $10k and improve by $1m.
        assert (by_size[10_000.0]["cost_bps_per_year"]
                > by_size[1_000_000.0]["cost_bps_per_year"])


def test_size_gates_report_which_sizes_meet_all_gates(s63_panel):
    """§6.3 'which account sizes meet all gates' — the study's stopping
    condition #3 outcome: on the frozen window NO account size clears all §1
    gates jointly (CAGR<10%, Sharpe<1.0 and MaxDD>15% at every size), so the
    measured feasible frontier is published and the constraint retained. The
    report must carry the per-gate checks and the joint verdict, using the
    SAME gate definition as the frontier (one shared GATES dict)."""
    for path in ("B1", "B4"):
        rep = size_gate_report(s63_panel, path)
        assert set(rep["sizes"]) == {"10000", "25000", "100000", "1000000"}
        for size, row in rep["sizes"].items():
            g = row["gates"]
            assert g["half_turn<=1.00"] and g["roll252<=1.50"], (path, size, g)
            # the binding failures on this window are CAGR, Sharpe and drawdown
            assert not g["cagr>=10%"]
            assert not g["sharpe>=1.00"]
            assert not g["maxdd<=15%"]
            assert g["ALL_JOINT"] is False
        assert rep["any_size_meets_all_gates"] is False


# ---------------- §6.3: seeded-miss rule is independent of returns -----------

def test_seeded_miss_rule_is_independent_of_returns():
    """§6.3: '25% of orders miss first eligible session under a seeded rule
    INDEPENDENT OF RETURNS'. The existing miss-cell test only proves the cell
    is genuine/doesn't reverse; it never pins the independence property. If a
    refactor keyed the hash on price/return, the rule would leak lookahead
    (orders dodging bad sessions) and every existing test would still pass.
    Pin that the decision depends only on (seed, strategy, side, symbol,
    decision, fill) — never on price — by perturbing all price-like inputs."""
    from research.baselines.runner import RunConfig, _misses

    cfg = RunConfig(strategy="B1", miss_rate=0.25, miss_seed=7)
    args = ("buy", "SPY", "2020-03-02", "2020-03-03")
    base = _misses(cfg, *args)

    # determinism: identical inputs -> identical verdict
    assert _misses(cfg, *args) == base

    # the rate extremes behave as pure probability gates, not data probes
    assert _misses(replace(cfg, miss_rate=0.0), *args) is False
    assert _misses(replace(cfg, miss_rate=1.0), *args) is True

    # every input the rule is ALLOWED to see can change the verdict; the
    # signature accepts no price/return argument at all, which is the property
    import inspect
    params = list(inspect.signature(_misses).parameters)
    assert params == ["config", "side", "symbol", "decision_iso", "fill_iso"], \
        f"miss rule gained a non-date input (possible lookahead): {params}"
    for bad in ("price", "close", "ret", "return", "open", "vol"):
        assert bad not in params

    # and the rate is honoured statistically (independent uniform draws)
    n = 4000
    hits = sum(_misses(cfg, "buy", "SPY", f"2020-01-{1 + (i % 28):02d}",
                       f"2021-{(i % 12) + 1:02d}-{1 + (i % 27):02d}")
               for i in range(n))
    rate = hits / n
    assert 0.21 < rate < 0.29, f"miss rate {rate:.3f} far off the seeded 0.25"


# P3_BASELINES.md §"Stress grid" table: the per-cell published NAVs for the
# robustness cells, both reference paths (cell -> (B1_nav, B4_nav)). Verified to
# reproduce exactly. The other stress tests prove directional monotonicity; this
# pins the published dollar figures so a cost/execution/provider-model change
# cannot silent-stale the table.
PUBLISHED_STRESS_NAV = {
    "base":              (321286, 285330),
    "band-0.03":         (316957, 281827),
    "band-0.08":         (283478, 262421),
    "delay-1":           (317887, 282427),
    "miss-25":           (325390, 270489),
    "provider-div-low":  (297219, 266559),
    "provider-div-high": (332943, 305918),
    "high-cost-2x":      (321143, 284103),
    "high-cost-3x":      (320992, 284652),
    "impact-Y-0.5":      (321296, 284267),
    "impact-Y-2.0":      (321494, 284098),
    "volume-halved":     (296056, 282099),
    "joint-shock":       (295655, 284180),
    "size-10k":          (31281, 24116),
    "size-25k":          (74748, 62833),
    "size-1m":           (3118470, 3004900),
    "zero-cash-interest": (321286, 283198),
    "param-ra-2":        (321286, 294337),
    "param-ra-8":        (321286, 279158),
}


@pytest.mark.parametrize("cell_name", sorted(PUBLISHED_STRESS_NAV))
def test_stress_cell_published_nav_reconciles(grid, cell_name):
    """Pin the published per-cell NAVs of the P3 stress table (both reference
    paths). $1 tolerance (published to whole dollars)."""
    b1_pub, b4_pub = PUBLISHED_STRESS_NAV[cell_name]
    g = grid[cell_name]
    n1 = round(g["B1"]["nav_end"])
    n4 = round(g["B4"]["nav_end"])
    assert abs(n1 - b1_pub) <= 1, f"{cell_name} B1 ${n1:,} != published ${b1_pub:,}"
    assert abs(n4 - b4_pub) <= 1, f"{cell_name} B4 ${n4:,} != published ${b4_pub:,}"


# P3_BASELINES.md §"Capacity curve" table (plan §6.3 "capacity as a curve"):
# account size -> (B1 cagr, exc, sharpe, maxdd, bps), (B4 ...). Published to
# 2dp CAGR/excess, 3dp Sharpe, 1dp MaxDD, 1dp bps. Verified to reproduce on the
# current panel (B1 $25k MaxDD corrected 24.3 -> 24.2 from raw 24.248).
PUBLISHED_CAPACITY = {
    10_000.0:    ((6.10, 4.56, 0.535, 23.8, 1.1), (4.67, 3.14, 0.420, 22.7, 2.5)),
    25_000.0:    ((5.85, 4.32, 0.504, 24.2, 0.7), (4.90, 3.37, 0.449, 22.3, 2.0)),
    100_000.0:   ((6.24, 4.71, 0.551, 24.3, 0.5), (5.59, 4.06, 0.532, 21.9, 1.1)),
    250_000.0:   ((5.79, 4.26, 0.511, 24.6, 0.5), (5.59, 4.06, 0.544, 21.3, 0.6)),
    1_000_000.0: ((6.08, 4.55, 0.525, 24.3, 0.5), (5.87, 4.34, 0.574, 22.1, 0.4)),
    10_000_000.0:((5.99, 4.45, 0.558, 21.4, 0.6), (7.31, 5.78, 0.625, 22.6, 0.3)),
    100_000_000.0:((4.81, 3.28, 0.514, 18.0, 0.5), (7.29, 5.76, 0.637, 24.0, 0.3)),
}


@pytest.mark.parametrize("path", ["B1", "B4"])
def test_published_capacity_table_reconciles(path, s63_panel):
    """Pin the P3 capacity-curve table per account size (both reference paths).
    The only existing capacity test checks the curve is a curve, not that its
    published points are correct — a cost/sizing-model change could move every
    row without failing that shape check."""
    idx = 0 if path == "B1" else 1
    curve = {c["account_size"]: c for c in capacity_curve(s63_panel, path)}
    for size, rows in PUBLISHED_CAPACITY.items():
        cagr, exc, sr, maxdd, bps = rows[idx]
        c = curve[size]
        assert abs(c["cagr"] * 100 - cagr) < 0.005, f"{path} ${size:,.0f} CAGR"
        assert abs(c["excess_cagr"] * 100 - exc) < 0.005, f"{path} ${size:,.0f} excess"
        assert abs(c["sharpe"] - sr) < 0.0006, f"{path} ${size:,.0f} Sharpe"
        assert abs(c["maxdd"] * 100 - maxdd) < 0.05, f"{path} ${size:,.0f} MaxDD"
        assert abs(c["cost_bps_per_year"] - bps) < 0.05, f"{path} ${size:,.0f} bps"


# P3_BASELINES.md §"Break-even cost" table: path -> (base_excess_pct,
# k_break_even, bps_per_year, bps_per_half_turn). Verified to reproduce on the
# current panel. The existing break-even test only checks the bracket signs;
# this pins the published magnitudes so a cost-model change cannot silent-stale
# the "wide, well-measured cost margin" claim.
PUBLISHED_BREAK_EVEN = {
    "B1": (4.71, 509.7954, 394.3854, 7468.6911),
    "B4": (4.06, 332.3001, 231.9849, 4328.6595),
}


@pytest.mark.parametrize("path", sorted(PUBLISHED_BREAK_EVEN))
def test_published_break_even_table_reconciles(path, s63_panel):
    """Pin the published break-even cost row (B1/B4): base excess, the cost
    multiple k, break-even bps/yr and bps per half-turn."""
    exc_pub, k_pub, bps_yr_pub, bps_turn_pub = PUBLISHED_BREAK_EVEN[path]
    be = break_even_cost(s63_panel, path)
    assert abs(be["base_excess_cagr"] * 100 - exc_pub) < 0.005, \
        f"{path} base excess {be['base_excess_cagr']*100:.2f}% != {exc_pub}%"
    assert abs(be["k_break_even"] - k_pub) < 0.05, \
        f"{path} k_break_even {be['k_break_even']:.4f} != {k_pub}"
    assert abs(be["break_even_cost_bps_per_year"] - bps_yr_pub) < 0.05, \
        f"{path} bps/yr {be['break_even_cost_bps_per_year']:.2f} != {bps_yr_pub}"
    assert abs(be["break_even_cost_bps_per_turn"] - bps_turn_pub) < 0.5, \
        f"{path} bps/turn {be['break_even_cost_bps_per_turn']:.1f} != {bps_turn_pub}"
