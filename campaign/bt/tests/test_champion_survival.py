"""Audit mechanics on actual repository closes. No private inputs or portfolio selection."""

import json
from datetime import date
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts.ridge_resources import digital, panel
from scripts.ridge_survival import audit, episodes, exact, hourly, rule, shocks, study


@pytest.fixture(scope="module")
def closes():
    return (
        pd.concat(
            [
                pd.read_csv(
                    etf.ETF_DIR / f"{symbol}.csv",
                    usecols=["date", "close"],
                    dtype={"close": str},
                    index_col="date",
                ).close.rename(symbol)
                for symbol in exact.SYMBOLS
            ],
            axis=1,
        )
        .sort_index()
        .loc["2017":"2026-08-28"]
    )


def window(closes, start, symbol, weights, lag=1, band=False):
    # Short windows without ex-dates for the held fund. Use the archived
    # previous close, and let the ledger override a requested final purchase.
    i = closes.index.get_loc(start)
    n = len(weights)
    marks = []
    for day, row in closes.iloc[i - 1 : i + n].iterrows():
        values = [int(Decimal(x) * 10**7) for x in row]
        if day < "2023-05-05":
            values[0] *= 2
        marks.append(values)
    dates = list(map(date.fromisoformat, closes.index[i : i + n]))
    j = exact.SYMBOLS.index(symbol)
    zeros = [(0, 1)] * len(exact.SYMBOLS)
    goals = [zeros.copy() for _ in range(n + 3)]
    for t, w in enumerate(weights):
        goals[t + 2][j] = w.as_integer_ratio()
    return exact._account((dates, marks, [[] for _ in dates], 0), goals, band, 7, lag)


def test_exact_limit_does_not_fill(closes):
    j = exact.SYMBOLS.index("SLV")
    day = "2018-01-24"
    prior = Decimal(closes.SLV.shift().loc[day])
    close = Decimal(closes.SLV.loc[day])
    assert int(prior * 103) == close * 100
    path, orders, fills, limits, summary = window(closes, day, "SLV", [0.5, 0.5])
    assert limits[0, j] == close * 10**7
    assert orders[0, j] == int(50000 / prior)
    assert summary["at_limit_rejected"] == 1 and not fills.any()
    assert path[:, 0].tolist() == [0.0, 0.0] and summary["terminal_equity"] == 100000


def test_split_and_terminal_sale(closes):
    path, orders, fills, _, s = window(closes, "2023-05-04", "SMH", [0.5, 0.5], band=True)
    first, second = (
        Decimal(closes.at["2023-05-04", "SMH"]) * 2,
        Decimal(closes.at["2023-05-05", "SMH"]),
    )
    q = int(50000 / (Decimal(closes.at["2023-05-03", "SMH"]) * 2))
    assert orders[:, 0].tolist() == fills[:, 0].tolist() == [q, -2 * q]
    proceeds = 2 * q * second * Decimal("0.9993")
    remaining = 100000 - q * first * Decimal("1.0007")
    assert s["final_unsettled"] == float(proceeds)
    assert path[-1, 3] == float(remaining) and path[-1, 4] == 0
    assert s["terminal_equity"] == float(remaining + proceeds)


@pytest.mark.parametrize(
    ("first", "wait"),
    [
        ("2017-08-31", 4),
        ("2017-09-01", 3),
        ("2024-05-23", 3),
        ("2024-05-24", 2),
    ],
)
def test_proceeds_blocked_until_registered_session(closes, first, wait):
    # Sell on the first session after entry, then submit no intervening buys.
    path, orders, fills, _, s = window(closes, first, "UUP", [0.5] + [0] * (wait + 2))
    j = exact.SYMBOLS.index("UUP")
    assert fills[0, j] > 0 and fills[1, j] == -fills[0, j]
    assert (orders == fills).all() and not orders[2:].any()
    assert (path[: wait + 1, 3] == path[0, 3]).all()
    assert path[wait + 1, 3] > path[0, 3]
    assert path[-1, 3] == s["terminal_equity"] and s["final_unsettled"] == 0


def test_lag_and_rebalance_threshold(closes):
    args = (closes, "2023-05-08", "SMH", [0.02, 0.5, 0.5, 0.0])
    _, sent, _, _, _ = window(*args, lag=2)
    _, filtered, _, _, _ = window(*args, lag=2, band=True)
    assert sent[0, 0] == 0 and sent[1, 0] > 0
    assert not filtered[:2].any() and filtered[2, 0] > 0


