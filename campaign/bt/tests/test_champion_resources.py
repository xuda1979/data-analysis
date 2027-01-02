"""Check all published resource outcomes without the private provider tables."""

import json
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts.ridge import replay
from scripts.ridge_global import panel as countries
from scripts.ridge_resources import (
    book,
    digital,
    energy,
    follow,
    oil,
    panel,
    rule,
    spot,
    study,
    timing,
)

FAMILIES = {
    "primary": (rule.NAMES, study.BASES, 49),
    "spot": (spot.NAMES, follow.CONTROLS, 85),
    "energy": (oil.NAMES, energy.CONTROLS, 124),
}


def read(name, **opts):
    return pd.read_csv(
        study.RESULTS / ("RESOURCES_" + name + ".csv"), float_precision="round_trip", **opts
    )


def record(name):
    return json.loads((study.RESULTS / ("RESOURCES_" + name + "_decision.json")).read_text())


@pytest.mark.parametrize("family", FAMILIES)
def test_complete_comparisons(family):
    names, baselines, count = FAMILIES[family]
    rows = read(family + "_grid")
    daily = read(family + "_daily", parse_dates=True, index_col="date")
    decisions = record(family)
    assert list(rows.name.unique()) == baselines + names
    assert list(daily)[: len(baselines)] == baselines and daily.index.equals(panel.CLOCK)
    assert not rows.duplicated(["name", "case"]).any() and len(rows) == 4 * (
        len(baselines) + len(names)
    )
    for _, g in rows.groupby("name"):
        assert set(g.case) == set(replay.SCENARIOS)
    assert list(decisions["checks"]) == names
    assert (
        [k for k, q in decisions["checks"].items() if not q["failed"]]
        == decisions["eligible"]
        == []
    )
    assert decisions["audit"]["max_weight_error"] < 1e-12
    for bounds in decisions["intervals"].values():
        assert [r["block"] for r in bounds] == [21, 63]
        assert all(r["samples"] == 5000 and r["family_size"] == count for r in bounds)
    smaller = read(family + "_stress")
    assert set(smaller.case) == set(study.transfer.EXTRA)
    for table in (rows, smaller):
        assert table.max_gross.max() <= 1 and table.min_cash.min() >= 0
        assert table.daily_error.max() < 1e-12 and (table.fills <= table.orders).all()
        parts = ["slv_bp", "gsg_bp", "country_bp", "original_bp"]
        if family == "energy":
            parts.extend(["uso_bp", "ung_bp"])
        np.testing.assert_allclose(table[parts].sum(axis=1), table.gain_bp, atol=1e-8, rtol=0)
    # The public return subset supports independent metric checks, never re-selection.
    with pytest.raises(ValueError, match="full resource family"):
        study.decision(rows, daily, events=family == "spot", energy=family == "energy")
    table = rows[rows.case == "standard"].set_index("name")
    rf = etf.cash_rates(daily.index)
    years = (daily.index[-1] - daily.index[0]).days / 365.25
    for k, r in daily.items():
        nav = (1 + r).cumprod()
        result = table.loc[k]
        assert abs(r.mean() / r.std() * np.sqrt(252) - result.zero_sharpe) < 1e-11
        assert abs((r - rf).mean() / (r - rf).std() * np.sqrt(252) - result.excess_sharpe) < 1e-11
        assert abs(nav.iloc[-1] ** (1 / years) - 1 - result.cagr) < 1e-11
        assert abs((1 - nav / nav.cummax().clip(lower=1)).max() - result.drawdown) < 1e-11


def test_identical_comparators_and_decisions():
    earlier = read("primary_daily", index_col="date")
    events = read("spot_daily", index_col="date")
    latest = read("energy_daily", index_col="date")
    for name in study.BASES:
        np.testing.assert_allclose(earlier[name], events[name], atol=1e-12, rtol=0)
        np.testing.assert_allclose(events[name], latest[name], atol=1e-12, rtol=0)
    np.testing.assert_array_equal(events.metal, earlier[follow.METAL])
    np.testing.assert_allclose(events[energy.EVENT], latest.event, atol=1e-12, rtol=0)
    assert record("spot")["checks"][energy.EVENT]["failed"] == ["retest_drawdown", "turnover"]
    for pair in record("energy")["paired"][energy.EVENT]:
        assert pair["parent_name"] == follow.METAL
        assert pair["parent"]["sharpe_gain"][0] < 0 < pair["parent"]["sharpe_gain"][1]


def test_no_spot_quotes_no_increment():
    missing = pd.DataFrame(np.nan, index=digital.CLOCK, columns=digital.COLUMNS)
    for h in (1, 7):
        for _, signal in spot.signals(missing, h):
            assert signal.index.equals(panel.CLOCK) and not signal.any()
    doc = record("spot")
    assert doc["observations"]["complete_days"] == 3029
    assert doc["audit"]["usable_dates"] == {"1": 1922, "7": 1894}
    assert doc["observations"]["independently_checked_cells"] == 12848


def test_physical_energy_lots_and_limits():
    p = etf.read_prices().loc[panel.HISTORY, etf.TRADED].join(countries.countries()[0])
    p = p.join(panel.resources()[0]).join(oil.read()[0])
    assert list(p) == oil.ALL
    prepared = book.prepare(p, {})
    reverse = oil.multiples(panel.CLOCK)
    for symbol, j, split, pre, post in [
        ("USO", 0, "2020-04-29", 16, 2),
        ("UNG", 1, "2018-01-05", 16, 4),
        ("UNG", 1, "2024-01-24", 4, 1),
    ]:
        day = panel.CLOCK.get_loc(split)
        idx = oil.ALL.index(symbol)
        for i, expected in ((day - 1, pre), (day, post)):
            adjusted = int(prepared[3][i, idx])
            ratio = int(reverse[i, j])
            assert adjusted * ratio == expected
            prev = Decimal(str(p[symbol].loc[: panel.CLOCK[i]].iloc[-2]))
            physical = int(prev * 103 / ratio) / 100
            assert abs(prepared[4][i, idx] / ratio - physical) < 1e-12
    with pytest.raises(ValueError):
        book.prepare(p.drop(index=panel.CLOCK[12]), {})


def test_timing_checks_are_only_explanatory():
    saved = read("timing")
    expected = {"metal", "metal_current"} | {f"metal_lag{k}" for k in timing.LAGS}
    assert set(saved.name) == expected and not expected.intersection(spot.NAMES)
    assert len(saved) == 24 and not saved.duplicated(["name", "case"]).any()
    assert saved.daily_error.max() < 1e-12
    earlier = read("spot_grid")
    for name, key in (("metal", "metal"), ("metal_current", energy.EVENT)):
        actual = saved[saved.name == name].drop(columns="name").reset_index(drop=True)
        previous = earlier[earlier.name == key].drop(columns="name").reset_index(drop=True)
        pd.testing.assert_frame_equal(actual, previous, check_exact=True)
