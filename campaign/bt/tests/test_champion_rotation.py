"""Real historical inputs and frozen evidence only. No future quotes are generated."""

import json

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as trial
from scripts import etf_inputs
from scripts.ridge import model
from scripts.ridge_rotation import experiments, intervals, replay, rule, verify

RESULTS = replay.START.parent


def record(name):
    return json.loads((RESULTS / f"ROTATION_{name}.json").read_text())


def test_registration():
    replay.check_code()
    zero = record("start")
    assert zero["status"] == "pending" and zero["sessions"] == 0
    assert zero["registration"] == trial.digest(replay.LOCK)
    assert zero["inputs"] == json.loads((RESULTS / "RIDGE_start.json").read_text())["inputs"]
    assert "screen" not in zero and "books" not in zero
    assert etf_inputs.completed(zero["as_of"]).empty
    with pytest.raises(ValueError, match="session count"):
        replay.prior_net(replay.START, etf_inputs.CALENDAR[:0], zero["as_of"])


def test_prior_checkpoint_and_clock(tmp_path):
    first = etf_inputs.CALENDAR[:1]
    time = "2026-12-28T16:01-05:00"
    assert replay.prior_net(replay.START, first, time) is None
    changed = tmp_path / "checkpoint.json"
    fake = record("start")
    fake["through"] = "2026-12-23"
    changed.write_text(json.dumps(fake))
    with pytest.raises(ValueError, match="pending"):
        replay.prior_net(changed, first, time)
    fake.update(
        status="provisional", sessions=1, through="2026-12-28", as_of=time, net_sha256="invalid"
    )
    changed.write_text(json.dumps(fake))
    (tmp_path / "net.csv").write_text("date,reference\n")
    with pytest.raises(ValueError, match="returns changed"):
        replay.prior_net(changed, etf_inputs.CALENDAR[:2], "2026-12-29T16:01-05:00")


@pytest.fixture(scope="module")
def history():
    prices = trial.read_prices(end=pd.Timestamp("2024-06-28"))
    # Test the price-only transfer functions on historical base allocations.
    # The scored development results always require the actual dated actions.
    base = model.ridge(prices)
    return prices, base, rule.targets(prices, base)


def test_independent_reconstruction_and_future_invariance(history):
    p, base, w = history
    assert verify.verify(p, base, w)["max_absolute_error"] < 1e-11
    for day in ("2017-01-03", "2020-03-19", "2023-05-05", "2024-04-01"):
        early = rule.targets(p.loc[:day], base.loc[:day])
        pd.testing.assert_frame_equal(early, w.loc[:day], atol=1e-13, rtol=0)
    original = dict(experiments.mixes(p, {}, base))["half_tilt"]
    np.testing.assert_allclose(
        original.loc["2016-12-29":], w.loc["2016-12-29":], atol=1e-13, rtol=0, equal_nan=False
    )


def test_broken_target_and_historical_window_rejected(history):
    p, base, w = history
    bad = w.copy()
    bad.at["2022-03-21", "SMH"] += 0.0001
    with pytest.raises((AssertionError, ValueError)):
        verify.verify(p, base, bad)
    for development in (True, False):
        with pytest.raises(ValueError, match="session window"):
            replay.evaluate(p, {}, None, p.index[-252:], development)


def test_complete_search_and_tradeoffs():
    frame = pd.read_csv(RESULTS / "ROTATION_search.csv")
    assert frame.shape[0] == 62 * 4
    assert not frame.duplicated(["name", "case"]).any()
    base = frame[frame.name == "guard"].set_index("case")
    leads = []
    for name, g in frame.groupby("name"):
        assert set(g.case) == set(replay.original.SCENARIOS)
        x = g.set_index("case").reindex(base.index)
        if (
            (x.cagr > base.cagr)
            & (x.drawdown < base.drawdown)
            & (x.excess_sharpe > base.excess_sharpe)
        ).all():
            leads.append(name)
    assert leads == ["half_tilt"]
    assert frame.excess_sharpe.max() < 2
    assert frame.loc[frame.excess_sharpe.idxmax(), "name"] == "pair_budget_63"


