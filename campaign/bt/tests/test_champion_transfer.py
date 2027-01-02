"""Regression tests on archived marks, published account returns and decision records."""

import json

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts.ridge_auction import screen
from scripts.ridge_global import panel
from scripts.ridge_transfer import book, increment, model, stability, study, tail

FAMILIES = {
    "full": (21, 19),
    "volume": (24, 8),
    "tail": (32, 32),
    "increment": (12, 12),
    "stability": (6, 6),
}


def csv(group, tag, **kw):
    return pd.read_csv(
        study.RESULTS / f"TRANSFER_{group}_{tag}.csv", float_precision="round_trip", **kw
    )


def doc(group):
    return json.loads((study.RESULTS / f"TRANSFER_{group}_decision.json").read_text())


@pytest.mark.parametrize("group", list(FAMILIES))
def test_full_family_and_endpoints(group):
    count, names = FAMILIES[group]
    daily = csv(group, "daily", index_col="date", parse_dates=True)
    grid = csv(group, "grid")
    verdict = doc(group)
    assert daily.index.equals(panel.CLOCK if group == "volume" else screen.CLOCK)
    assert list(daily)[:2] == study.CONTROLS
    assert len(grid) == 4 * (count + 2) and len(verdict["checks"]) == names
    assert len(grid.name.unique()) == count + 2 and not grid.duplicated(["name", "case"]).any()
    assert grid.min_cash.min() >= 0 and grid.max_gross.max() <= 1 and grid.daily_error.max() < 1e-12
    assert all(set(g.case) == set(study.replay.SCENARIOS) for _, g in grid.groupby("name"))
    assert [k for k, v in verdict["checks"].items() if not v["failed"]] == verdict["eligible"]
    for key, values in verdict["intervals"].items():
        assert key in daily
        assert [row["block"] for row in values] == [21, 63]
        assert all(v["family_size"] == count and v["samples"] == 5000 for v in values)
        assert all(np.isfinite(v["simultaneous_gain"]).all() for v in values)
        if group in ("tail", "increment", "stability"):
            expected = {"tail": 53, "increment": 65, "stability": 75}[group]
            assert all(v["family_size"] == expected for v in verdict["union"][key])
    # A selected subset of daily returns cannot be reused as a smaller family.
    more = {"increment": increment.NAMES, "tail": tail.NAMES, "stability": stability.NAMES}.get(
        group
    )
    with pytest.raises(ValueError, match="entire locked"):
        study.select(grid, daily, group == "volume", more)
    table = grid[grid.case == "standard"].set_index("name")
    rate = etf.cash_rates(daily.index)
    for name, r in daily.items():
        s = table.loc[name]
        nav = (1 + r).cumprod()
        years = (nav.index[-1] - nav.index[0]).days / 365.25
        assert abs(nav.iloc[-1] ** (1 / years) - 1 - s.cagr) < 1e-11
        assert abs((1 - nav / nav.cummax().clip(lower=1)).max() - s.drawdown) < 1e-11
        assert abs(etf.sharpe(r) - s.zero_sharpe) < 1e-11
        assert abs(etf.sharpe(r - rate) - s.excess_sharpe) < 1e-11


def test_pre_fit_returns_and_controls():
    ref = csv("full", "daily", index_col="date", parse_dates=True)
    for g in ("tail", "increment", "stability"):
        d = csv(g, "daily", index_col="date", parse_dates=True)
        pd.testing.assert_frame_equal(d[study.CONTROLS], ref[study.CONTROLS], check_exact=True)
    for name in ["state_42_liquid", "state_10_liquid"]:
        np.testing.assert_array_equal(ref[name].iloc[:505], ref.retest.iloc[:505])
    assert doc("full")["signal_audit"]["first_refit"] == "2019-01-04"
    assert doc("full")["signal_audit"]["observations"]["cash_entries"] == 179
    assert doc("tail")["signal_audit"]["target_rows"] == 32 * 2509
    assert doc("volume")["signal_audit"]["target_rows"] == 24 * 2430
    assert doc("increment")["signal_audit"]["max_excess_downside"] < 1e-12


