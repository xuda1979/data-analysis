"""Auction research tests use real historical ETF bars and derived evidence."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts.ridge_auction import audit, independent, screen, support
from scripts.ridge_review import replay

RESULTS = Path(__file__).resolve().parents[2] / "results"


def read(tag):
    return json.loads((RESULTS / f"AUCTION_{tag}.json").read_text())


def daily():
    return pd.read_csv(
        RESULTS / "AUCTION_development.csv",
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    )


def table():
    return pd.read_csv(RESULTS / "AUCTION_search.csv", float_precision="round_trip")


@pytest.fixture(scope="module")
def archive():
    # Exercise signal operations only. The full ledgers require private actions.
    prices = etf.read_prices()
    w = etf.signals(prices, baseline=True)
    ix = prices.index[-1200:]
    raw = {
        k: pd.read_csv(etf.ETF_DIR / (k + ".csv"), index_col=0, parse_dates=True).loc[ix]
        for k in ("SMH", "XLV", "XLP")
    }
    bars = [
        pd.DataFrame({k: v[f] for k, v in raw.items()}) for f in ("open", "high", "low", "close")
    ]
    np.testing.assert_array_equal(bars[-1], prices.loc[ix, list(raw)])
    return prices.loc[ix], w.loc[ix], bars


@pytest.mark.parametrize("group", screen.GROUPS)
def test_signal_evidence_and_truncation(archive, group):
    p, w, bars = archive
    full = dict(screen.proposals(group, p, w, bars))
    early = dict(
        screen.proposals(group, p.iloc[:-123], w.iloc[:-123], [x.iloc[:-123] for x in bars])
    )
    assert len(full) == 8
    for name, target in full.items():
        compare = independent.apply(p, w, bars, name)
        ix = p.index[-600:]
        independent.check(target.loc[ix], compare.loc[ix])
        pd.testing.assert_frame_equal(target.iloc[:-123], early[name], check_exact=True)
        assert target.loc[ix].min().min() >= 0
        assert target.loc[ix].sum(axis=1).max() <= 0.95 + 1e-12


def test_separation_and_rejection(archive):
    p, w, bars = archive
    s = support.separation(bars, 63)
    for k in ("XLV", "SMH", "XLP"):
        f = []
        for i in range(len(p) - 5, len(p)):
            lo = bars[2][k].iloc[i]
            hi = bars[1][k].iloc[i]
            f.append(
                sum(
                    int(bars[1][k].iloc[j] < lo) - int(bars[2][k].iloc[j] > hi)
                    for j in range(i - 63, i)
                )
                / 63
            )
        assert abs(s[k].iat[-1] - np.mean(f)) < 1e-13
    corrupt = w.copy()
    corrupt.iloc[-1, 0] += 0.01
    with pytest.raises(AssertionError):
        independent.check(w, corrupt)


def test_locked_controls_and_original_checkpoint():
    replay.check_code()
    data = daily()
    assert data.index.equals(screen.CLOCK)
    existing = pd.read_csv(
        RESULTS / "RESPONSE_development.csv",
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    )
    pd.testing.assert_frame_equal(
        data[["reference", "response"]], existing[["reference", "response"]], check_exact=True
    )
    assert data.index.max() == pd.Timestamp("2026-12-24")
    assert json.loads(replay.START.read_text())["sessions"] == 0


def test_no_incomplete_or_mixed_panel():
    # Only a subset of daily paths is published. Never accept that subset for ranking.
    with pytest.raises(ValueError, match="all proposals"):
        screen.rank(table(), daily(), count=90)
    with pytest.raises(ValueError, match="eight rules"):
        screen.leader(table().iloc[:31])


def test_all_cases_and_decisions():
    tab = table()
    assert len(tab) == 368 and tab.name.nunique() == 92
    assert not tab.duplicated(["name", "case"]).any()
    first, all_trials = read("initial"), read("selection")
    assert not first["eligible"] and not all_trials["eligible"]
    assert len(first["checks"]) == 66 and len(all_trials["checks"]) == 90
    assert first["diagnostic"] == audit.FOCUS[0]
    assert all_trials["diagnostic"] == audit.FOCUS[1]
    for group in screen.GROUPS:
        key = screen.leader(tab[tab.name.str.startswith(group + "_")])
        assert key == first["leaders"][group] == all_trials["leaders"][group]
    base = tab[tab.name == "response"].set_index("case")
    standard = 0
    for name, record in all_trials["checks"].items():
        r = tab[tab.name == name].set_index("case").loc[base.index]
        win = (
            (r.cagr > base.cagr)
            & (r.drawdown < base.drawdown)
            & (r.excess_sharpe > base.excess_sharpe)
        )
        standard += int(win.at["standard"])
        assert not win.all()
        assert set(record["failed"]) & {"excess_sharpe", "drawdown", "cagr"}
        assert r.excess_sharpe.min() == pytest.approx(record["worst_excess_sharpe"], abs=1e-12)
    assert standard == 17
    assert tab.excess_sharpe.max() < 2 and tab.zero_sharpe.max() < 2


def test_matched_daily_metrics_and_audits():
    net = daily()
    tab = table()
    details = read("audit")
    assert len(details["signal_errors"]) == 90
    assert max(details["signal_errors"].values()) < 1e-11
    for key in net:
        c = net[key]
        nav = (1 + c).cumprod()
        rec = tab[(tab.name == key) & (tab.case == "standard")].iloc[0]
        assert rec.cagr == pytest.approx(
            nav.iloc[-1] ** (365.25 / (c.index[-1] - c.index[0]).days) - 1, abs=1e-12
        )
        assert rec.drawdown == pytest.approx(
            1 - (nav / nav.cummax().clip(lower=1)).min(), abs=1e-12
        )
        assert rec.excess_sharpe == pytest.approx(
            etf.sharpe(c - etf.cash_rates(c.index)), abs=1e-12
        )
        assert rec.zero_sharpe == pytest.approx(etf.sharpe(c), abs=1e-12)
    for key in audit.FOCUS:
        for case in screen.replay.SCENARIOS:
            entry = details["books"][key][case]
            assert entry["sessions"] == 2509 and 0 < entry["fills"] <= entry["orders"]
            assert entry["max_abs_return_error"] < 1e-12
            assert entry["min_cash"] >= -1e-6 and entry["max_gross"] <= 1 + 1e-12
    for r in details["peak_intervals"]:
        assert r["family_size"] == 90 and r["samples"] == 5000
        a, b = r["simultaneous_sharpe_gain_vs_response"]
        assert a < 0 < b