def test_development_metrics_and_limits():
    doc = record("development")
    assert doc["status"] == "development_only" and "screen" not in doc
    assert doc["registration"] == trial.digest(replay.LOCK)
    path = RESULTS / "ROTATION_development.csv"
    assert doc["net_sha256"] == trial.digest(path)
    data = pd.read_csv(path, index_col="date", parse_dates=True, float_precision="round_trip")
    assert data.index.equals(etf_inputs.sessions("2017-01-03", trial.LAST_TEST))
    nav = (1 + data.rotation).cumprod()
    years = (nav.index[-1] - nav.index[0]).days / 365.25
    row = doc["books"]["rotation"]["standard"]
    assert row["cagr"] == pytest.approx(nav.iloc[-1] ** (1 / years) - 1)
    assert row["drawdown"] == pytest.approx(1 - (nav / nav.cummax().clip(lower=1)).min())
    excess = data.rotation - trial.cash_rates(nav.index)
    assert row["excess_sharpe"] == pytest.approx(np.sqrt(252) * excess.mean() / excess.std())
    assert doc["decimal_limits"]["guard"]["standard"] == 1
    assert doc["decimal_limits"]["ridge"]["standard"] == 2
    table = pd.read_csv(RESULTS / "ROTATION_search.csv")
    for book in replay.BOOKS:
        for case, result in doc["books"][book].items():
            assert result["audit"]["max_abs_return_error"] < 1e-12
            assert result["min_cash"] >= 0 and result["max_gross"] <= 1
            if book in ("rotation", "reference", "guard"):
                name = "half_tilt" if book == "rotation" else book
                ref = table[(table.name == name) & (table.case == case)].iloc[0]
                for field in ("cagr", "drawdown", "excess_sharpe", "zero_sharpe"):
                    assert result[field] == pytest.approx(ref[field], abs=1e-11)


def test_selection_intervals_and_revisions():
    reports = record("intervals")
    assert [r["block"] for r in reports] == [21, 63]
    for r in reports:
        assert r["samples"] == 5000 and r["family_size"] == 60
        low, high = r["simultaneous_sharpe_gain_vs_guard"]
        assert low < 0 < high
    revision = record("revisions")
    assert len(revision["changed_symbols"]) == 6
    assert (
        revision["rotation"]["pinned"]["cagr"]
        == record("development")["books"]["rotation"]["standard"]["cagr"]
    )
    assert revision["rotation"]["abs_desired_unit_change"] == 0


def test_paired_interval_reproduction():
    net = pd.DataFrame()
    for tag, key in (("ETF", "reference"), ("RIDGE", "guard"), ("ROTATION", "rotation")):
        frame = pd.read_csv(
            RESULTS / f"{tag}_development.csv",
            index_col="date",
            parse_dates=True,
            float_precision="round_trip",
        )
        net[key] = frame[key]
    check = intervals.estimates(net, None, "rotation", 21)
    saved = record("intervals")[0]
    for key in ("reference", "guard"):
        for metric in check[key]:
            np.testing.assert_allclose(check[key][metric], saved[key][metric], rtol=0, atol=1e-11)


def test_capital_size_sensitivity():
    table = pd.read_csv(RESULTS / "ROTATION_sizing.csv")
    assert len(table) == 9 and (table.sessions == 2509).all()
    assert table.min_cash.min() >= 0 and table.max_gross.max() <= 1
    assert table.max_abs_return_error.max() < 1e-12
    for capital, group in table.groupby("capital"):
        row = group.set_index("name")
        assert row.at["rotation", "drawdown"] < row.at["guard", "drawdown"]
        assert row.at["rotation", "excess_sharpe"] > row.at["guard", "excess_sharpe"]
        assert (row.at["rotation", "cagr"] > row.at["guard", "cagr"]) == (capital < 1_000_000)
