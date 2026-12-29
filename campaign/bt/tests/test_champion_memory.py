"""Ridge Memory checks on actual historical closes, without mock forward prices."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts import etf_inputs
from scripts.ridge import model
from scripts.ridge_memory import comparison, independent, replay, rule
from scripts.ridge_memory.research import screen
from scripts.ridge_memory.research.universe import combine
from scripts.ridge_rotation import rule as rotation_rule

RESULTS = Path(__file__).resolve().parents[2] / "results"


def record(tag):
    return json.loads((RESULTS / f"MEMORY_{tag}.json").read_text())


def test_preflight_links_to_registered_rotation():
    replay.check_code()
    first = record("start")
    assert first["status"] == "pending" and first["sessions"] == 0
    assert not {"cases", "intervals", "screen", "net_sha256"}.intersection(first)
    assert first["registration"] == etf.digest(replay.LOCK)
    assert first["rotation_checkpoint_sha256"] == etf.digest(replay.parent.START)
    assert first["calendar_sha256"] == etf_inputs.calendar_hash()
    assert first["inputs"] == json.loads(replay.parent.START.read_text())["inputs"]
    assert etf_inputs.completed(first["as_of"]).empty
    prior, net = replay.prior(replay.START, etf_inputs.CALENDAR[:1], "2026-12-28T16:01-05:00")
    assert prior == replay.parent.START and net is None


def test_clock_and_prior_rejections(tmp_path):
    clock = etf_inputs.CALENDAR[:1]
    stamp = "2026-12-28T16:01-05:00"
    with pytest.raises(ValueError, match="preceding"):
        replay.prior(None, clock, stamp)
    with pytest.raises(ValueError, match="clock"):
        replay.prior(replay.START, clock[:0], stamp)
    previous = tmp_path / "checkpoint.json"
    doc = record("start")
    doc["through"] = "2026-12-23"
    previous.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="original"):
        replay.prior(previous, clock, stamp)
    doc.update(as_of=stamp, sessions=1, status="provisional")
    previous.write_text(json.dumps(doc))
    (tmp_path / "rotation").mkdir()
    (tmp_path / "rotation" / "checkpoint.json").write_text("{}")
    with pytest.raises(ValueError, match="Rotation checkpoint changed"):
        replay.prior(previous, etf_inputs.CALENDAR[:2], "2026-12-29T16:01-05:00")


@pytest.fixture(scope="module")
def history():
    p = etf.read_prices(end=pd.Timestamp("2024-06-28"))
    # Test the price-only transfers on real prices. Scoring always requires
    # the full pinned distribution history.
    base = rotation_rule.targets(p, model.ridge(p))
    return p, base, rule.targets(p, base)


def test_shock_survival_and_independent_portfolio(history):
    prices, base, positions = history
    scores = independent.path_scores(prices)
    calculated = rule.memory(prices[rule.GROWTH + rule.SECTORS]).to_numpy()
    np.testing.assert_allclose(calculated[78:], scores[78:], rtol=0, atol=1e-10, equal_nan=False)
    assert independent.verify(prices, base, positions)["max_absolute_error"] < 1e-11
    bad = positions.copy()
    bad.at["2023-05-05", "QQQ"] += 1e-4
    with pytest.raises((AssertionError, ValueError)):
        independent.verify(prices, base, bad)


def test_earlier_prices_only(history):
    prices, base, positions = history
    for day in ("2017-01-03", "2020-03-19", "2023-05-05", "2024-04-01"):
        early = rule.targets(prices.loc[:day], base.loc[:day])
        pd.testing.assert_frame_equal(positions.loc[:day], early, atol=1e-13, rtol=0)
    proposed = dict(combine(prices, {}, base))[screen.PICK]
    np.testing.assert_allclose(
        positions.loc["2016-12-29":],
        proposed.loc["2016-12-29":],
        rtol=0,
        atol=1e-12,
        equal_nan=False,
    )
    for dev in (False, True):
        with pytest.raises(ValueError, match="evaluation dates"):
            replay.evaluate(prices, {}, None, prices.index[-252:], dev)


def test_search_selection_and_missing_trials():
    data = pd.read_csv(RESULTS / "MEMORY_search.csv")
    assert len(data) == 53 * 4 and data.name.nunique() == 53
    report = record("selection")
    assert screen.select(data) == report["eligible"]
    assert len(report["eligible"]) == 8 and report["eligible"][0] == screen.PICK
    assert report["selected"] == screen.PICK
    with pytest.raises(ValueError, match="Missing execution"):
        screen.select(data.iloc[:-1])
    assert data.excess_sharpe.max() < 2


def test_remeasure_and_stress():
    report = record("development")
    assert report["status"] == "development_only" and "screen" not in report
    assert report["registration"] == etf.digest(replay.LOCK)
    assert report["rotation_checkpoint_sha256"] == etf.digest(RESULTS / "ROTATION_development.json")
    path = RESULTS / "MEMORY_development.csv"
    assert report["net_sha256"] == etf.digest(path)
    r = pd.read_csv(path, index_col="date", parse_dates=True, float_precision="round_trip").memory
    assert r.index.equals(etf_inputs.sessions("2017-01-03", etf.LAST_TEST))
    nav = (1 + r).cumprod()
    row = report["cases"]["standard"]
    assert row["cagr"] == pytest.approx(
        nav.iloc[-1] ** (365.25 / (r.index[-1] - r.index[0]).days) - 1
    )
    assert row["drawdown"] == pytest.approx(1 - (nav / nav.cummax().clip(lower=1)).min())
    x = r - etf.cash_rates(r.index)
    assert row["excess_sharpe"] == pytest.approx(x.mean() * np.sqrt(252) / x.std(ddof=1))
    table = pd.read_csv(RESULTS / "MEMORY_search.csv").set_index(["name", "case"])
    for case, value in report["cases"].items():
        assert value["audit"]["max_abs_return_error"] < 1e-12
        assert value["min_cash"] >= 0 and value["max_gross"] <= 1
        for key in ("cagr", "drawdown", "excess_sharpe", "zero_sharpe", "turnover_252"):
            assert value[key] == pytest.approx(table.loc[(screen.PICK, case), key], abs=1e-10)


def test_stress_and_revisions():
    table = pd.read_csv(RESULTS / "MEMORY_stress.csv").set_index("case")
    assert table.index.is_unique and len(table) == 24
    assert table.min_cash.min() >= 0 and table.max_gross.max() <= 1
    assert table.max_abs_return_error.max() < 1e-12
    for key in ("10000", "100000", "1000000", "triple_fee", "two_extra_sessions"):
        a, b = table.loc["memory_" + key], table.loc["rotation_" + key]
        assert a.cagr > b.cagr and a.excess_sharpe > b.excess_sharpe and a.drawdown < b.drawdown
    revised = record("revision")
    assert revised["absolute_unit_change"] == 0
    assert revised["revised"]["drawdown"] == record("development")["cases"]["standard"]["drawdown"]


def test_paired_intervals_and_search_adjustment():
    net = pd.DataFrame()
    for tag, key in (("ETF", "reference"), ("ROTATION", "rotation"), ("MEMORY", "memory")):
        df = pd.read_csv(
            RESULTS / f"{tag}_development.csv",
            index_col="date",
            parse_dates=True,
            float_precision="round_trip",
        )
        net[key] = df[key]
    reports = record("selection")["intervals"]
    assert [r["block"] for r in reports] == [21, 63]
    actual = comparison.compare(net, None, "memory")
    for label in ("rotation", "reference"):
        for key, result in actual[label].items():
            np.testing.assert_allclose(result, reports[0][label][key], atol=1e-11, rtol=0)
    for item in reports:
        assert item["samples"] == 5000 and item["family_size"] == 51
        low, high = item["simultaneous_sharpe_gain_vs_rotation"]
        assert low < 0 < high
