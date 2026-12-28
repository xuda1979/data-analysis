"""Ridge Response registration, independent recomputation and chronology."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts import etf_inputs
from scripts.ridge import model
from scripts.ridge_memory import rule as memory
from scripts.ridge_review import (
    engine,
    independent,
    joint,
    pennies,
    replay,
    rule,
    search,
    stats,
)
from scripts.ridge_rotation import rule as rotation

RESULTS = Path(__file__).resolve().parents[2] / "results"


def read(name):
    return json.loads((RESULTS / f"RESPONSE_{name}.json").read_text())


def test_clock():
    replay.check_code()
    start = read("start")
    assert start["registration"] == etf.digest(replay.LOCK)
    assert start["inputs"] == json.loads(replay.parent.START.read_text())["inputs"]
    assert start["calendar_sha256"] == replay.calendar_hash()
    assert start["status"] == "pending" and start["observations"] == start["sessions"] == 0
    assert not {"books", "intervals", "screen", "net_sha256"}.intersection(start)
    assert replay.completed(start["as_of"]).empty
    assert replay.completed("2026-12-28T15:59:59-05:00").empty
    assert len(replay.completed("2026-12-28T16:00:00-05:00")) == 1
    assert len(replay.completed("2026-12-29T16:00:00-05:00")) == 2
    assert replay.completed("2027-11-26T13:00-05:00")[-1] == pd.Timestamp("2027-11-26")
    assert replay.completed("2027-11-26T12:59-05:00")[-1] == pd.Timestamp("2027-11-24")
    assert replay.completed("2027-12-29T15:59-05:00").equals(etf_inputs.CALENDAR)
    assert replay.completed("2027-12-29T16:00-05:00")[1:].equals(engine.CLOCK)
    assert len(replay.completed("2028-01-07T16:00-05:00")) == 253
    with pytest.raises(ValueError):
        replay.completed("2026-12-28")


def test_prior_and_missing_evidence(tmp_path):
    args = replay.ALL[:1], "2026-12-28T16:01-05:00", (), None
    assert replay.prior(replay.START, *args) == (replay.parent.START, None)
    with pytest.raises(ValueError, match="previous"):
        replay.prior(None, *args)
    doc = read("start")
    prior = tmp_path / "checkpoint.json"
    doc["through"] = "2026-12-23"
    prior.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="original Response"):
        replay.prior(prior, *args)
    doc["observations"] = 1
    prior.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="clock"):
        replay.prior(prior, *args)
    with pytest.raises(ValueError, match="Future observation"):
        replay.run((), tmp_path / "unused", as_of="2100-01-01T00:00Z")
    assert not (tmp_path / "unused").exists()


@pytest.fixture(scope="module")
def example():
    # Test only the new transfers using available archived marks. The actual
    # replay separately requires and checks the full, private distribution file.
    p = etf.read_prices()
    w = memory.targets(p, rotation.targets(p, model.ridge(p)))
    return p, w, rule.targets(p, w)


def test_responses_match_independent_slices_and_search(example):
    p, w, t = example
    report = independent.verify(p, w, t)
    assert report["max_absolute_error"] < 1e-11
    selected = dict(joint.family(p, w))[rule.PICK]
    np.testing.assert_array_equal(selected.loc["2016-12-29":], t.loc["2016-12-29":])
    for group in (["SMH", "QQQ"], ["GLD", "UUP"], ["TLT"]):
        np.testing.assert_allclose(w[group].sum(axis=1), t[group].sum(axis=1), rtol=0, atol=1e-14)
    bad = t.copy()
    bad.iloc[-1, 0] += 0.001
    with pytest.raises((AssertionError, ValueError)):
        independent.verify(p, w, bad)


def test_no_future_information(example):
    p, w, t = example
    for date in ("2017-01-03", "2020-03-19", "2023-05-05", "2025-04-10"):
        early = rule.targets(p.loc[:date], w.loc[:date])
        pd.testing.assert_frame_equal(early, t.loc[:date], atol=1e-13, rtol=0)
    for dev in (True, False):
        with pytest.raises(ValueError, match="window"):
            engine.evaluate(p, {}, None, p.index[-252:], development=dev)


@pytest.mark.parametrize("lag,bps,close", [(1, 7, False), (2, 14, True)])
def test_decimal_order_audit_on_real_archived_marks(example, lag, bps, close):
    p, _, t = example
    opts = {"band": 0.08, "lag": lag, "bps": bps, "liquidate": close}
    # Exercise the order checker only. No performance is inferred from this fixture.
    d, o = etf.simulate(p, t, "2026-01-02", "2026-01-30", {}, **opts)
    assert pennies.verify(p, t, d, o, **opts) >= 0
    o.at[0, "shares_ordered"] += 1
    with pytest.raises(ValueError, match="discrepancy"):
        pennies.verify(p, t, d, o, **opts)


def test_ranking_is_reproducible():
    table = pd.read_csv(RESULTS / "RESPONSE_search.csv")
    result = read("selection")
    assert search.rank(table) == result["eligible"]
    assert len(result["eligible"]) == 4
    assert result["eligible"][0] == result["selected"] == rule.PICK
    assert table.excess_sharpe.max() < 2
    with pytest.raises(ValueError):
        search.rank(table.iloc[:-1])
    with pytest.raises(ValueError):
        search.rank(pd.concat((table.iloc[:-1], table.head(1))))


def test_recompute_all_metrics():
    doc = read("development")
    assert doc["status"] == "development_only" and "screen" not in doc
    assert doc["registration"] == etf.digest(replay.LOCK)
    path = RESULTS / "RESPONSE_development.csv"
    assert doc["net_sha256"] == etf.digest(path)
    series = pd.read_csv(path, index_col="date", parse_dates=True, float_precision="round_trip")
    assert series.index.equals(etf_inputs.sessions("2017-01-03", etf.LAST_TEST))
    assert list(series) == engine.BOOKS
    table = pd.read_csv(RESULTS / "RESPONSE_search.csv").set_index(["name", "case"])
    for name in series:
        r = series[name]
        nav = (1 + r).cumprod()
        row = doc["books"][name]["standard"]
        assert row["cagr"] == pytest.approx(
            nav.iloc[-1] ** (365.25 / (r.index[-1] - r.index[0]).days) - 1
        )
        assert row["drawdown"] == pytest.approx(1 - (nav / nav.cummax().clip(lower=1)).min())
        for k, x in (("excess_sharpe", r - etf.cash_rates(r.index)), ("zero_sharpe", r)):
            assert row[k] == pytest.approx(x.mean() * np.sqrt(252) / x.std(ddof=1))
        key = rule.PICK if name == "response" else name
        for case, m in doc["books"][name].items():
            assert m["min_cash"] >= 0 and m["max_gross"] <= 1
            assert m["audit"]["max_abs_return_error"] < 1e-12
            for metric in ("cagr", "excess_sharpe", "zero_sharpe", "drawdown", "turnover_252"):
                assert m[metric] == pytest.approx(table.at[(key, case), metric], abs=1e-10)
    conditional = stats.estimates(series, None, "response", 21)
    base, slow = read("selection")["intervals"]
    for label in ("memory", "reference"):
        for key, value in conditional[label].items():
            np.testing.assert_allclose(base[label][key], value, atol=1e-11, rtol=0)
    for result in (base, slow):
        assert result["samples"] == 5000 and result["family_size"] == 48
        lo, hi = result["simultaneous_sharpe_gain_vs_memory"]
        assert lo < 0 < hi


def test_stress_includes_lag_failure():
    data = pd.read_csv(RESULTS / "RESPONSE_stress.csv").set_index("case")
    assert data.index.is_unique and len(data) == 26
    assert data.min_cash.min() >= 0 and data.max_gross.max() <= 1
    assert data.max_abs_return_error.max() < 1e-12
    assert data.at["response_lag3", "drawdown"] > data.at["memory_lag3", "drawdown"]


def test_year_concentration_and_revisions():
    from scripts.ridge_review import diagnostics

    doc = read("diagnostics")
    assert doc["overlap_pairs"] == 400 and doc["revised_closes"] == 6
    assert doc["status"] == "development_sensitivity_only"
    data = pd.read_csv(
        RESULTS / "RESPONSE_development.csv",
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    )
    log = diagnostics.contributions(data)
    assert len(log["years"]) == 10
    for year, value in log["years"].items():
        delta = value["other_years_log_gain"]
        assert delta == pytest.approx(
            doc["response_vs_memory"]["years"][year]["other_years_log_gain"], abs=1e-12
        )
        samples = data.loc[data.index.year != int(year)]
        assert np.exp(delta) == pytest.approx(
            (1 + samples.response).prod() / (1 + samples.memory).prod()
        )
    assert log["total_log_gain"] > 0 > log["years"]["2026"]["other_years_log_gain"]


def test_original_window_keeps_bytes_and_treasury_lag(tmp_path, monkeypatch):
    # Replay the cutoff operation on real archived records without inventing future quotes.
    dates = pd.to_datetime(["2026-08-27", "2026-08-28"])
    monkeypatch.setattr(replay, "ALL", dates)
    marks = etf.read_prices().tail(5)
    prices = tmp_path / "marks.csv"
    marks.to_csv(prices)
    rates = tmp_path / "tail.csv"
    table = pd.read_csv(etf_inputs.FRED, dtype=str)
    subset = table[table.observation_date.between("2026-08-24", "2026-08-28")]
    subset.to_csv(rates, index=False)
    dest = tmp_path / "staged"
    dest.mkdir()
    # The cutoff operation depends only on the first date field.
    earlier, review = replay.original_window((prices, prices, rates), prices, dest)
    assert all(f.read_bytes() == marks.iloc[:-1].to_csv().encode() for f in (*earlier[:2], review))
    assert earlier[2].read_bytes() == subset.iloc[:2].to_csv(index=False).encode()
    assert prices.read_bytes() == marks.to_csv().encode()
