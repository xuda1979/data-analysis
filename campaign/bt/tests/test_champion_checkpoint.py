"""Calendar, evidence, and new signal checks using observed archive prices."""
import json

import numpy as np
import pandas as pd
import pytest

from scripts import champion_etf as trial, etf_checkpoint, etf_dollar, etf_inputs as inputs
from scripts.champion_reconcile import reconcile


def test_time_boundaries_and_special_closures():
    assert len(inputs.sessions("2007-03-01", trial.LAST_TEST)) == 4988
    c = inputs.CALENDAR
    assert len(c) == 252
    assert c[0] == pd.Timestamp("2026-12-28") and c[-1] == pd.Timestamp("2027-12-28")
    assert c[4] == pd.Timestamp("2027-01-04")
    for holiday in ("2027-03-26", "2027-06-18", "2027-07-05", "2027-12-24"):
        assert pd.Timestamp(holiday) not in c
    assert inputs.completed("2026-12-28T20:59:59Z").empty
    assert inputs.completed("2026-12-28T21:00Z").equals(c[:1])
    assert inputs.completed("2027-11-26T17:59Z")[-1] == pd.Timestamp("2027-11-24")
    assert inputs.completed("2027-11-26T18:00Z")[-1] == pd.Timestamp("2027-11-26")
    assert inputs.completed("2027-12-28T20:59Z").equals(c[:-1])
    assert inputs.completed("2028-01-02T21:00Z").equals(c)
    with pytest.raises(ValueError, match="timezone"):
        inputs.completed("2026-12-28")


def test_no_subperiod_or_historical_relabel():
    p = trial.read_prices()
    for dev in (False, True):
        with pytest.raises(ValueError, match="window"):
            etf_checkpoint.compare(p, {}, None, p.index[-252:], development=dev)


def test_historical_order_path_and_signal_prefix():
    p = trial.read_prices(end=pd.Timestamp("2024-06-28"))
    w = etf_dollar.targets(p)
    short = p.loc[:"2024-05-31"]
    pd.testing.assert_frame_equal(etf_dollar.targets(short), w.loc[short.index], check_exact=True)
    for n in (1, 2, 21):
        start, stop = p.index[-n], p.index[-1]
        mark, orders = trial.simulate(p, w, start, stop, {}, band=.08, liquidate=False)
        reconcile(p, w, start, stop, {}, mark, orders, band=.08, liquidate=False, book="dollar")
        assert mark.gross.iloc[-1] > 0
        assert (orders.signal < orders.date).all()
        closed, _ = trial.simulate(p, w, start, stop, {}, band=.08)
        pd.testing.assert_frame_equal(mark.iloc[:-1], closed.iloc[:-1], check_exact=True)


def test_cross_checks_fail_closed(tmp_path):
    p = trial.read_prices(end=pd.Timestamp("2024-06-28")).tail(5)
    checks = tmp_path / "review.csv"
    x = p.assign(splits=0, cash_actions="-")
    x.to_csv(checks)
    inputs.cross_check(p, {}, p.index, checks)
    for bad in (x.iloc[:-1], x.assign(splits=1), x.assign(SMH=x.QQQ),
                x.assign(cash_actions="unreviewed")):
        bad.to_csv(checks)
        with pytest.raises(ValueError):
            inputs.cross_check(p, {}, p.index, checks)


def test_treasury_revision_and_missing_day(tmp_path):
    # Real archive observations for hashing. No generated price or rate rows.
    path = tmp_path / "rates.csv"
    tail = pd.read_csv(inputs.FRED).tail(6)
    tail.to_csv(path, index=False)
    previous = inputs.prefix(path, "observation_date", pd.Timestamp(tail.iloc[-2, 0]))
    tail.iloc[:-1].to_csv(path, index=False)
    assert trial.digest(path) == previous
    tail.iloc[1:].to_csv(path, index=False)
    assert inputs.prefix(path, "observation_date", pd.Timestamp(tail.iloc[-2, 0])) != previous
    with pytest.raises(ValueError, match="Treasury"):
        inputs.treasury(path, trial.LAST_TEST)


def test_pins_and_development_evidence():
    for path, pin in inputs.PINS.items():
        assert trial.digest(path) == pin
    root = inputs.LOCK.parent
    result = json.loads((root / "ETF_dollar_development.json").read_text())
    assert result["status"] == "development_only" and "screen" not in result
    assert result["calendar_sha256"] == inputs.calendar_hash()
    r = pd.read_csv(root / "ETF_dollar_development.csv", index_col=0, parse_dates=True).dollar
    assert r.index.equals(inputs.sessions("2017-01-03", trial.LAST_TEST))
    m = result["books"]["dollar"]["standard"]
    nav = np.exp(np.log1p(r).cumsum())
    assert nav.iloc[-1] ** (365.25 / (r.index[-1]-r.index[0]).days) - 1 == pytest.approx(m["cagr"])
    assert 1 - (nav / nav.cummax().clip(lower=1)).min() == pytest.approx(m["drawdown"])
    assert trial.sharpe(r - trial.cash_rates(r.index)) == pytest.approx(m["excess_sharpe"])
    assert trial.sharpe(r) == pytest.approx(m["zero_sharpe"])
    assert m["audit"]["max_abs_return_error"] < 1e-12
