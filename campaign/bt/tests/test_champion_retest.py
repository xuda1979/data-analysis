"""Regression checks against frozen observations, including terminal reporting."""

import json

import numpy as np
import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts.ridge.screen import AUX, BARS_SHA
from scripts.ridge_retest import audit, bars, engine, independent, replay, rule, study


def read(tag):
    return json.loads((study.RESULTS / f"RETEST_{tag}.json").read_text())


def daily(tag="RETEST"):
    return pd.read_csv(
        study.RESULTS / (tag + "_development.csv"),
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    )


@pytest.fixture(scope="module")
def archive():
    p = etf.read_prices()
    w = etf.signals(p, baseline=True)
    ix = p.index[-820:]
    raw = {
        s: pd.read_csv(etf.ETF_DIR / f"{s}.csv", index_col=0, parse_dates=True).loc[ix] for s in AUX
    }
    ohlc = [pd.DataFrame({s: raw[s][k] for s in AUX}) for k in bars.FIELDS]
    return p.loc[ix], w.loc[ix], ohlc


def test_lock_and_clock():
    replay.check_code()
    doc = read("start")
    assert doc["observations"] == doc["sessions"] == 0
    assert doc["status"] == "pending" and doc["session_sha256"] == BARS_SHA
    assert doc["through"] == "2026-12-24" and replay.completed(doc["as_of"]).equals(replay.ALL[:1])
    assert (
        replay.calendar_hash() == "a88783f53ff8831d3e95194e95a21c5eafb9f1378538662c8cca7c303b7c755c"
    )
    assert replay.ALL[:252].equals(replay.inputs.CALENDAR)
    assert replay.ALL[:253].equals(replay.legacy.ALL)
    assert len(engine.CLOCK) == 252
    assert [replay.status(k) for k in (1, 2, 3, 4, 254, 255)] == ["warmup"] * 3 + [
        "provisional"
    ] * 2 + ["complete"]
    with pytest.raises(ValueError):
        replay.completed("2026-12-31")
    for n, t in [
        (1, "2026-12-28T21:00Z"),
        (4, "2026-12-31T21:00Z"),
        (252, "2027-12-28T21:00Z"),
        (253, "2027-12-29T21:00Z"),
        (254, "2027-12-30T21:00Z"),
        (255, "2027-12-31T21:00Z"),
    ]:
        assert replay.completed(t).equals(replay.ALL[:n])
        assert len(replay.completed(pd.Timestamp(t) - pd.Timedelta(seconds=1))) == n - 1
    assert replay.completed("2027-11-26T17:59:59Z")[-1] == pd.Timestamp("2027-11-24")
    assert replay.completed("2027-11-26T18:00Z")[-1] == pd.Timestamp("2027-11-26")


def test_checkpoint_chain(tmp_path):
    stamp = "2026-12-30T21:01Z"
    args = (stamp, replay.ALL[:3], None, None, None)
    assert replay.check_prior(replay.START, *args) is None
    path = tmp_path / "checkpoint.json"
    path.write_text(replay.START.read_text() + "\n")
    with pytest.raises(ValueError, match="original pending"):
        replay.check_prior(path, *args)
    doc = read("start")
    doc["calendar_sha256"] = "wrong"
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="Invalid prior"):
        replay.check_prior(path, *args)
    with pytest.raises(ValueError, match="Invalid prior"):
        replay.check_prior(replay.START, doc["as_of"], *args[1:])


@pytest.mark.parametrize("anchor", ["open", "close"])
@pytest.mark.parametrize("length", [42, 126])
def test_matured_excursions(archive, anchor, length):
    p, w, ohlc = archive
    edge = rule.pressure(ohlc, anchor, length)
    assert edge.first_valid_index() == p.index[26 + length]
    earlier = rule.pressure([b.iloc[:-73] for b in ohlc], anchor, length)
    pd.testing.assert_series_equal(earlier, edge.iloc[:-73], check_exact=True)
    for mode in rule.MODES:
        target = rule.overlay(w, edge, mode).iloc[-500:]
        other = independent.recompute(ohlc, w, f"base_{anchor}_{length}_{mode}").iloc[-500:]
        np.testing.assert_allclose(target, other, atol=1e-12, rtol=0)
        assert target.min().min() >= 0 and target.sum(axis=1).max() <= 0.95 + 1e-12
        if mode == "rotation":
            np.testing.assert_allclose(
                target.sum(axis=1), w.iloc[-500:].sum(axis=1), atol=1e-14, rtol=0
            )
            pd.testing.assert_frame_equal(target.iloc[:, 2:], w.iloc[-500:, 2:], check_exact=True)


