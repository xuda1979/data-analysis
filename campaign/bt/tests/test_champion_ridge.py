"""Offline checks for the Ridge registration and the Guard extension."""
import json

import numpy as np
import pandas as pd
import pytest

from scripts import champion_etf as trial, etf_inputs
from scripts.ridge import independent, model, replay


@pytest.fixture(scope="module")
def archive():
    # Real, unmodified historical panel. Never move observations to future dates.
    return trial.read_prices(end=pd.Timestamp("2024-06-28"))


def test_lock_and_no_score_at_registration():
    replay.verify_code()
    initial = replay.RESULTS / "RIDGE_start.json"
    prior = json.loads(initial.read_text())
    assert prior["status"] == "pending" and prior["sessions"] == 0
    assert "screen" not in prior and "books" not in prior
    assert prior["calendar_sha256"] == etf_inputs.calendar_hash()
    assert etf_inputs.completed(prior["as_of"]).empty
    assert replay.check_previous(initial, etf_inputs.CALENDAR[:1]) is None
    with pytest.raises(ValueError, match="no new sessions"):
        replay.check_previous(initial, etf_inputs.CALENDAR[:0])


def test_causality_at_refits_and_truncated_histories(archive):
    w = model.ridge(archive)
    guard = model.guard(archive, {}, w)
    for cutoff in ("2017-01-03", "2020-03-19", "2023-05-04", "2024-04-01"):
        short = archive.loc[:cutoff]
        earlier = model.ridge(short)
        for left, right in [(w, earlier), (guard, model.guard(short, {}, earlier))]:
            pd.testing.assert_frame_equal(left.loc[:cutoff], right, rtol=0, atol=1e-13)


def test_independent_forecasts_ignore_unmatured_labels(archive):
    panel = archive[independent.PANEL].to_numpy()
    x, risk = independent._features(panel)
    for h in (5, 21):
        pred, count = independent._predictions(archive.index, panel, x, risk, h)
        assert count > 20
        np.testing.assert_allclose(pred[4:], model.forecasts(archive, h).iloc[4:],
                                   atol=1e-10, rtol=0, equal_nan=False)


def test_shock_gate_and_warmup(archive):
    # No historical action files are redistributed. Verify the zero-income
    # diagnostic and the period before a complete action window exists.
    p = archive.loc[:"2018-03-01"]
    share = model.bond_share(p, {})
    assert share.first_valid_index() == p.loc["2017":].index[66]
    ridge = model.ridge(p)
    guard = model.guard(p, {}, ridge)
    assert independent.verify_overlay(p, {}, ridge, guard) < 1e-11
    aligned = guard.loc["2016-12-29":]
    assert aligned.min().min() >= 0 and aligned.sum(axis=1).max() <= .950000001
    for when in ("2016-12-29", "2017-07-03", "2018-03-01"):
        broken = guard.copy()
        broken.at[when, "TLT"] += .0001
        with pytest.raises(AssertionError, match="causal reconstruction"):
            independent.verify_overlay(p, {}, ridge, broken)


def test_no_historical_relabelling(archive):
    with pytest.raises(ValueError, match="dates"):
        replay.evaluate(archive, {}, None, archive.index[-252:], False)
    with pytest.raises(ValueError, match="dates"):
        replay.evaluate(archive, {}, None, archive.index[-21:], True)


def test_remeasure_two_development_books():
    path = replay.RESULTS / "RIDGE_development.csv"
    record = json.loads((replay.RESULTS / "RIDGE_development.json").read_text())
    assert record["net_sha256"] == trial.digest(path)
    assert record["registration"] == trial.digest(replay.HERE / "LOCK.sha256")
    assert record["status"] == "development_only" and "screen" not in record
    returns = pd.read_csv(path, index_col="date", parse_dates=True, float_precision="round_trip")
    assert returns.index.equals(etf_inputs.sessions("2017-01-03", trial.LAST_TEST))
    assert list(returns) == list(replay.BOOKS)
    for key, r in returns.items():
        row = record["books"][key]["standard"]
        path = np.exp(np.log1p(r).cumsum())
        years = (r.index[-1]-r.index[0]).days/365.25
        assert path.iloc[-1] ** (1/years) - 1 == pytest.approx(row["cagr"])
        assert 1-(path/path.cummax().clip(lower=1)).min() == pytest.approx(row["drawdown"])
        assert trial.sharpe(r) == pytest.approx(row["zero_sharpe"])
        assert trial.sharpe(r-trial.cash_rates(r.index)) == pytest.approx(row["excess_sharpe"])
        for case in record["books"][key].values():
            assert case["audit"]["max_abs_return_error"] < 1e-12
            assert case["max_gross"] <= 1 and case["min_cash"] >= 0


def test_search_and_interval_evidence():
    table = pd.read_csv(replay.RESULTS / "RIDGE_search.csv")
    assert table.shape[0] == 54 * 3
    assert not table.duplicated(["name", "case"]).any()
    assert (table.groupby("name").size() == 3).all()
    report = json.loads((replay.RESULTS / "RIDGE_development.json").read_text())
    for case in ("standard", "extra_delay", "double_fee"):
        data = table.loc[table.case == case].set_index("name")
        for name, book in [("ridge", "ridge"), ("guard_cash_combo", "guard")]:
            for k in ("cagr", "drawdown", "excess_sharpe", "zero_sharpe"):
                assert data.loc[name, k] == pytest.approx(report["books"][book][case][k], abs=1e-11)
    intervals = json.loads((replay.RESULTS / "RIDGE_intervals.json").read_text())
    assert [i["block"] for i in intervals] == [21, 63]
    assert all(i["family_size"] == 51 and i["samples"] == 5000 for i in intervals)
    np.testing.assert_allclose(intervals[0]["candidate_excess_sharpe"],
                               report["intervals"]["guard"]["excess_sharpe"], rtol=0, atol=1e-10)


def test_checkpoint_refuses_modified_prior_evidence(tmp_path):
    previous = tmp_path / "checkpoint.json"
    data = json.loads((replay.RESULTS / "RIDGE_start.json").read_text())
    data.update(status="provisional", sessions=1, net_sha256="incorrect")
    previous.write_text(json.dumps(data))
    (tmp_path / "net.csv").write_text("date,reference,ridge,guard\n")
    with pytest.raises(ValueError, match="returns changed"):
        replay.check_previous(previous, etf_inputs.CALENDAR[:2])


def test_registered_ridge_return_bytes():
    # Restore the date,ret schema from the private December 25 registration.
    import hashlib
    source = (replay.RESULTS / "RIDGE_development.csv").read_bytes().splitlines()
    assert source[0] == b"date,ridge,guard"
    original = b"date,ret\n" + b"".join(line.rsplit(b",", 1)[0] + b"\n" for line in source[1:])
    assert hashlib.sha256(original).hexdigest() == (
        "82ce50473f71b4076f78d16a72ec00606417a904108b38e78d4d099965f5e1d2"
    )


def test_disclosed_development_selection():
    table = pd.read_csv(replay.RESULTS / "RIDGE_search.csv")
    controls = table[table.name == "ridge"].set_index("case")
    selected = {}
    for name, group in table.groupby("name"):
        rows = group.set_index("case").reindex(controls.index)
        better = ((rows.cagr > controls.cagr) & (rows.drawdown < controls.drawdown)
                  & (rows.excess_sharpe > controls.excess_sharpe))
        if better.all():
            selected[name] = rows.at["double_fee", "drawdown"]
    assert len(selected) == 5
    assert min(selected, key=selected.get) == "guard_cash_combo"
    assert table.excess_sharpe.max() < 2
