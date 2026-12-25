"""Regression checks for ITER61's claimed Sharpe and data integrity."""
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

from scripts import champion_audit as audit
from scripts import rawew13v2_build as b
from agents.B2_highfreq.gates import vol_target as size_b2
from agents.loop_team.HUNT_BASIS2.scratch.lib import vol_target as size_basis


@pytest.mark.parametrize("fn", [size_b2, size_basis])
def test_common_sizing_excludes_return_being_scaled(fn):
    r = pd.Series([0.01, -0.02, 0.03, 0.04, -0.05])
    before = fn(r, min_days=3)[1]
    r.iloc[3] = -0.80
    after = fn(r, min_days=3)[1]
    assert before.iloc[:3].isna().all()
    assert before.iloc[3] == after.iloc[3]
    assert before.iloc[4] != after.iloc[4]


def test_check_both_axes_before_floating_point_comparison():
    saved = pd.Series([0.0, 0.02, -0.04], index=["a", "b", "c"])
    for wrong in (saved.iloc[:-1], saved.iloc[::-1], saved.rename(index={"a": "b"}),
                  pd.concat([saved, saved]), saved.replace(0, np.nan),
                  saved.replace(0, np.inf), saved + 1e-10):
        with pytest.raises(ValueError):
            b.check_series(saved, wrong, "test")
        with pytest.raises(ValueError):
            b.check_series(wrong, saved, "test")


@pytest.mark.parametrize("options", [
    ["--emit", "--ng-cap", "none"], ["--emit-candidate", b.CHAMPION[:-10]],
    ["--emit-candidate", b.WEIGHTS[:-12]], ["--emit-candidate", "../x"],
    ["--verify", "--gear", "nan"], ["--verify", "--emit"], ["--verify", "--gear", "1.6"],
])
def test_cli_refuses_unsafe_output(tmp_path, monkeypatch, options):
    monkeypatch.setattr(b, "ROOT", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["builder", *options])
    (tmp_path / "campaign/results").mkdir(parents=True)
    with pytest.raises(SystemExit) as exc:
        b.main()
    assert exc.value.code == 2
    assert not list(tmp_path.rglob("*.csv"))


def test_cli_fails_on_missing_and_tampered_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "ROOT", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["builder", "--verify"])
    directory = tmp_path / "campaign/results"
    directory.mkdir(parents=True)
    with pytest.raises(SystemExit, match="Verification failed"):
        b.main()
    (directory / b.CHAMPION).write_text(",ret\n2008-03-31,0\n")
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        b.main()


def test_no_lookahead_before_first_walk_forward_fit():
    idx = pd.bdate_range("2010-01-04", periods=800)
    df = pd.DataFrame(np.random.default_rng(9).normal(0.001, 0.01, (len(idx), len(b.NAMES))),
                      index=idx, columns=b.NAMES)
    frame = b.wf_relw_frame(df)
    df.iloc[600:, 0] += 0.02
    alt = b.wf_relw_frame(df)
    pd.testing.assert_frame_equal(frame.iloc[:600], alt.iloc[:600], check_exact=True)
    np.testing.assert_allclose(frame.iloc[0], 1 / len(b.NAMES))


def test_independent_ledger_compounds_capital_and_stops_on_ruin():
    panel = pd.DataFrame({"a": [0.5, -0.25], "b": [0., 0.]}, index=pd.bdate_range("2020", periods=2))
    weights = pd.Series([0.5, 0.5], index=panel.columns)
    ret, allocation = audit.ledger(panel, weights, risky=["a"])
    assert allocation.iloc[1, 0] == pytest.approx(0.60)
    assert (1 + ret).prod() == pytest.approx((1 - 0.00032) * (0.5 * 1.5 * 0.75 + 0.5))
    panel.iloc[1, 0] = -1.12
    with pytest.raises(ValueError, match="exhausted"):
        audit.ledger(panel, weights)
    panel.iloc[1, 0] = np.nan
    with pytest.raises(ValueError):
        audit.ledger(panel, weights)


def test_drawdown_includes_initial_capital():
    r = pd.Series([-0.25, 0.1, 0.12], index=pd.to_datetime(["2020-01-02", "2020-02-03", "2020-03-02"]))
    from bt.metrics import max_dd
    assert max_dd(r) == pytest.approx(-0.25)
    assert audit.metrics(r)["drawdown"] == pytest.approx(-0.25)


def test_evidence_matches_published_summary_and_no_insolvent_path_is_scored():
    report, paths, panel = audit.audit()
    archived = json.loads((Path(b.ROOT) / "campaign/results/ITER61_sharpe_audit.json").read_text())
    assert len(paths) == len(panel) == 4806
    assert report["independent_max_abs"] < 1e-12
    assert max(report["sleeve_replay_max_abs"].values()) < 1e-12
    assert report["scenarios"].keys() == archived["scenarios"].keys()
    assert panel[report["cash_slots"]].eq(0).all().all()
    assert report["breaches"].keys() == {"proxy_lag_0", "proxy_lag_5"}
    for case, breached in report["breaches"].items():
        assert case not in paths
        assert all(s["return"] < -1 and s["date"] == "2020-04-20" for s in breached.values())
    for run, stats in report["scenarios"].items():
        for window in ("all", "post_2016", "annual_returns"):
            assert stats[window] == pytest.approx(archived["scenarios"][run][window], abs=1e-7)
    assert audit.sharpe(paths.frozen) == pytest.approx(3.78448947)
    assert audit.sharpe(paths.frozen.loc["2017":]) == pytest.approx(3.65759253)
    assert report["primary_proxy"]["worst_day"] == "2024-01-12"
    assert report["primary_proxy"]["worst_return"] < -0.19
    assert report["conditional_intervals"]["frozen_21"][0] < 3.7