def test_ohlc_evidence(archive, monkeypatch, tmp_path):
    p, _, ohlc = archive
    ix = p.index[-4:]
    monkeypatch.setattr(bars, "DATES", ix)
    actual = pd.DataFrame(
        {f"{s}_{f}": b.loc[ix, s] for s in AUX for f, b in zip(bars.FIELDS, ohlc, strict=True)}
    )
    a, b = [tmp_path / name for name in bars.FILES]
    actual.to_csv(a, index_label="date", float_format="%.5f")
    original = a.read_bytes()
    assert bars._read(a, ix[-1]).shape == (4, 3, 4)
    # Exercise validation only, with an invalid alias and actual missing rows.
    b.symlink_to(a)
    with pytest.raises(ValueError, match="Separate evidence"):
        bars._pair(tmp_path, ix[-1])
    b.unlink()
    with pytest.raises(ValueError, match="after cutoff"):
        bars._read(a, ix[-2])
    a.write_bytes(original.replace(b"\n", b"\r\n"))
    with pytest.raises(ValueError, match="LF"):
        bars._read(a, ix[-1])
    actual.drop(ix[1]).to_csv(a, index_label="date", float_format="%.5f")
    with pytest.raises(ValueError, match="session"):
        bars._read(a, ix[-1])
    actual.iloc[:-1].to_csv(b, index_label="date", float_format="%.5f")
    a.write_bytes(original)
    with pytest.raises(ValueError, match="discrepancy"):
        bars._pair(tmp_path, ix[-1])


def test_public_decision():
    decision = read("selection")
    checks = decision["checks"]
    assert len(checks) == 32
    assert [k for k, v in checks.items() if not v["failed"]] == decision["eligible"] == [audit.PICK]
    assert decision["highest_standard"] == audit.PEAK
    assert set(checks[audit.PEAK]["failed"]) == {"drawdown", "deletion"}
    assert checks[audit.PICK]["minimum_relative_wealth"] > 0
    table = pd.read_csv(study.RESULTS / "RETEST_search.csv", float_precision="round_trip")
    data = daily()
    pd.testing.assert_frame_equal(
        data[list(study.CONTROLS)], daily("AUCTION")[list(study.CONTROLS)], check_exact=True
    )
    assert data.index.equals(study.screen.CLOCK)
    with pytest.raises(ValueError, match="all 32"):
        study.rank(table, data)
    df = table.set_index(["name", "case"])
    assert df.shape[0] == 140 and df.index.is_unique
    a, b = df.loc[audit.PICK], df.loc["response"]
    assert (a.cagr > b.cagr).all() and (a.drawdown < b.drawdown).all()
    assert (a.excess_sharpe > b.excess_sharpe).all()
    assert a.at["standard", "turnover_252"] < b.at["standard", "turnover_252"]
    assert a.at["standard", "excess_sharpe"] < 2
    risk = decision["intervals"][audit.PICK]
    for study_name, n in [("current", 32), ("combined", 122)]:
        assert [v["block"] for v in risk[study_name]] == [21, 63]
        for v in risk[study_name]:
            assert v["family_size"] == n and v["samples"] == 5000
            lo, hi = v["simultaneous_sharpe_gain_vs_response"]
            assert lo < 0 < hi
    audited = read("audit")
    assert max(audited["signal_errors"].values()) < 1e-11
    for case, row in a.iterrows():
        info = audited["books"][audit.PICK][case]
        assert (
            info["max_abs_return_error"] < 1e-12
            and info["min_cash"] >= 0
            and info["max_gross"] <= 1
        )
        for k in ("cagr", "drawdown", "zero_sharpe", "excess_sharpe", "costs"):
            assert row[k] == info[k]


def test_three_book_terminal_report(monkeypatch):
    net = (
        daily()[["reference", "response", audit.PICK]]
        .rename(columns={audit.PICK: "retest"})
        .iloc[:252]
    )
    monkeypatch.setattr(engine, "CLOCK", net.index)
    with pytest.raises(ValueError, match="complete"):
        engine.uncertainty(net.iloc[:-1], None)
    result = engine.uncertainty(net, None)
    assert [r["block"] for r in result] == [21, 63]
    for r in result:
        assert "response" in r and "reference" in r and "family_size" not in r
