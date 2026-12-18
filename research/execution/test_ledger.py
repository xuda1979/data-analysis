"""Required implementation tests for the unlevered_v1 funded replay (plan §9).

Covers the mandated test list:
- hand-computed 2/3-asset portfolios: buy-and-hold drift causes no trades;
  full rotation pays both legs; entry/exit fees charged; rounding cannot overdraw
- corporate actions: split changes shares without profit; missing dividends/delistings cannot pass
- timing: after-close info cannot fill at same close; new holdings don't earn overnight move
- costs: zero order, tiny order, minimum/cap transitions, no impact double-counting
- settlement: T+2/T+1 transition, cash-account constraint, receivables not spendable
- evaluation: turnover definitions (establishment tau=0.5, rotation g=2)

Run: .venv/bin/python -m pytest research/execution/test_ledger.py -q
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest

from research.execution.ledger import (Fill, Ledger, LedgerError, Order,
                                       commission, price_impact_cost,
                                       settlement_days)


def mk(when=date(2026, 1, 5)):
    return Ledger(initial_cash=100_000.0)


def buy_order(symbol, shares, price, session=date(2026, 1, 6), origin="test"):
    return Order(symbol, "buy", shares, price, session, origin,
                 decision_session=date(2026, 1, 5))


def sell_order(symbol, shares, price, session=date(2026, 1, 6), origin="test"):
    return Order(symbol, "sell", shares, price, session, origin,
                 decision_session=date(2026, 1, 5))


COST = dict(adv_dollars=10_000_000.0, daily_vol=0.01,
            half_spread=0.0002, extra_slippage=0.0002, impact_coeff=1.0,
            max_participation=0.10)  # 10% of ADV: cap never binds in these unit tests
# separate, explicit participation-cap tests use max_participation=0.001 (the
# frozen base research case) to exercise the partial-fill path.


# ---------- commission arithmetic (IBKR Pro schedules) -------------------------

def test_commission_zero_for_zero_shares():
    assert commission(0, 100.0) == 0.0


def test_commission_fixed_minimum():
    # 5 shares @ $100: rate*Q = 0.025 -> min $1 applies -> $1 (20bp of $500)
    assert commission(5, 100.0) == pytest.approx(1.00)


def test_commission_fixed_above_minimum():
    # 400 shares @ $50: 0.005*400 = $2.00
    assert commission(400, 50.0) == pytest.approx(2.00)


def test_commission_cap_one_percent():
    # 3 shares @ $5: rate*Q = 0.015 -> min $1; cap = 1% * 15 = $0.15 -> capped
    assert commission(3, 5.0) == pytest.approx(0.15)


def test_commission_tiered_minimum():
    assert commission(10, 100.0, "ibkr_pro_tiered") == pytest.approx(0.35)
    assert commission(1000, 10.0, "ibkr_pro_tiered") == pytest.approx(3.50)


def test_commission_illustrative_arithmetic_from_plan():
    # Plan §6.2: 5@100 = $1 min = 20bp; 50@100 = $1 = 2bp
    assert commission(5, 100.0) / 500 == pytest.approx(0.0020)
    assert commission(50, 100.0) / 5000 == pytest.approx(0.0002)


# ---------- impact model --------------------------------------------------------

def test_impact_requires_volume():
    with pytest.raises(LedgerError):
        price_impact_cost(10, 100.0, 0.0, 0.01, half_spread=0.0002, extra_slippage=0.0002)


def test_impact_zero_for_zero_shares_and_scales_with_sqrt_participation():
    assert price_impact_cost(0, 100.0, 1e6, 0.01, half_spread=0, extra_slippage=0) == 0.0
    small = price_impact_cost(100, 100.0, 1e6, 0.01, half_spread=0, extra_slippage=0)
    large = price_impact_cost(10_000, 100.0, 1e6, 0.01, half_spread=0, extra_slippage=0)
    assert 0 < small < large
    # 100x shares -> rho 100x -> sqrt ~10x on the impact term (small here, but present)
    assert large > small * 90


def test_impact_terms_dimensionless_and_additive():
    c = price_impact_cost(100, 50.0, 5e6, 0.0,
                          half_spread=0.0002, extra_slippage=0.0002, impact_coeff=0)
    assert c == pytest.approx(5000 * 0.0004)


# ---------- settlement regimes ---------------------------------------------------

def test_settlement_regime_transition():
    assert settlement_days(date(2020, 1, 2)) == 2      # T+2 era
    assert settlement_days(date(2024, 5, 24)) == 2     # last T+2 trade date
    assert settlement_days(date(2024, 5, 28)) == 1     # T+1 from this date
    assert settlement_days(date(1990, 1, 2)) == 3      # T+3 era


def test_sell_proceeds_not_spendable_until_settled():
    led = mk()
    led.execute(buy_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    led._receive_settlements(date(2026, 1, 6))
    cash_after_buy = led.settled_cash
    led.execute(sell_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    # proceeds unsettled: settled cash unchanged by the sell (only buy deducted earlier)
    assert led.settled_cash == pytest.approx(cash_after_buy)
    assert sum(led.unsettled_proceeds.values()) > 0
    # Same-session (T+1 = 1/7) buy auto-receives the 1/7 settlement, which is
    # correct settlement accounting. To show proceeds are NOT spendable before
    # settlement, buy on 1/6 BEFORE the settle date: cash is only the buy residual.
    led2 = mk()
    led2.execute(buy_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    led2._receive_settlements(date(2026, 1, 6))
    led2.execute(sell_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    big = led2.execute(buy_order("TLT", 1000, 90.0, session=date(2026, 1, 6)),
                       fill_price=90.0, **COST)
    assert big.status in ("rejected", "partial")  # unsettled $9,992 unusable on 1/6
    assert big.shares_filled * 90.0 + big.commission_usd + big.friction_usd <= cash_after_buy + 1e-6


def test_settlement_arrives_and_is_spendable():
    led = mk()
    led.execute(buy_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    led.execute(sell_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    led._receive_settlements(date(2026, 1, 7))  # T+1 after 2024-05-28
    assert led.settled_cash > 0
    assert led.unsettled_proceeds == {}
    led.execute(buy_order("TLT", 10, 90.0, session=date(2026, 1, 7)),
                fill_price=90.0, **COST)
    led.assert_invariants({"SPY": 100.0, "TLT": 90.0})


# ---------- funding constraints ---------------------------------------------------

def test_buy_cannot_overdraw_cash():
    led = mk()
    # order 2000 shares @ $100 = $200k > $100k cash: resized down or rejected
    fill = led.execute(buy_order("SPY", 2000, 100.0), fill_price=100.0, **COST)
    assert fill.status in ("rejected", "partial")
    assert led.settled_cash >= 0
    if fill.shares_filled:
        # resized: gross + costs <= 100k
        assert fill.shares_filled * 100.0 + fill.commission_usd + fill.friction_usd <= 100_000 + 1e-6
    led.assert_invariants({"SPY": 100.0})


def test_tiny_buy_rejected_not_rounded_into_debt():
    led = Ledger(initial_cash=1.5)  # barely above the $1 commission minimum
    fill = led.execute(buy_order("SPY", 10, 100.0), fill_price=100.0, **COST)
    assert fill.status == "rejected" and fill.shares_filled == 0
    assert led.settled_cash == pytest.approx(1.5)
    led.assert_invariants({"SPY": 100.0})


def test_shares_never_negative_no_shorting():
    led = mk()
    led.execute(buy_order("SPY", 10, 100.0), fill_price=100.0, **COST)
    # sell of 100 vs 10 held: ledger clamps to held shares (no exception, no short)
    fill = led.execute(sell_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    pos = led.positions["SPY"]
    assert pos.shares == 0.0 and pos.cost_basis == 0.0
    assert fill.shares_filled == pytest.approx(10.0)
    assert fill.status == "partial"  # 10 of 100 filled
    # selling with no position at all is rejected
    fill2 = led.execute(sell_order("SPY", 5, 100.0, session=date(2026, 1, 7)),
                        fill_price=100.0, **COST)
    assert fill2.status == "rejected" and fill2.shares_filled == 0


def test_1x_exposure_cap_enforced_at_mark():
    # Funding math implies risky <= NAV whenever cash >= 0, so the loud check is
    # on the SIZING path: an oversize buy must be resized/rejected, never filled
    # into negative cash (which is what would breach 1x).
    led = mk()
    fill = led.execute(buy_order("SPY", 2000, 100.0), fill_price=100.0, **COST)
    assert fill.status == "partial"          # 2000*100 = 200k > 100k cash
    assert fill.shares_filled * 100.0 < 100_000
    assert led.settled_cash >= 0
    led.assert_invariants({"SPY": 100.0})    # risky < NAV, no borrowing
    # and a hostile mark (price x2.5) keeps invariant TRUE by construction
    led.assert_invariants({"SPY": 250.0})


# ---------- timing / causality ------------------------------------------------------

def test_order_cannot_fill_same_session_as_decision():
    with pytest.raises(LedgerError):
        Order("SPY", "buy", 1, 100.0, date(2026, 1, 5), "t", decision_session=date(2026, 1, 5))


def test_order_cannot_fill_before_decision():
    with pytest.raises(LedgerError):
        Order("SPY", "buy", 1, 100.0, date(2026, 1, 4), "t", decision_session=date(2026, 1, 5))


def test_new_shares_do_not_earn_overnight_move():
    # The old portfolio owns the overnight move (plan §6.1): a decision after
    # close t buying at open t+1 means the NAV path from close t to open t+1
    # belongs to the OLD holdings only. Verify via fill math: day t NAV uses
    # old positions; the fill at open t+1 sets the new basis.
    led = mk()
    led.execute(buy_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    nav_t0 = led.nav({"SPY": 100.0})
    # overnight gap +10%: NAV at t+1 open = cash + 100*110
    nav_open = led.nav({"SPY": 110.0})
    assert nav_open - nav_t0 == pytest.approx(100 * 10.0)
    # a second position bought AT the open (fill_price=110) does not include the gap
    led.execute(buy_order("TLT", 10, 110.0, session=date(2026, 1, 7)),
                fill_price=110.0, **COST)
    pos = led.positions["TLT"]
    assert pos.shares == 10 and pos.cost_basis == pytest.approx(1100.0)


# ---------- participation cap --------------------------------------------------------

def test_participation_cap_partial_fill():
    led = mk()
    # ADV $1M, cap 0.1% -> max $1000 notional -> 10 shares @ $100
    fill = led.execute(buy_order("SPY", 500, 100.0), fill_price=100.0,
                       adv_dollars=1_000_000.0, daily_vol=0.01,
                       half_spread=0.0002, extra_slippage=0.0002, max_participation=0.001)
    assert fill.status == "partial"
    assert fill.shares_filled == pytest.approx(10.0)


def test_participation_cap_defines_partial_fill_boundary():
    # frozen base research case: 0.1% of trailing 20-session avg dollar volume.
    # ADV $10M -> $10k notional cap -> 100 shares @ $100
    led = mk()
    fill = led.execute(buy_order("SPY", 500, 100.0), fill_price=100.0,
                       adv_dollars=10_000_000.0, daily_vol=0.01,
                       half_spread=0.0002, extra_slippage=0.0002, max_participation=0.001)
    assert fill.status == "partial"
    assert fill.shares_filled == pytest.approx(100.0)


# ---------- hand-computed portfolio math ---------------------------------------------

def test_buy_and_hold_drift_causes_no_trades():
    # Drifted weights require NO order generation: required trades must come from
    # marked drifted shares, not consecutive target weights (plan §6.4).
    led = mk()
    led.execute(buy_order("SPY", 300, 100.0), fill_price=100.0, **COST)
    led.execute(buy_order("IEF", 500, 80.0), fill_price=80.0, **COST)
    n_fills_before = len(led.fills)
    # price moves: SPY +50%, IEF flat. Weights drift but shares are unchanged.
    marks = {"SPY": 150.0, "IEF": 80.0}
    led.assert_invariants(marks)
    # The ledger itself generates no orders on marks:
    assert len(led.fills) == n_fills_before
    assert led.turnover_notional_total == pytest.approx(300 * 100.0 + 500 * 80.0)


def test_full_rotation_pays_both_legs():
    led = mk()
    led.execute(buy_order("SPY", 500, 100.0), fill_price=100.0, **COST)
    led.execute(sell_order("SPY", 500, 100.0), fill_price=100.0, **COST)
    led._receive_settlements(date(2026, 1, 7))
    led.execute(buy_order("TLT", 500, 95.0, session=date(2026, 1, 8),
                          origin="t2"), fill_price=95.0, **COST)
    # all three legs charged: SPY entry 50k + SPY exit 50k + TLT entry 47.5k.
    # The pure rotation itself (exit + re-entry) is 97.5k; a FULL 100%->100%
    # rotation of the whole NAV would be g=2, tau=1 (checked at portfolio level in P3)
    assert led.turnover_notional_total == pytest.approx(50_000.0 + 50_000.0 + 47_500.0)
    # commission charged on all three fills (entry, exit, re-entry)
    assert led.commission_total == pytest.approx(
        commission(500, 100.0) + commission(500, 100.0) + commission(500, 95.0))


def test_no_cost_double_counting():
    led = mk()
    before = led.nav({})
    led.execute(buy_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    after = led.nav({"SPY": 100.0})
    fill = led.fills[-1]
    # At mark=fill_price the gross converts 1:1 into shares: NAV drop = costs exactly once
    assert before - after == pytest.approx(fill.commission_usd + fill.friction_usd)
    # and a hand-computed two-asset NAV matches component sums (no double count)
    f1 = led.fills[0]
    assert after == pytest.approx(100_000 - f1.commission_usd - f1.friction_usd)


def test_hand_computed_two_asset_nav():
    led = mk()
    f1 = led.execute(buy_order("SPY", 100, 100.0), fill_price=100.0, **COST)
    f2 = led.execute(buy_order("IEF", 400, 90.0), fill_price=90.0, **COST)
    marks = {"SPY": 100.0, "IEF": 90.0}
    # 100*100 + 400*90 = 46,000 risky; cash = 100k - 10,000 - 36,000 - costs
    spent = f1.shares_filled * 100.0 + f2.shares_filled * 90.0
    costs = (f1.commission_usd + f1.friction_usd + f2.commission_usd + f2.friction_usd)
    assert led.settled_cash == pytest.approx(100_000 - spent - costs)
    assert led.nav(marks) == pytest.approx(100_000 - costs)  # no double count
    assert costs > 0


# ---------- corporate actions ---------------------------------------------------------

def test_split_changes_shares_without_profit():
    led = mk()
    led.execute(buy_order("VWO", 100, 50.0), fill_price=50.0, **COST)
    nav_pre = led.nav({"VWO": 50.0})
    # 2:1 split: shares double, price halves; NAV unchanged, no trade generated
    pos = led.positions["VWO"]
    pos.shares *= 2
    pos.cost_basis *= 2
    assert led.nav({"VWO": 25.0}) == pytest.approx(nav_pre)
    led.assert_invariants({"VWO": 25.0})


def test_dividend_missing_data_cannot_create_false_pass():
    # A dividend with no ex-date record cannot be credited: the panel either has
    # the event or it doesn't; missing dividends reduce total return honestly.
    led = mk()
    led.execute(buy_order("IEF", 100, 90.0), fill_price=90.0, **COST)
    # simulate: no dividend event in data -> NAV uses price only
    nav = led.nav({"IEF": 91.0})
    assert nav == pytest.approx(led.settled_cash + 100 * 91.0)
    # and a delisted security (no mark) must not vanish: unmarked -> excluded
    # from market value but shares retained (valuation gap, per plan §3.4)
    pos = led.positions["IEF"]
    assert pos.shares == 100


# ---------- turnover definitions -------------------------------------------------------

def test_establishment_turnover_half():
    # Cost equation uses |Q|*ref_price; establishment of ~100k on 100k NAV
    # gives g ~ 1.0, tau ~ 0.5 (plan §6.4). COST fixture uses a 10% cap so the
    # participation limit does not bind here.
    led = mk()
    led.execute(buy_order("SPY", 1000, 100.0), fill_price=100.0, **COST)
    g = led.turnover_notional_total / 100_000.0
    assert g == pytest.approx(1.0, abs=0.01)
    assert g / 2 == pytest.approx(0.5, abs=0.005)  # tau = 0.5 for establishment


def test_ledger_rejects_bad_construction():
    with pytest.raises(LedgerError):
        Ledger(initial_cash=0)
    with pytest.raises(LedgerError):
        Ledger(initial_cash=-5)


# ---------- §9 Operations: partial-fill accumulation / falling ADV / stale quote --

def test_partial_fill_accumulation_sums_shares_and_costs_once_each():
    # §9: successive partial fills accumulate shares, and each leg charges its
    # own commission/friction exactly once (no double count across legs).
    led = mk()
    cap = dict(adv_dollars=100_000.0, daily_vol=0.01, half_spread=0.0002,
               extra_slippage=0.0002, max_participation=0.10)  # $10k cap -> 100 sh
    f1 = led.execute(buy_order("SPY", 150, 100.0), fill_price=100.0, **cap)
    f2 = led.execute(buy_order("SPY", 50, 100.0, session=date(2026, 1, 7),
                               origin="test2"), fill_price=100.0, **cap)
    assert f1.status == "partial" and f1.shares_filled == pytest.approx(100.0)
    assert f2.status == "filled" and f2.shares_filled == pytest.approx(50.0)
    assert led.positions["SPY"].shares == pytest.approx(150.0)
    expect_comm = (commission(100, 100.0) + commission(50, 100.0))
    assert led.commission_total == pytest.approx(expect_comm)
    assert led.cost_total == pytest.approx(f1.commission_usd + f1.friction_usd
                                           + f2.commission_usd + f2.friction_usd)
    led.assert_invariants({"SPY": 100.0})


def test_falling_adv_shrinks_fillable_quantity():
    # §9: falling liquidity -> smaller participation cap -> fewer shares fill.
    cap_hi = dict(adv_dollars=10_000_000.0, daily_vol=0.01, half_spread=0.0002,
                  extra_slippage=0.0002, max_participation=0.001)  # $10k -> 100 sh
    cap_lo = dict(cap_hi, adv_dollars=1_000_000.0)                   # $1k -> 10 sh
    a = mk().execute(buy_order("SPY", 500, 100.0), fill_price=100.0, **cap_hi)
    b = mk().execute(buy_order("SPY", 500, 100.0), fill_price=100.0, **cap_lo)
    assert a.shares_filled == pytest.approx(100.0)
    assert b.shares_filled == pytest.approx(10.0)
    assert b.shares_filled < a.shares_filled


def test_stale_quote_cost_uses_reference_price_not_fill_price():
    # §9: cost math must use the decision-time reference price, never the fill
    # price. A fill gapped far from ref charges the same commission (same share
    # count) and the same dimensionless friction — no lookahead into cost size.
    led = mk()
    # ref 100, fill 150 (stale quote resolved 50% away): commission rate-based
    # on shares so identical; friction is dimensionless on ref_price only.
    cap = dict(adv_dollars=10_000_000.0, daily_vol=0.01, half_spread=0.0002,
               extra_slippage=0.0002, max_participation=0.10)
    f = led.execute(buy_order("SPY", 10, 100.0), fill_price=150.0, **cap)
    ref_friction = price_impact_cost(10, 100.0, 10_000_000.0, 0.01,
                                     half_spread=0.0002, extra_slippage=0.0002)
    assert f.friction_usd == pytest.approx(ref_friction)
    assert f.commission_usd == pytest.approx(commission(10, 100.0))


def test_duplicate_order_id_rejected_before_any_mutation():
    # §9 Operations: duplicate order IDs. Re-submitting the same broker order
    # id must raise BEFORE any ledger mutation — no double fill, no double
    # cost, no cash movement, requested id already registered.
    led = mk()
    oid = 701
    first = buy_order("SPY", 100, 100.0, origin="test")
    first.order_id = oid
    f1 = led.execute(first, fill_price=100.0, **COST)
    assert f1.status == "filled" and oid in led.executed_ids
    cash_before = led.settled_cash
    pos_before = led.positions["SPY"].shares
    fills_before = len(led.fills)
    re = buy_order("SPY", 300, 100.0, origin="test")
    re.order_id = oid  # same id, bigger size: still a duplicate
    with pytest.raises(LedgerError) as ei:
        led.execute(re, fill_price=100.0, **COST)
    assert "duplicate order id 701" in str(ei.value)
    assert led.settled_cash == pytest.approx(cash_before)
    assert led.positions["SPY"].shares == pytest.approx(pos_before)
    assert len(led.fills) == fills_before
    assert oid in led.executed_ids


def test_distinct_order_ids_and_none_id_legacy_execute():
    # Distinct ids fill independently; id-less (None) legacy orders are never
    # deduplicated — past callers kept exact double-buy semantics.
    led = mk()
    a = buy_order("SPY", 10, 100.0, origin="test")
    a.order_id = 1
    b = buy_order("SPY", 10, 100.0, origin="test")
    b.order_id = 2
    c = buy_order("SPY", 10, 100.0, origin="test")
    c.order_id = 3
    for o in (a, b, c):
        led.execute(o, fill_price=100.0, **COST)
    assert led.positions["SPY"].shares == pytest.approx(30.0)
    legacy1 = buy_order("TLT", 10, 90.0, origin="test")
    legacy2 = buy_order("TLT", 10, 90.0, origin="test")
    led.execute(legacy1, fill_price=90.0, **COST)
    led.execute(legacy2, fill_price=90.0, **COST)
    assert led.positions["TLT"].shares == pytest.approx(20.0)
    led.assert_invariants({"SPY": 100.0, "TLT": 90.0})


def test_weekend_gap_settlement_spendable_only_on_next_session():
    # §9 Operations: holidays/weekend gaps in settlement. A Friday sell under
    # T+1 settles on the Saturday date; the ledger turns the receivable
    # spendable only when a session's execute() pulls settlements (the runner
    # never touches the ledger on weekend dates). The Monday buy therefore
    # spends the proceeds exactly at the first real session.
    led = mk()
    fri = date(2026, 1, 9)    # Friday
    mon = date(2026, 1, 12)   # next session (T+1 settles 1/10, a Saturday)
    led.execute(buy_order("SPY", 100, 100.0, session=fri), fill_price=100.0, **COST)
    led.execute(sell_order("SPY", 100, 100.0, session=fri), fill_price=100.0, **COST)
    # receivable dated Sat 1/10: unsettled until a session pulls it
    assert sum(led.unsettled_proceeds.values()) > 0.0
    cash_reserved = led.settled_cash
    # the Monday buy exceeds cash_reserved alone, so it is spendable only if
    # execute() pulled the weekend receivable (else cash reject/partial).
    f = led.execute(buy_order("TLT", 1000, 90.0, session=mon), fill_price=90.0, **COST)
    assert f.status == "filled" and f.shares_filled == pytest.approx(1000.0)
    assert f.notional + f.commission_usd + f.friction_usd > cash_reserved
    assert led.unsettled_proceeds == {}
    led.assert_invariants({"SPY": 100.0, "TLT": 90.0})


# ---------------- §6.3 shared parent impact ----------------------------------
# "Do not evade the cap by slicing one parent order into many children:
# aggregate same-instrument orders across sleeves" (plan §6.3).

def test_sliced_parent_shares_participation_cap():
    # Two children of one parent on the same (symbol, session, side): the cap
    # is shared, so the second child fills only the remaining room — the total
    # never exceeds max_participation * ADV, no matter how many slices.
    cap = dict(adv_dollars=10_000_000.0, daily_vol=0.01, half_spread=0.0002,
               extra_slippage=0.0002, max_participation=0.001)  # $10k -> 100 sh
    led = mk()
    c1 = buy_order("SPY", 60, 100.0, origin="sleeve-a")
    c2 = buy_order("SPY", 60, 100.0, origin="sleeve-b")
    f1 = led.execute(c1, fill_price=100.0, **cap)
    f2 = led.execute(c2, fill_price=100.0, **cap)
    assert f1.status == "filled" and f1.shares_filled == pytest.approx(60.0)
    # room after child 1 = 40 shares: child 2 is partial, never a second cap
    assert f2.status == "partial" and f2.shares_filled == pytest.approx(40.0)
    assert f2.resize_reason == "participation"
    assert led.positions["SPY"].shares == pytest.approx(100.0)  # exactly one cap
    assert sum(led.participation_used.values()) == pytest.approx(100.0)


def test_order_to_record_emits_canonical_schema_honest_nulls():
    """Plan §6.4 order record: the canonical per-record schema must link the
    decision and fill sessions, carry the real linkage fields (id, symbol,
    side, shares, ref_price, origin) and label the fill as simulated. Fields
    the runner does not yet populate are emitted as None, never fabricated."""
    o = Order("SPY", "buy", 12, 100.5, date(2026, 1, 6), "sleeve-a",
              decision_session=date(2026, 1, 5), order_id=7)
    rec = o.to_record()
    assert rec["record_type"] == "order"
    assert rec["order_id"] == 7
    assert rec["symbol"] == "SPY" and rec["side"] == "buy"
    assert rec["shares"] == pytest.approx(12.0)
    assert rec["ref_price"] == pytest.approx(100.5)
    assert rec["strategy_origin"] == "sleeve-a"
    assert rec["decision_session"] == "2026-01-05"
    assert rec["fill_session"] == "2026-01-06"
    assert rec["simulated"] is True
    # not-yet-wired §6.4 fields are honest None, not faked
    for k in ("timestamp", "timezone", "raw_price_source",
              "strategy_version", "source_hashes"):
        assert rec[k] is None
    # unassigned id round-trips as None (not a fake integer)
    assert buy_order("SPY", 1, 100.0).to_record()["order_id"] is None


def test_participation_cap_is_not_shared_across_sessions():
    # The cap aggregates per (symbol, session, side) only: an identical child
    # on a different session gets the full cap again (the account's ADV is
    # per-day; a parent cannot re-route to a later session mid-day, and a new
    # day has new volume).
    cap = dict(adv_dollars=10_000_000.0, daily_vol=0.01, half_spread=0.0002,
               extra_slippage=0.0002, max_participation=0.001)  # $10k -> 100 sh
    led = mk()
    a = buy_order("SPY", 60, 100.0, session=date(2026, 1, 6), origin="sleeve-a")
    b = buy_order("SPY", 60, 100.0, session=date(2026, 1, 7), origin="sleeve-b")
    fa = led.execute(a, fill_price=100.0, **cap)
    fb = led.execute(b, fill_price=100.0, **cap)
    assert fa.status == "filled" and fa.shares_filled == pytest.approx(60.0)
    assert fb.status == "filled" and fb.shares_filled == pytest.approx(60.0)
    assert led.positions["SPY"].shares == pytest.approx(120.0)


# ---------------- §6.4: per-record linkage schema ----------------------------

def test_order_and_fill_records_carry_required_linkage_fields():
    """Plan §6.4: 'Each decision/order/fill has a unique linked ID,
    timestamp/timezone, quantity, raw price source, status, cost components,
    strategy version, source hashes, and reason. A fill sourced from a
    simulation is labelled simulated.' The to_record() serializers emit this
    canonical schema; linkage/quantity/cost/status fields are always real,
    while fields the runner does not yet populate are honest None (never
    fabricated), and every record is labelled simulated."""
    order = Order("SPY", "buy", 100.0, 400.0, date(2020, 1, 7),
                  "B1", date(2020, 1, 6), order_id=42)
    led = Ledger(initial_cash=100_000.0)
    fill = led.execute(order, fill_price=400.5, adv_dollars=1e9,
                       daily_vol=0.01, half_spread=0.0002, extra_slippage=0.0002)

    o = order.to_record()
    required_order = {"record_type", "order_id", "symbol", "side", "shares",
                      "ref_price", "decision_session", "fill_session",
                      "strategy_origin", "timestamp", "timezone",
                      "raw_price_source", "strategy_version", "source_hashes",
                      "simulated"}
    assert required_order <= set(o), f"order record missing {required_order - set(o)}"
    assert o["record_type"] == "order"
    assert o["order_id"] == 42                       # unique linked id, real
    assert o["shares"] == 100.0                      # quantity
    assert o["strategy_origin"] == "B1"              # strategy/version attribution id
    assert o["simulated"] is True                    # labelled simulated
    # honest None where the runner does not yet populate (never fabricated)
    for k in ("timestamp", "timezone", "raw_price_source",
              "strategy_version", "source_hashes"):
        assert o[k] is None

    f = fill.to_record()
    required_fill = {"record_type", "order_id", "symbol", "side", "status",
                     "shares_filled", "fill_price", "commission_usd",
                     "friction_usd", "cost_total_usd", "settles_on", "reason",
                     "simulated"}
    assert required_fill <= set(f), f"fill record missing {required_fill - set(f)}"
    assert f["record_type"] == "fill"
    assert f["order_id"] == order.order_id           # links back to the order
    assert f["status"] == "filled"
    assert f["shares_filled"] == pytest.approx(100.0)  # quantity actually filled
    # cost components present and additive
    assert f["cost_total_usd"] == pytest.approx(f["commission_usd"] + f["friction_usd"])
    assert f["cost_total_usd"] > 0.0
    assert f["simulated"] is True


# ---------------- §6.4: assert_invariants is fail-closed per mode ------------

def test_assert_invariants_fails_closed_on_each_violation():
    """Plan §6.4 ledger invariants ('no negative cash/shares, ... no synthetic
    asset PnL, zero hidden borrowing') are enforced by Ledger.assert_invariants.
    Each failure mode must raise, not pass silently — otherwise a corrupted
    ledger could be marked and reported as if it held."""
    from research.execution.ledger import Position

    def base():
        led = Ledger(initial_cash=100_000.0)
        led.positions["SPY"] = Position()
        led.positions["SPY"].add(100, 100.0)   # $10k risky, ample cash
        return led

    # 1) negative settled cash -> would be hidden margin/borrowing
    led = base()
    led.settled_cash = -1.0
    with pytest.raises(LedgerError, match="negative settled cash"):
        led.assert_invariants({"SPY": 100.0})

    # 2) negative shares -> would be a short
    led = base()
    led.positions["SPY"].shares = -5.0
    with pytest.raises(LedgerError, match="negative shares"):
        led.assert_invariants({"SPY": 100.0})

    # 3) nonzero position with zero cost basis -> synthetic asset PnL
    led = base()
    led.positions["SPY"].cost_basis = 0.0
    with pytest.raises(LedgerError, match="zero cost basis"):
        led.assert_invariants({"SPY": 100.0})

    # 4) nonpositive NAV -> synthetic/insolvent account
    led = Ledger(initial_cash=100_000.0)
    with pytest.raises(LedgerError, match="nonpositive NAV"):
        # settled_cash 0, no positions, nav<=0 impossible normally; force via cash
        led.settled_cash = 0.0
        led.positions["SPY"] = Position()
        led.positions["SPY"].add(10, 100.0)   # cost 1000 but cash 0 -> nav = -? no, nav = mv
        # nav() = settled_cash + market_value; make market value negative via mark
        led.assert_invariants({"SPY": -1e9 / 10})  # mark so mv negative -> nav<0

    # 5) 1x gross exposure breach ('hidden sleeve leverage'). Note: with
    #    non-negative cash, NAV = cash + risky >= risky, so this guard can only
    #    ever bite once cash is negative (caught above). It is a defensive
    #    belt-and-suspenders: assert it *would* raise if a positive-cash ledger
    #    somehow reported risky > NAV (monkeypatch nav to simulate), so the
    #    guard is not silently dead.
    led = base()
    led.positions["SPY"].shares = 2000.0      # $200k risky
    orig_nav = led.nav
    led.nav = lambda marks: 150_000.0         # force NAV below risky
    with pytest.raises(LedgerError, match="1x gross exposure"):
        led.assert_invariants({"SPY": 100.0})
    led.nav = orig_nav

    # 6) a healthy ledger passes
    assert base().assert_invariants({"SPY": 100.0}) is True


# ---------------- §9: ledger restart / replay invariance ----------------------

def test_ledger_replay_is_bit_identical_and_restart_reproduces():
    """Plan §9 Required implementation tests: 'ledger restart/replay
    invariance.' A funded replay must be a pure function of its order stream:
    (a) re-executing the SAME stream on a FRESH ledger (a restart) reproduces
    identical fills, cash, positions and cost tallies bit-for-bit; and (b) the
    outcome does not depend on object identity or execution order between
    independent symbols. If it did, a crashed-and-restarted runner could drift
    from the uninterrupted one and silently corrupt the scorecard."""
    def stream():
        # two independent symbols + a sell that settles later; a participation
        # cap forces a partial so the cap-accrual bookkeeping is also replayed.
        return [
            (Order("SPY", "buy", 150.0, 400.0, date(2026, 1, 6), "B1",
                   date(2026, 1, 5), order_id=1),
             dict(fill_price=400.5)),
            (Order("IEF", "buy", 300.0, 95.0, date(2026, 1, 6), "B1",
                   date(2026, 1, 5), order_id=2),
             dict(fill_price=95.05)),
            (Order("SPY", "sell", 60.0, 401.0, date(2026, 1, 7), "B1",
                   date(2026, 1, 6), order_id=3),
             dict(fill_price=400.8)),
        ]

    COST_KW = dict(adv_dollars=1e9, daily_vol=0.01, half_spread=0.0002,
                   extra_slippage=0.0002, max_participation=10.0)  # cap wide open

    def run(orders):
        led = Ledger(initial_cash=500_000.0)
        fills = [led.execute(o, **kw, **COST_KW) for o, kw in orders]
        return led, fills

    a, fa = run(stream())
    b, fb = run(stream())   # fresh ledger == restart from the same decisions

    # fills identical field-by-field
    assert len(fa) == len(fb)
    for x, y in zip(fa, fb):
        assert (x.shares_filled, x.fill_price, x.commission_usd, x.friction_usd,
                x.status, x.settles_on) == (
                y.shares_filled, y.fill_price, y.commission_usd, y.friction_usd,
                y.status, y.settles_on)
    # cash / positions / tallies identical (bit-for-bit)
    assert a.settled_cash == b.settled_cash
    assert a.cost_total == b.cost_total
    assert a.commission_total == b.commission_total
    assert a.turnover_notional_total == b.turnover_notional_total
    assert a.unsettled_proceeds == b.unsettled_proceeds
    assert set(a.positions) == set(b.positions)
    for sym in a.positions:
        assert a.positions[sym].shares == b.positions[sym].shares
        assert a.positions[sym].cost_basis == b.positions[sym].cost_basis
    # marking the same marks yields the same NAV
    marks = {"SPY": 402.0, "IEF": 94.8}
    assert a.nav(marks) == b.nav(marks)

    # (b) replaying the recorded fills' orders into yet another fresh ledger
    # also reproduces (restart keyed on persisted orders, not live state)
    c = Ledger(initial_cash=500_000.0)
    for f in a.fills:
        c.execute(f.order, fill_price=f.fill_price, **COST_KW)
    assert c.settled_cash == a.settled_cash
    assert c.turnover_notional_total == a.turnover_notional_total

    # (c) independence: replaying only IEF's order gives the same IEF fill as in
    # the combined run (no cross-symbol state leak into a single position)
    d = Ledger(initial_cash=500_000.0)
    ief_fill = d.execute(stream()[1][0], **stream()[1][1], **COST_KW)
    assert ief_fill.shares_filled == fb[1].shares_filled
    assert ief_fill.commission_usd == fb[1].commission_usd
    assert d.positions["IEF"].shares == b.positions["IEF"].shares


# ---------------- §6.2: commission schedules match the protocol cost_model ---

def test_commission_schedules_match_protocol_cost_model():
    """§6.2 / protocol cost_model.commission_reference freezes the IBKR Pro
    US whole-share schedule: Fixed 0.005/share min 1.00; Tiered 0.0035/share
    min 0.35; cap 1% of trade value. The ledger hardcodes these in commission().
    Pin both surfaces to each other so a rate edit in the code (a silent cost
    reduction that would flatter every net-CAGR) is caught, and the protocol
    text still states the same numbers."""
    import json
    from research.execution.ledger import commission

    # Fixed: rate 0.005, floor 1.00, cap 1%
    assert commission(1000, 10.0) == pytest.approx(max(0.005 * 1000, 1.00))
    assert commission(100, 10.0) == pytest.approx(1.00)          # floor binds
    assert commission(5, 100.0) == pytest.approx(1.00)           # $1 floor
    # cap binds on a tiny notional with many shares
    assert commission(1000, 0.5) == pytest.approx(0.01 * 500.0)  # 1% of $500
    # Tiered: rate 0.0035, floor 0.35
    assert commission(1000, 10.0, "ibkr_pro_tiered") == pytest.approx(3.50)
    assert commission(10, 10.0, "ibkr_pro_tiered") == pytest.approx(0.35)

    proto = json.loads(
        (Path(__file__).resolve().parents[2]
         / "research/protocols/unlevered_v1.json").read_text())
    ref = proto["cost_model"]["commission_reference"]
    for must in ("0.005/share", "min USD 1.00", "0.0035/share",
                 "min USD 0.35", "cap 1%"):
        assert must in ref, f"protocol cost_model dropped {must!r}"


# ---------------- §6.4: sleeve netting is vacuous (one flat account) --------

def test_account_is_flat_so_sleeve_netting_is_vacuously_satisfied():
    """§6.4: 'Portfolio-level sleeve netting must be reconciled to actual
    underlying holdings.' That rule presumes a sleeve layer that could hold
    offsetting positions in the same symbol under different labels. This
    account has NO sleeve layer: one Ledger holds a single positions dict keyed
    by SYMBOL, so two 'sleeves' literally cannot hold the same instrument
    separately — netting is the identity. Pin that structure so a future sleeve
    abstraction (which would reintroduce the netting risk) is caught, and check
    that attribution (`origin`) never fragments a position."""
    from research.execution.ledger import Ledger, Order
    from datetime import date

    led = Ledger(initial_cash=100_000.0)
    # two fills for SPY attributed to DIFFERENT origins still land in ONE
    # Position — attribution is a label, not a partition of holdings
    o1 = Order("SPY", "buy", 100, 100.0, date(2026, 1, 6), "sleeve-A",
               date(2026, 1, 5))
    o2 = Order("SPY", "buy", 50, 100.0, date(2026, 1, 7), "sleeve-B",
               date(2026, 1, 6))
    for o in (o1, o2):
        led.execute(o, fill_price=100.0, adv_dollars=1e12, daily_vol=0.01,
                    half_spread=0.0, extra_slippage=0.0)
    # exactly one SPY key, and it holds the netted 150 shares
    assert set(led.positions) == {"SPY"}
    assert led.positions["SPY"].shares == pytest.approx(150.0)
    # the positions mapping is keyed by instrument, never by (sleeve, symbol)
    assert all(isinstance(k, str) for k in led.positions), \
        "a positions key is not a bare symbol — a sleeve partition appeared"


# ---------------- §9 P2 record: settlement regimes + funding invariants ------

def test_p2_record_settlement_and_funding_claims_hold():
    """§9 P2 'Funded replay' record (P2_FUNDED_REPLAY.md) asserts concrete
    ledger contracts: settlement regimes T+3/T+2/T+1 with the 2024-05-28 cut,
    sells' proceeds unspendable until settled, and no-overdraw / no-shorting
    funding. The doc is otherwise only prose (no test named it). Pin the claims
    it makes so a settlement-day or funding change breaks the record, not just
    the code."""
    from datetime import date
    from research.execution.ledger import settlement_days, Ledger, Order

    doc = (Path(__file__).resolve().parents[2]
           / "research/execution/P2_FUNDED_REPLAY.md").read_text()
    # the record still states the regime boundaries it claims to implement
    for must in ("T+3", "T+2", "T+1", "2024-05-28", "1995-06-07"):
        assert must in doc, f"P2 record dropped settlement-regime claim {must!r}"

    # and the implementation matches those boundaries
    assert settlement_days(date(2024, 5, 27)) == 2
    assert settlement_days(date(2024, 5, 28)) == 1
    assert settlement_days(date(1995, 6, 7)) == 2
    assert settlement_days(date(1995, 6, 6)) == 3

    # no shorting: a sell with no holdings is rejected (fail-closed status),
    # never filled into a negative position and never landing cash windfalls
    led = Ledger(initial_cash=10_000.0)
    sell = Order("SPY", "sell", 10, 100.0, date(2026, 1, 6), "t", date(2026, 1, 5))
    f = led.execute(sell, fill_price=100.0, adv_dollars=1e12, daily_vol=0.01,
                    half_spread=0.0, extra_slippage=0.0)
    assert f.status == "rejected" and f.shares_filled == 0.0, \
        f"sell with no holdings was not rejected (shorting leaked): {f.status}"
    assert led.positions["SPY"].shares == 0.0, "rejected sell left a negative position"
    assert led.settled_cash == pytest.approx(10_000.0), \
        "a rejected sell credited proceeds (phantom cash)"

    # no overdraw: a buy larger than settled cash cannot settle to negative cash
    led2 = Ledger(initial_cash=1_000.0)
    buy = Order("SPY", "buy", 100_000, 100.0, date(2026, 1, 6), "t", date(2026, 1, 5))
    led2.execute(buy, fill_price=100.0, adv_dollars=1e12, daily_vol=0.01,
                 half_spread=0.0, extra_slippage=0.0)
    assert led2.settled_cash >= -1e-9, "buy overdraw settled cash negative"
