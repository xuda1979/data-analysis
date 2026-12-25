"""Clock, cash, price and historical regression tests for the research books."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts import champion_drawdown as dd


@pytest.fixture(scope="module")
def history():
    clock = dd.builder.verify_frozen()[0].index
    funds, spot, pins = dd.inputs(clock)
    return clock, funds, spot, pins


def test_fill_prices_move_existing_units_only_and_charge_all_sides(tmp_path):
    dates = pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-04", "2020-01-06", "2020-01-07"])
    raw = pd.DataFrame({"a": [10., 11., np.nan, 10., 11.]}, index=dates)
    target = pd.DataFrame({"a": [0., -.4, np.nan, .2, .8]}, index=dates)
    result = dd.replay(raw, target, dates[1:], bps=10, borrow=.0365,
                       output=tmp_path, ledger_name="test")
    # Friday sell .04 units sized at Thursday's 10. No gain into the fill.
    nav1 = 1 - .44*.001
    assert result.nav.iloc[0] == pytest.approx(nav1)
    assert result.ret.iloc[1] == result.turnover.iloc[1] == 0.
    # Three calendar days of borrow. Cover plus a new long at Monday's mark.
    rent = .44 * .0365 * 3/365
    qty = nav1*.2/11
    nav2 = nav1 + .04 - rent - (.04+qty)*10*.001
    assert result.borrow.iloc[2] == pytest.approx(rent/nav1)
    assert result.nav.iloc[2] == pytest.approx(nav2)
    assert result.nav.iloc[3] == pytest.approx(nav2+qty-qty*11*.001)
    assert result.gross.iloc[-1] == 0
    path = tmp_path / "test_ledger.csv.gz"
    rows = pd.read_csv(path, index_col="date", parse_dates=True)
    assert max(dd.reconcile(result, rows).values()) < 1e-12
    rows.iloc[0, rows.columns.get_loc("cost_total")] += .01
    with pytest.raises(ValueError, match="Unreconciled"):
        dd.reconcile(result, rows)


def test_spot_size_uses_stale_mark_and_nav_and_charges_per_unit():
    dates = pd.bdate_range("2022-01-03", periods=6)
    raw = pd.DataFrame({dd.GAS: [2., 3., 4., 3., 2., 2.]}, index=dates)
    target = pd.DataFrame({dd.GAS: [.1]*6}, index=dates)
    out = dd.replay(raw, target, dates[2:], gas_lag=2, bps=0., gas_spread=.01)
    assert out.nav.iloc[0] == pytest.approx(1-.05*.01)
    units = out.weight_DHHNGSP*out.nav/raw[dd.GAS].iloc[2:]
    np.testing.assert_allclose(units, [.1/2, .1/3, .1*out.nav.iloc[0]/4, 0.])


@pytest.mark.parametrize("case", ["missing", "leverage", "duplicate", "price", "ruin", "negative"])
def test_reject_invalid_inputs(case):
    dates = pd.bdate_range("2022-01-03", periods=5)
    raw = pd.DataFrame({"a": [1.]*5}, index=dates)
    orders = raw*.1
    if case == "missing":
        raw.iloc[2, 0] = np.nan
    if case == "leverage":
        orders.iloc[1, 0] = -1.1
    if case == "duplicate":
        raw.index = orders.index = dates[[0, 1, 2, 2, 4]]
    if case == "price":
        raw.iloc[1, 0] = 0.
    if case == "ruin":
        orders.iloc[1, 0] = -.8
        raw.iloc[2, 0] = 3.
    with pytest.raises(ValueError):
        dd.replay(raw, orders, dates[1:], bps=-1 if case == "negative" else 7)


def test_no_same_day_order_information(history):
    clock, funds, spot, _ = history
    date = pd.Timestamp("2024-06-13")
    dates = clock[(clock >= "2024-03-01") & (clock <= "2024-06-21")]
    a = dd.book(dates, funds, spot)
    f, s = funds.copy(), spot.copy()
    f.loc[date:] *= 1.25
    s.loc[date:] *= 1.35
    b = dd.book(dates, f, s)
    pd.testing.assert_frame_equal(a[a.index < date], b[b.index < date], check_exact=True)
    assert a.at[date, "ret"] != b.at[date, "ret"]
    for sym, factor in [(dd.GAS, 1.35), ("QQQ", 1.25), ("GLD", 1.25), ("SMH", 1.25)]:
        col = "weight_" + sym
        assert b.at[date, col]*b.at[date, "nav"] == pytest.approx(
            a.at[date, col]*a.at[date, "nav"]*factor)
    with pytest.raises(ValueError):
        dd.book(dates, funds, spot, lag=0)
    with pytest.raises(ValueError):
        dd.book(dates, funds, spot, delay=-1)


@pytest.mark.parametrize("name,options,expected", [
    ("proxy", {}, (.262011849, -.053301613, 2.74817)),
    ("etf", {"kind": "etf"}, (.161721042, -.139423576, 1.13282)),
    ("transfer", {"kind": "transfer"}, (.0518502, -.1066226, .787)),
])
def test_frozen_history_and_independent_round_trip(history, name, options, expected):
    clock, funds, spot, pins = history
    path = dd.book(clock, funds, spot, ledger_name=name, **options)
    assert path.gross.max() <= 1 and path.cash.min() >= 0 and path.gross.iloc[-1] == 0
    assert max(path.attrs["max_abs_reconciliation_error"].values()) < 1e-12
    metrics = dd.stats(path.ret)
    np.testing.assert_allclose([metrics["ann_252"], metrics["drawdown"]], expected[:2], atol=1e-7)
    assert metrics["sharpe"] == pytest.approx(expected[2], abs=.0005)
    report = Path(__file__).resolve().parents[2] / "results/ITER61_drawdown.json"
    saved = json.loads(report.read_text())
    assert saved["asset_sha256"] == pins
    for key, value in metrics.items():
        assert saved["scenarios"][name]["all"][key] == pytest.approx(value, abs=1e-10)
    assert dd.clears(dd.periods(path.ret), saved["scenarios"]["corrected"]) == (name == "proxy")