def test_sample_window_and_adjacent_batches():
    # Row IDs as payloads, not price data. Exclude the hour boundary, stale
    # values and a more recent row without volume. Cross midnight at year end.
    end = pd.date_range("2024-01-01", periods=4, freq="h")
    minutes = end.to_numpy("datetime64[m]").astype(np.int64)
    stamps = minutes[0] + np.array([-16, -15, -1, 0, 44, 105, 106, 118, 119, 120, 180])
    row = np.arange(len(stamps))
    active = (row != 2) & (row != 8)
    first = np.full((4, 2), np.nan)
    second = first.copy()
    for s in (slice(None, 6), slice(6, None)):
        hourly._sample(stamps[s], row[s], active[s], minutes, first)
    hourly._group(stamps, row, active, end, second)
    np.testing.assert_array_equal(first, second)
    np.testing.assert_array_equal(first[:, 1], [1, np.nan, 7, np.nan])
    np.testing.assert_array_equal(first[:, 0] - minutes, [-15, np.nan, -2, np.nan])


def test_no_event_from_absent_or_misaligned_marks():
    blank = pd.DataFrame(index=hourly.CLOCK[:96], columns=digital.COLUMNS, dtype=float)
    scores, meta = shocks.signals(blank)
    assert meta["eligible_days"] == meta["valid_hours"] == 0
    assert len(scores) == 4 and all(v.eq(0).all() for v in scores.values())
    for incomplete in (blank.iloc[1:], blank.iloc[:, 1:], blank.iloc[:0]):
        with pytest.raises(ValueError):
            shocks.signals(incomplete)


def saved(name):
    return study.RESULTS / ("SURVIVAL_" + name)


def test_no_lookahead_or_policy_in_fixed_market_baselines():
    doc = json.loads(saved("chronology.json").read_text())
    assert doc["targets_per_prefix"] == 42 and len(doc["prefixes"]) == 9
    assert doc["full_rebuild_max_error"] <= 1e-12
    assert max(x["max_target_error"] for x in doc["prefixes"].values()) <= 1e-12
    assert (
        doc["changed_baseline_cells"]["policy"]
        == doc["reduced_columns_changed_when_swapping_strategy"]
    )
    assert (
        doc["changed_baseline_cells"]["equal"] == doc["changed_baseline_cells"]["world"] == [0] * 7
    )
    assert len(doc["intraday_targets_checked"]) == 8
    assert set(doc["intraday_targets_checked"].values()) == {24}
    assert set(doc["replicated_standard_paths"]) == set(rule.REPEAT.values())
    maturity = doc["maturity"]
    assert maturity["refits"] == len(maturity["cutoffs"]) == 92
    assert maturity["max_abs_error"] <= 1e-12
    for day, r in maturity["cutoffs"].items():
        i = panel.CLOCK.get_loc(day)
        assert (i - 504) % 21 == 0 and i >= 504
        assert panel.CLOCK.get_loc(r["last_exit"]) == i - 1
        assert panel.CLOCK.get_loc(r["last_origin"]) == i - 45
        assert panel.CLOCK.get_loc(r["first_origin"]) == max(126, i - 44 - 1008)


