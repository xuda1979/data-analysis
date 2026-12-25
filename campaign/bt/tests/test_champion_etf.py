"""Regression, timing and settlement checks for the ETF-only research."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts import champion_etf as e


def flat(start="2024-06-03", sessions=9):
    clock = pd.bdate_range(start, periods=sessions)
    warm = pd.bdate_range(end=clock[0], periods=270)[:-1]
    prices = pd.DataFrame(100., columns=e.UNIVERSE, index=warm.append(clock))
    return clock, prices, prices[e.TRADED]*0.


def test_settled_cash_and_income_are_distinct():
    dates, p, targets = flat()
    targets.iloc[-10, 1] = .9
    targets.loc[dates[0]:, "GLD"] = .9
    # Own QQQ going into ex-date, sell it that day. The dividend remains
    # part of equity until paid. No spending of same-session sale proceeds.
    events = {dates[1]: [("QQQ", dates[4], 1.)]}
    d, _ = e.simulate(p, targets, dates[0], dates[-1], events,
                      capital=10000, bps=0, band=0, premium=.01)
    assert d.QQQ.iloc[0] == 90 and d.QQQ.iloc[1] == 0
    assert d.unsettled.iloc[1] == 9000
    assert d.GLD.iloc[1] == d.GLD.iloc[2] == 9
    assert d.GLD.iloc[3] == 90
    assert d.receivable.iloc[1:5].eq(90).all()
    assert d.ex_income.sum() == 90 and d.receivable.iloc[5] == 0
    assert d.nav.iloc[-1] == 10090
    assert d.gross.iloc[-1] == 0


def test_predecessor_lot_and_limit_nonfill():
    dates, p, targets = flat("2010-06-01")
    targets["SMH"] = .55
    p.loc[dates[0], "SMH"] = 103.
    d, orders = e.simulate(p, targets, dates[0], dates[-1], {}, band=0, capital=100000.)
    assert orders.iloc[0].shares_ordered == 200
    assert orders.iloc[0].buy_limit == 206.
    assert orders.iloc[0].shares_filled == 0
    assert (orders.shares_filled % 100 == 0).all()
    assert d.cost.iloc[0] == 0 and d.cost.iloc[-1] > 0
    np.testing.assert_allclose(d.cost.sum(), orders.cost.sum(), atol=1e-9)


def test_opening_fee_and_liquidation():
    dates, p, targets = flat()
    targets.QQQ = .5
    d, orders = e.simulate(p, targets, dates[0], dates[-1], {}, capital=10000.)
    assert len(orders) == 2
    assert d.nav.iloc[-1] == pytest.approx(10000 - 2*.0007*5000)
    assert d.gross.iloc[-1] == 0 and d.ret.iloc[0] < 0


def test_reject_duplicate_bad_and_lookahead_inputs():
    dates, p, w = flat()
    with pytest.raises(ValueError):
        e.validate(pd.concat([p, p.tail(1)]))
    with pytest.raises(ValueError):
        e.simulate(p, w, dates[0], dates[-1], {}, lag=0)
    with pytest.raises(ValueError):
        e.simulate(p, w-1, dates[0], dates[-1], {})
    with pytest.raises(ValueError):
        e.simulate(p, w+1, dates[0], dates[-1], {})
    p.iloc[-2, 2] = np.nan
    with pytest.raises(ValueError):
        e.validate(p)


def test_split_units_and_order_before_close():
    dates, p, w = flat("2023-05-03")
    w.SMH = .51
    _, orders = e.simulate(p, w, dates[0], dates[-1], {}, band=0., bps=0, capital=10000.)
    assert orders.iloc[0].shares_ordered == 25
    assert orders.iloc[1].date == pd.Timestamp("2023-05-05")
    assert orders.iloc[1].shares_ordered == 1
    assert (orders.signal < orders.date).all()


def test_predecessor_corrected_development_results():
    p = e.read_prices(end=pd.Timestamp("2020-12-31"))
    d, orders = e.simulate(p, e.signals(p), "2008-03-31", "2020-12-31", {})
    assert len(orders) == 2622 and len(d) == 3214
    assert d.nav.iloc[-1] == pytest.approx(451600.024141923, abs=1e-6)
    assert d.cash.min() > 0 and d.gross.max() < 1
    assert e.measures(d)["excess_sharpe"] == pytest.approx(.994581713, abs=1e-8)


def test_signal_history_and_prefix_are_invariant():
    from scripts import champion_forward as v2
    p = e.read_prices(end=pd.Timestamp("2018-05-31"))
    date = pd.Timestamp("2018-04-30")
    for generator in (v2.targets, e.signals, lambda x: e.signals(x, baseline=True)):
        w = generator(p)
        y, _ = e.simulate(p, w, "2017-02-01", "2018-05-31", {}, liquidate=False)
        short = p.loc[:date]
        sw = generator(short)
        pd.testing.assert_frame_equal(w.loc[:date], sw, check_exact=True)
        x, _ = e.simulate(short, sw, "2017-02-01", date, {}, liquidate=False)
        pd.testing.assert_frame_equal(y.loc[:date], x, check_exact=True)
        alt = p.copy()
        alt.loc[date:] *= 1.50
        # The orders may go unfilled, but the input prices for their sizes and
        # limits cannot be changed by the altered execution price.
        _, a = e.simulate(p, w, "2017-02-01", date, {}, band=0, liquidate=False)
        _, b = e.simulate(alt, generator(alt), "2017-02-01", date, {}, band=0, liquidate=False)
        pd.testing.assert_frame_equal(a.iloc[:, :5], b.iloc[:, :5], check_exact=True)


def test_frozen_ledger_summary_matches_derived_returns():
    root = Path(__file__).resolve().parents[2] / "results"
    score = json.loads((root / "ETF_validation.json").read_text())
    follow = json.loads((root / "ETF_forward_development.json").read_text())
    assert [score["extension"], score["distributions"]] == follow["digests"]
    assert follow["status"] == "development_only"
    assert not any(score["reserved"]["screen"].values())
    for path, cases in [
        ("ETF_reserved.csv", {"breadth": score["reserved"]["breadth"],
                              "reference": score["reserved"]["reference"],
                              "v2_retrospective": follow["reused"]["v2"]}),
        ("ETF_development.csv", {k: follow["combined"][k] for k in ("reference", "v2")}),
    ]:
        frame = pd.read_csv(root / path, index_col="date", parse_dates=True)
        for key, snapshot in cases.items():
            r = frame[key]
            assert len(r) == snapshot["rows"]
            nav = (1+r).cumprod()
            assert nav.iloc[-1]-1 == pytest.approx(snapshot["total"], abs=1e-10)
            assert 1-(nav/nav.cummax().clip(lower=1.)).min() == pytest.approx(
                snapshot["drawdown"], abs=1e-10)
            assert e.sharpe(r-e.cash_rates(r.index)) == pytest.approx(
                snapshot["excess_sharpe"], abs=1e-10)


def test_forward_window_requires_new_complete_calendar():
    from scripts import champion_forward as f
    p = e.read_prices()
    # A historical prefix must not qualify as fresh evidence.
    with pytest.raises(ValueError, match="calendar"):
        f.prospective(p, {}, None, p.index)
    future = pd.bdate_range(start=f.START, periods=f.N)
    with pytest.raises(ValueError, match="forward sessions"):
        f.prospective(p, {}, None, future)
    with pytest.raises(ValueError, match="Treasury"):
        e.cash_rates(future)


def test_contradictory_distributions_rejected(tmp_path):
    file = tmp_path / "actions.csv"
    file.write_text("ex_date,pay_date,symbol,amount\n2026-01-12,2026-01-11,QQQ,1.\n")
    with pytest.raises(ValueError, match="distribution"):
        e.actions(file)


def test_forward_does_not_promote_partial_history():
    from scripts import champion_forward as f
    # Artificial prices exercise the prospective path only, never the reports.
    p = e.read_prices()
    warm = pd.bdate_range("2026-08-31", e.LAST_TEST).difference(
        pd.to_datetime(["2026-09-07", "2026-11-26"]))
    dates = pd.bdate_range(f.START, periods=f.N)
    ix = warm.append(dates[:12])
    moves = np.random.default_rng(62).normal(.001, .009, size=(len(ix), len(e.UNIVERSE)))
    new = pd.DataFrame((1+moves).cumprod(axis=0)*p.iloc[-1].to_numpy(),
                       columns=e.UNIVERSE, index=ix)
    prices = pd.concat([p, new])
    rates = pd.Series(4., index=ix)
    x = f.prospective(prices, {}, rates, dates)
    assert x["status"] == "interim" and x["v2"]["rows"] == 12
    with pytest.raises(ValueError, match="forward sessions"):
        f.prospective(prices.drop(dates[3]), {}, rates, dates)
    with pytest.raises(ValueError, match="warmup"):
        extra = prices.copy()
        extra.loc[pd.Timestamp("2026-12-25")] = p.iloc[-1]
        f.prospective(extra.sort_index(), {}, rates, dates)