def test_transfer_invariants_on_archive():
    p = etf.read_prices()
    w = etf.signals(p, baseline=True).loc[panel.CLOCK].to_numpy()
    scores = p[etf.TRADED].pct_change(21, fill_method=None).loc[panel.CLOCK].to_numpy()
    for mode in model.MODES:
        target = model.transfers(w, scores, mode)
        assert target.min() >= 0 and target.sum(axis=1).max() <= 0.95 + 1e-12
        assert (target + 1e-12 >= 0.6 * w).all()
        if mode != "liquid":
            np.testing.assert_allclose(w.sum(axis=1), target.sum(axis=1), rtol=0, atol=1e-12)
        if mode == "within":
            np.testing.assert_allclose(
                w[:, :2].sum(axis=1), target[:, :2].sum(axis=1), rtol=0, atol=1e-12
            )


def test_controls_are_insulated_from_order_changes():
    for label in ("reference", "retest", "state_10_liquid", "volume_63_5_stress"):
        settings = book.settings(label)
        assert not settings["partial"] and not settings["defer"]
        assert settings["band"] == (0 if label == "reference" else 0.08)
    grid = csv("full", "grid")
    assert (grid.deferred_days.gt(0) == grid.name.isin(["joint", "defer"])).all()
    assert set(grid.loc[grid.name == "joint", "deferred_days"]) == {301, 296, 313}
    assert not csv("volume", "grid").deferred_days.any()


def test_precise_pre_split_limit_and_missing_session():
    p = etf.read_prices()
    # Test conversion only. The public data fixture never scores an account without cash evidence.
    account = book.Accounts(p, {}, panel.CLOCK)
    day = panel.CLOCK.get_loc("2022-03-10")
    assert account.lots[day, 0] == 2 and account.limits[day, 0] == 264.71
    with pytest.raises(ValueError, match="history"):
        book.Accounts(p.drop(index=panel.CLOCK[100]), {}, panel.CLOCK)


def test_explanatory_controls_and_attribution():
    controls = pd.read_csv(study.RESULTS / "TRANSFER_diagnostics.csv", float_precision="round_trip")
    contrib = pd.read_csv(study.RESULTS / "TRANSFER_attribution.csv", float_precision="round_trip")
    original = csv("increment", "grid")
    peak = "difference_42_free"
    names = {"retest", peak, "constant", "lagged", "smh_only", "without_smh_change"}
    assert len(controls) == 24 and not controls.duplicated(["name", "case"]).any()
    assert set(controls.case) == set(study.replay.SCENARIOS) == set(contrib.case)
    assert controls.min_cash.min() >= 0 and controls.max_gross.max() <= 1
    assert controls.daily_error.max() < 1e-12 and (controls.fills <= controls.orders).all()
    components = ["SMH", "QQQ", "GLD", "TLT", "UUP", "fees"]
    np.testing.assert_allclose(contrib[components].sum(axis=1), contrib.net_bp, rtol=0, atol=1e-10)
    assert (contrib.loc[contrib.year < 2019, components] == 0).all().all()
    for case, rows in controls.groupby("case"):
        assert set(rows.name) == names
        scores = rows.set_index("name")
        base = original.loc[original.case == case].set_index("name")
        for name in ("retest", peak):
            pd.testing.assert_series_equal(
                scores.loc[name, base.columns], base.loc[name], check_exact=True
            )
        target = scores.mean_smh_target_after_start
        assert target[peak] == target.smh_only and target.retest == target.without_smh_change
        assert target.constant > target.retest
        linked = contrib.loc[contrib.case == case]
        assert list(linked.year) == list(range(2017, 2027))
        expected = 1e4 * (base.loc[peak, "cagr"] - base.loc["retest", "cagr"])
        assert abs(linked.net_bp.sum() - expected) < 1e-8


def test_deletion_fits_only_use_mature_nonoverlapping_labels():
    for i in range(504, len(screen.CLOCK), 21):
        full, *out = stability.subsets(i)
        assert full[-1] + 44 == i - 1 and full[0] >= 126 and len(full) <= 1008
        assert len(out) == 4
        for keep, drop in zip(out, np.array_split(full, 4), strict=True):
            overlap = (full + 44 >= drop[0] + 1) & (full + 1 <= drop[-1] + 44)
            np.testing.assert_array_equal(keep, full[~overlap])
    checks = doc("stability")["signal_audit"]
    assert checks["ridge_fits"] == 960 and checks["max_weight_error"] < 1e-12
    daily = csv("stability", "daily", index_col="date")
    for key in daily.columns[2:]:
        np.testing.assert_array_equal(daily[key].iloc[:505], daily.retest.iloc[:505])
