"""Public regressions use archived ETF observations and derived portfolio series."""

import json

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts.ridge_global import book, check_learning, learning, panel, rule, study


@pytest.fixture(scope="module")
def archive():
    countries, volume = panel.countries()
    prices = etf.read_prices()
    base = etf.signals(prices, baseline=True).loc[panel.DECISIONS]
    return prices.loc[panel.HISTORY].join(countries), volume, base


def test_dates_and_coverage(archive):
    p, v, _ = archive
    routes = pd.read_csv(panel.HERE / "markets.csv")
    assert len(routes) == routes.market.nunique() == 36
    assert set(routes.us_etf_archive[routes.status == "proxy tested"]) == set(rule.COUNTRY)
    assert p.index.equals(panel.HISTORY) and v.index.equals(p.index)
    assert len(panel.CLOCK) == 2427 and panel.CLOCK[-1] == etf.CUTOFF
    assert list(v) == rule.COUNTRY


def test_reject_changed_cash_calendar_and_budget(archive):
    p, _, base = archive
    with pytest.raises(ValueError, match="vintage"):
        panel.distributions(panel.HERE / "markets.csv")
    with pytest.raises(ValueError, match="clock"):
        book.prepare(p[panel.ASSETS].drop(index=panel.CLOCK[30]), {})
    invalid = base.reindex(columns=panel.ASSETS, fill_value=0.0)
    invalid.iloc[20, 0] = 0.96
    with pytest.raises(ValueError, match="Budget"):
        book.run(None, {"invalid": invalid})


def test_trigger_cent_boundary_on_real_pre_split_quote(archive):
    p, _, _ = archive
    # Test price conversion only. No portfolio simulated with absent income.
    *_, unit, legacy, precise = book.prepare(p[panel.ASSETS], {})
    day = panel.CLOCK.get_loc("2022-03-10")
    assert unit[day, 0] == 2
    assert legacy[day, 0] * 2 == 264.70
    assert precise[day, 0] * 2 == 264.71


def test_first_stage_including_control_budgets(archive):
    p, v, base = archive
    books, audit = study.generate(p, v, base, base)
    assert len(books) == 38 and audit["rules"] == 36
    assert audit["max_abs_error"] < 1e-12
    for t in books.values():
        assert t.index.equals(panel.DECISIONS)
        assert np.isfinite(t).all().all() and t.min().min() >= 0
        assert t.sum(axis=1).max() <= 0.95 + 1e-12
    for name in ["equal", "momentum"]:
        np.testing.assert_allclose(books[name][rule.COUNTRY].sum(axis=1), 0.1425)


def test_first_label_waits_for_both_exits(archive):
    p, _, _ = archive
    # First 26 sessions of 2017 have no ex-date among the label instruments.
    sample = p.loc[panel.CLOCK[:26]]
    labels = learning.outcomes(sample, {})
    clock, expected = check_learning._examples(sample, {})
    assert check_learning._compare_labels(clock, expected, labels) < 1e-12
    earlier = learning.outcomes(sample.iloc[:18], {})
    for mode, pair in labels.items():
        for k, leg in enumerate(pair):
            assert leg.iloc[:12].isna().all().all() and leg.iloc[12].notna().any()
            pd.testing.assert_frame_equal(leg.iloc[:18], earlier[mode][k], check_exact=True)


@pytest.mark.parametrize("prefix", ["GLOBAL_", "GLOBAL_follow_"])
def test_every_setting_and_public_path(prefix):
    path = study.RESULTS
    decision = json.loads((path / (prefix + "decision.json")).read_text())
    table = pd.read_csv(path / (prefix + "search.csv"), float_precision="round_trip")
    sample = pd.read_csv(
        path / (prefix + "development.csv"),
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    )
    assert sample.index.equals(panel.CLOCK)
    assert len(table) == 152 and not table.duplicated(["name", "case"]).any()
    assert table.daily_error.max() < 1e-12 and table.min_cash.min() >= -1e-7
    assert table.max_gross.max() <= 1 + 1e-12
    assert len(decision["checks"]) == 32 and not decision["eligible"]
    assert all(c["failed"] for c in decision["checks"].values())
    with pytest.raises(ValueError, match="Expected all"):
        study.rank(table, sample)
    grid = table[table.case == "standard"].set_index("name")
    if prefix == "GLOBAL_follow_":
        first = pd.read_csv(path / "GLOBAL_search.csv", float_precision="round_trip")
        first = first[first.case == "standard"].set_index("name")
        pd.testing.assert_frame_equal(grid.loc[study.CONTROLS], first.loc[study.CONTROLS])
        extra = list(set(sample) - set(grid.index))
        grid = pd.concat([grid, first.loc[extra]])
    for name, r in sample.items():
        s = grid.loc[name]
        nav = (1 + r).cumprod()
        years = (r.index[-1] - r.index[0]).days / 365.25
        assert abs(nav.iloc[-1] ** (1 / years) - 1 - s.cagr) < 1e-11
        assert abs((1 - nav / nav.cummax().clip(lower=1)).max() - s.drawdown) < 1e-11
        assert abs(etf.sharpe(r) - s.zero_sharpe) < 1e-11
        assert abs(etf.sharpe(r - etf.cash_rates(r.index)) - s.excess_sharpe) < 1e-11


def test_simultaneous_interval_keeps_exact_ties():
    record = json.loads((study.RESULTS / "GLOBAL_follow_decision.json").read_text())
    for kind, size in (("intervals", 32), ("combined", 64)):
        for estimates in record[kind].values():
            assert [x["block"] for x in estimates] == [21, 63]
            for x in estimates:
                assert x["family_size"] == size and x["samples"] == 5000
                assert x["identical_to_retest"] == [
                    "dislocation_42_rotate_external",
                    "dislocation_126_rotate_external",
                ]
                low, high = x["simultaneous_gain_vs_retest"]
                assert np.isfinite([low, high]).all() and low < 0 < high


def test_attribution_matches_published_growth_and_fees():
    attribution = pd.read_csv(study.RESULTS / "GLOBAL_attribution.csv")
    assert len(attribution) == 16 and not attribution.duplicated(["case", "name"]).any()
    for group, column in [
        (rule.COUNTRY, "country_bp"),
        (etf.TRADED, "original_assets_bp"),
        (panel.ASSETS, "cagr_gain_bp"),
    ]:
        parts = attribution[[x + "_bp" for x in group]].sum(axis=1)
        np.testing.assert_allclose(parts, attribution[column], rtol=0, atol=1e-8)
    grids = [
        pd.read_csv(study.RESULTS / (s + "search.csv")).set_index(["case", "name"])
        for s in ["GLOBAL_", "GLOBAL_follow_"]
    ]
    for row in attribution.itertuples():
        grid = grids[int(row.name.endswith("_own"))]
        expected = grid.at[(row.case, row.name), "cagr"] - grid.at[(row.case, "retest"), "cagr"]
        assert abs(10000 * expected - row.cagr_gain_bp) < 1e-8
