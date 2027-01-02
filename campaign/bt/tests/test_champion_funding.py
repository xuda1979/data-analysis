"""Regression checks for the three development studies using derived data only."""

import json

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts.ridge import replay
from scripts.ridge_funding import joint, paths, rule, study
from scripts.ridge_resources import panel
from scripts.ridge_resources.study import RESULTS


def load(key, **kw):
    return pd.read_csv(RESULTS / ("FUNDING_" + key + ".csv"), float_precision="round_trip", **kw)


def report(key):
    return json.loads((RESULTS / ("FUNDING_" + key + ".json")).read_text())


@pytest.mark.parametrize(
    "group,names,count",
    [("first", rule.NAMES, 37), ("paths", paths.NAMES, 63), ("joint", joint.NAMES, 97)],
)
def test_decisions_and_reconciliation(group, names, count):
    grid = load(group + "_grid")
    daily = load(group + "_daily", parse_dates=True, index_col="date")
    stress = load(group + "_stress")
    attrib = load(group + "_attribution")
    doc = report(group + "_decision")
    audit = doc["audit"]
    assert list(grid.name.unique()) == rule.BASES + names
    assert audit["proposals"] == len(names) and audit["decisions_per_rule"] == 2430
    assert audit["max_abs_error"] < 1e-12
    if group != "first":
        assert audit["unavailable_tail"] == 44
        assert audit["paired_refits"] == (276 if group == "paths" else 184)
        for key in ("max_feature_error", "max_label_error", "max_score_error"):
            assert audit[key] < 1e-12
    assert list(doc["checks"]) == names and doc["eligible"] == []
    assert all(r["failed"] for r in doc["checks"].values())
    for table, who, settings in [
        (grid, rule.BASES + names, replay.SCENARIOS),
        (stress, list(daily), study.transfer.EXTRA),
    ]:
        assert len(table) == len(who) * len(settings)
        assert not table.duplicated(["name", "case"]).any()
        assert set(table.name) == set(who) and set(table.case) == set(settings)
        assert table.min_cash.min() >= 0 and table.max_gross.max() <= 1
        assert table.daily_error.max() < 1e-12
        assert (table.fills <= table.orders).all()
    assert daily.index.equals(panel.CLOCK)
    study.validate(daily, grid)
    with pytest.raises(ValueError, match="complete matched"):
        study.screen(grid, daily, names)
    rows = grid.set_index(["name", "case"])
    for row in attrib.itertuples():
        gain = rows.at[(row.name, row.case), "cagr"] - rows.at[(row.comparison, row.case), "cagr"]
        assert abs(10000 * gain - row.total) < 1e-8
    np.testing.assert_allclose(attrib[panel.ASSETS].sum(axis=1), attrib.total, atol=1e-9, rtol=0)
    rf = etf.cash_rates(daily.index)
    for name, r in daily.items():
        w = (1 + r).cumprod()
        ref = rows.loc[(name, "standard")]
        elapsed = (r.index[-1] - r.index[0]).days
        assert abs(w.iloc[-1] ** (365.25 / elapsed) - 1 - ref.cagr) < 1e-11
        assert abs((1 - w / w.cummax().clip(lower=1)).max() - ref.drawdown) < 1e-11
        for sample, sr in [(r, ref.zero_sharpe), (r - rf, ref.excess_sharpe)]:
            assert abs(np.sqrt(252) * sample.mean() / sample.std() - sr) < 1e-11
    for key, intervals in doc["intervals"].items():
        assert key in daily
        assert [r["block"] for r in intervals] == [21, 63]
        assert all(r["family_size"] == count and r["samples"] == 5000 for r in intervals)


def test_joint_dates_and_earliest_ties():
    # Arithmetic test of extrema indices only. The zero-weight column is a date tag.
    moves = np.array([[[0.0, 1.0, 1.0, -1.0, 1.0, -1.0], [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]]])
    mix = np.array([[1.0, 0.0]])
    np.testing.assert_array_equal(joint.leg(moves, mix), [[-2.0, 2.0]])
    np.testing.assert_array_equal(joint.leg(moves, mix * 0), [[0.0, 0.0]])


def test_exhaustive_selection_and_uncertainty():
    report_all = report("review")
    assert len(set(rule.NAMES + paths.NAMES + joint.NAMES)) == 94
    trials = pd.concat([load(g + "_grid") for g in ("first", "paths", "joint")])
    standard = trials[trials.case == "standard"]
    assert (
        standard.loc[standard.excess_sharpe.eq(standard.excess_sharpe.max()), "name"].iloc[0]
        == report_all["leader"]
        == joint.PREVIOUS
    )
    assert standard.zero_sharpe.max() < 2 and standard.excess_sharpe.max() < 2
    for entry in report_all["intervals"]:
        assert entry["family_size"] == 97
        lo, hi = entry["simultaneous_gain"]
        assert lo < 0 < hi
    assert set(report("paths_decision")["checks"][joint.PREVIOUS]["failed"]) == {
        "retest_drawdown",
        "turnover",
    }
