"""Regression, causality, accounting and inference checks for the energy study."""
import json

import numpy as np
import pandas as pd
import pytest

from campaign.hunts.ENERGY_TRANSFER_1 import audit, diversity, legs, replay, reserve, run


@pytest.fixture(scope="module")
def book():
    r, fit, c, frozen = replay.inputs()
    return r, fit, c, frozen, legs.leg_risks()


def test_frozen_reconstruction_and_new_path(book):
    r, fit, c, frozen, risk = book
    m = audit.final_book(c, fit, risk)
    baseline, base_cost = replay.net(r, c)
    candidate, fee = replay.net(r, m)
    assert len(r) == 4806 and (r.index >= replay.SPLIT).sum() == 2520
    assert abs(baseline-frozen).max() < 1e-12
    assert m.CFX4.eq(0).all() and (m >= 0).all().all()
    np.testing.assert_allclose(m.sum(axis=1), 1, rtol=0, atol=1e-14)
    assert replay.sharpe(candidate.loc[replay.SPLIT:]) == pytest.approx(4.249778156748)
    assert replay.stats(candidate)["ann"] == pytest.approx(.270917364936)
    assert replay.drag(fee, base_cost)["rolling_bp"] == pytest.approx(51.8612549)
    assert (fee.iloc[0], base_cost.iloc[0]) == (0, 0)
    np.testing.assert_allclose(fee.iloc[1:], np.abs(np.diff(m, axis=0)).sum(axis=1)*.00064)


def test_delayed_prices_and_nav_prefix(book):
    r, fit, c, _, risk = book
    t = r.index.get_loc("2020-03-19")
    altered = r.copy()
    altered.iloc[t:] = .01
    changed = replay.drift(altered, fit)
    stale = [x.copy() for x in risk]
    for x in stale:
        x.loc[x.index > r.index[t]-pd.Timedelta(days=7)] = 1.0
    w = audit.final_book(c, fit, risk)
    new = audit.final_book(changed, fit, stale)
    pd.testing.assert_frame_equal(w.iloc[:t+1], new.iloc[:t+1], check_exact=True)
    assert abs(w.iloc[t+1:]-new.iloc[t+1:]).to_numpy().max() > .01
    short = audit.final_book(c.iloc[:t+1], fit, [x.loc[:r.index[t]] for x in risk])
    pd.testing.assert_frame_equal(w.iloc[:t+1], short, check_exact=True)


def test_calendar_and_independent_risk_cuts(book):
    _, fit, c, _, _ = book
    c = c.loc[["2018-01-05", "2018-07-05"]]
    dates = c.index - pd.Timedelta(days=7)
    risks = [pd.Series([.001, .30], index=dates), pd.Series([.10, .01], index=dates)]
    m = audit.final_book(c, fit, risks)
    np.testing.assert_allclose(m[run.OIL].sum(axis=1), [.85, .30])
    np.testing.assert_allclose(m[run.GAS], [[.025, 0], [0, .30]])
    other = m.columns.difference(run.OIL + run.GAS)
    live = c[other].div(c[other].sum(axis=1), axis=0)
    expected = .10*live + np.outer([.025, .30], fit[other]/fit[other].sum())
    np.testing.assert_allclose(m[other], expected, rtol=0, atol=1e-15)


def test_fail_closed(book, tmp_path):
    r, fit, c, _, risk = book
    with pytest.raises(ValueError):
        run.choose(r, fit, c, run.state(r.index))
    with pytest.raises(ValueError):
        replay.drift(r, fit, 0)
    with pytest.raises(ValueError):
        reserve.reserve(c, risk, delay=0)
    with pytest.raises(ValueError):
        replay.net(r, c.iloc[::-1])
    with pytest.raises(ValueError):
        replay.net(r, c*1.01)
    source = tmp_path / "changed.csv"
    source.write_text("unexpected revision")
    with pytest.raises(ValueError):
        replay.check(source, replay.PINS["brwt7"])


def test_paired_intervals_against_explicit_wrapping(book):
    r, _, _, _, _ = book
    a, b = r.brwt7.iloc[:101], r.C5ng.iloc[:101]
    draws, length = 499, 13
    ci = replay.paired(a, b, length, draws)
    starts = np.random.default_rng(20261223).integers(len(a), size=(draws, 8))
    ix = (starts[:, :, None] + np.arange(length)).reshape(draws, -1)[:, :len(a)] % len(a)

    def direct(x):
        z = x.to_numpy()[ix]
        return (np.sqrt(252)*z.mean(axis=1)/z.std(axis=1, ddof=1),
                np.expm1(np.log1p(z).mean(axis=1)*252))

    for key, x, y in zip(["sr", "ann"], direct(a), direct(b)):
        np.testing.assert_allclose(ci[key], np.quantile(x-y, [.025, .975]), atol=1e-12, rtol=0)
    with pytest.raises(ValueError):
        replay.paired(a, b.iloc[::-1], length)


def test_published_results_and_controls(book):
    r, fit, c, _, _ = book
    result = json.loads((replay.HERE / "diversity.json").read_text())
    books = {"C": c, **diversity.candidates(c, fit)}
    for arm, w in books.items():
        x, _ = replay.net(r, w)
        rec = result["arms"][arm]
        for scope, path in [("full", x), ("evaluation", x.loc[replay.SPLIT:])]:
            assert replay.stats(path) == pytest.approx(rec[scope], abs=1e-12)
    after = r.index >= replay.SPLIT
    x, y = [replay.net(r, books[k])[0][after] for k in ("M", "C")]
    for alpha, expected in [(.05, result["intervals"]["21"]), (.05/8, result["adjusted"])]:
        got = replay.paired(x, y, 21, alpha=alpha)
        for k in ["sr", "ann"]:
            np.testing.assert_allclose(got[k], expected[k], rtol=0, atol=1e-10)
            assert (got[k][0] > 0) == (alpha == .05)


def test_ledger_round_trip(book, tmp_path):
    r, fit, c, _, risk = book
    m = audit.final_book(c, fit, risk)
    audit.export(tmp_path, r.iloc[:80], c.iloc[:80], m.iloc[:80])
    daily = pd.read_csv(tmp_path / "daily.csv")
    assert len(daily) == 80
    np.testing.assert_allclose(daily.M, replay.net(r, m)[0].iloc[:80], rtol=0, atol=1e-12)


def test_daily_publication(book):
    r, fit, c, _, risk = book
    daily = pd.read_csv(replay.HERE / "daily.csv", index_col="date", parse_dates=True)
    assert daily.index.equals(r.index)
    for key, w in [("C", c), ("M", audit.final_book(c, fit, risk))]:
        x, fee = replay.net(r, w)
        np.testing.assert_allclose(daily[key], x, rtol=0, atol=1e-12)
        np.testing.assert_allclose(daily[key+"_cost"], fee, rtol=0, atol=1e-12)