@pytest.mark.parametrize(
    ("stage", "names", "count"), [("core", rule.NAMES, 131), ("intraday", shocks.NAMES, 155)]
)
def test_complete_development_artifacts(stage, names, count):
    doc = json.loads(saved(stage + "_decision.json").read_text())
    assert not doc["eligible"] and set(doc["checks"]) == set(names)
    assert all(v["failed"] for v in doc["checks"].values())
    q = doc["audit"] if stage == "core" else doc["audit"]["signal"]
    assert q["proposals"] == (36 if stage == "core" else 24) and q["decisions_per_rule"] == 2430
    assert q["max_abs_error"] < 1e-12
    grid = pd.read_csv(saved(stage + "_grid.csv"), float_precision="round_trip")
    assert grid.min_cash.min() >= 0 and grid.max_gross.max() <= 1
    assert grid.daily_error.max() < 1e-12
    standard = grid.loc[grid.case == "standard"].set_index("name")
    assert doc["highest_standard"] == standard.loc[names].excess_sharpe.idxmax()
    assert (standard.loc[names, ["excess_sharpe", "zero_sharpe"]] < 2).all().all()
    worst = grid.pivot(index="name", columns="case", values="excess_sharpe")
    assert worst.loc[names].min(axis=1).idxmax() == doc["highest_minimum"]
    risk = grid.pivot(index="name", columns="case", values="drawdown")
    assert not risk.loc[names].lt(risk.loc["retest"], axis=1).all(axis=1).any()
    stress = pd.read_csv(saved(stage + "_stress.csv"))
    assert not stress.duplicated(["name", "case"]).any()
    assert stress.min_cash.min() >= 0 and stress.max_gross.max() <= 1
    assert stress.daily_error.max() < 1e-12
    assert set(stress.case) == {"small", "large", "triple", "lag3", "extreme"}
    daily = pd.read_csv(
        saved(stage + "_daily.csv"), index_col=0, parse_dates=True, float_precision="round_trip"
    )
    assert daily.index.equals(panel.CLOCK)
    assert not daily.isna().any().any() and daily.min().min() > -1
    rates = exact._rates(list(daily.index.date))
    for key in daily:
        r = daily[key].to_numpy()
        net = np.r_[1, np.cumprod(1 + r)]
        risk = (1 - net / np.maximum.accumulate(net)).max()
        excess = r - rates
        assert risk == pytest.approx(standard.at[key, "drawdown"], abs=1e-12)
        assert 252**0.5 * excess.mean() / excess.std(ddof=1) == pytest.approx(
            standard.at[key, "excess_sharpe"], abs=1e-12
        )
    attr = pd.read_csv(saved(stage + "_attribution.csv"))
    assert len(stress) == len(daily.columns) * 5 and set(stress.name) == set(daily.columns)
    values = grid.set_index(["name", "case"]).cagr
    for row in attr.itertuples():
        growth = values.at[(row.name, row.case)] - values.at[(row.comparison, row.case)]
        assert row.total == pytest.approx(10000 * growth, abs=1e-8)
    np.testing.assert_allclose(attr.total, attr[exact.SYMBOLS].sum(axis=1), rtol=0, atol=1e-8)
    for key, rows in doc["intervals"].items():
        assert key in daily and [r["block"] for r in rows] == [21, 63]
        assert all(r["samples"] == 5000 and r["family_size"] == count for r in rows)


def test_third_ledger_flags_corrupted_summary():
    report = json.loads(saved("exact.json").read_text())
    files = saved("core_grid.csv"), saved("intraday_grid.csv")
    audit.reconcile(report, *files)
    record = report["books"]["event_raw_reversal_3_growth"]["standard"]
    assert record["changed_submissions"] == record["changed_fills"] == 0
    assert record["exact"]["at_limit_rejected"] == 1
    record["exact"]["fills"] -= 1
    with pytest.raises(AssertionError):
        audit.reconcile(report, *files)


def test_timing_control_cannot_be_selected():
    d = json.loads(saved("intraday_decision.json").read_text())
    assert d["audit"]["hours"] == len(hourly.CLOCK)
    assert d["audit"]["independently_checked_cells"] == len(hourly.CLOCK) * 4
    assert d["coverage"]["eligible_us_days"] == 1872
    assert d["coverage"]["possible_us_days"] == 2209
    assert not any("lag" in k for k in d["checks"])
    t = pd.read_csv(saved("intraday_timing.csv")).set_index(["name", "case"])
    u = pd.read_csv(saved("intraday_grid.csv")).set_index(["name", "case"])
    pd.testing.assert_frame_equal(
        t.loc["event_lag0"], u.loc[d["highest_standard"]], atol=1e-10, rtol=0
    )
    assert set(t.index.levels[0]) == {
        "event",
        "event_parent",
        "event_lag0",
        "event_lag5",
        "event_lag21",
        "event_lag63",
        "event_lag126",
    }


def test_drawdown_episodes_and_each_calendar_year():
    report = json.loads(saved("episodes.json").read_text())
    assert episodes.compare() == report
    for key, data in report.items():
        base = saved("exact.json")
        summary = json.loads(base.read_text())["books"][key]["standard"]["exact"]
        assert data["drawdown"] == pytest.approx(summary["drawdown"], abs=1e-12)
        if key == episodes.PARENT:
            continue
        assert sum(item["sessions"] for item in data["vs_previous"].values()) == 2427
        for item in data["vs_previous"].values():
            assert (1 + item["relative_wealth_return"]) * (
                1 + item["relative_return_excluding_year"]
            ) == pytest.approx(1 + data["relative_wealth_return"], abs=1e-12)
