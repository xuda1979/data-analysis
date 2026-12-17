"""Tests for the plan §7 selector-rerun null (blocked placebo).

Plan §7: "Null tests must rerun the ENTIRE selector and costs; shuffling only a
winning strategy's net returns understates search bias." These tests pin that
selector_null does exactly that:
- the null panel keeps the session calendar, per-symbol marginal volatility and
  cross-sectional correlation, but destroys the real temporal alignment;
- the placebo path strips true ex-dates (no dividends/splits) and keeps the
  risk-free series real;
- the selector is rerun through the FROZEN runner (not a toy) and the null
  best-in-sample Sharpe is drawn from many placebo panels, not one shuffle of
  the winning net-return series.

Run: .venv/bin/python -m pytest research/baselines/test_selector_null.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines.panel import UNIVERSE, load_panel
from research.baselines.selector_null import (
    _stationary_block_index, best_in_sample_sharpe, null_distribution,
    null_panel)

END = "2026-11-03"


@pytest.fixture(scope="module")
def panel():
    return load_panel(end=END)


def test_block_index_is_bounded_and_covers_range():
    """Stationary-bootstrap indices stay in [0, n) and (over a long draw) reach
    across the whole range — a short, biased index would freeze the placebo
    near the sample start."""
    rng = np.random.default_rng(7)
    idx = _stationary_block_index(1000, mean_block=21, rng=rng)
    assert idx.shape == (1000,)
    assert idx.min() >= 0 and idx.max() < 1000
    assert len(np.unique(idx)) > 500      # wraps around, not a fixed block


def test_null_panel_preserves_calendar_and_marginals(panel):
    """The placebo keeps the exact session calendar and per-symbol close
    coverage, and keeps each symbol's daily-return volatility in the same
    neighbourhood as the real panel (it resamples the real return distribution,
    not fresh noise on a different scale)."""
    np_panel = null_panel(panel, np.random.default_rng(3), mean_block=21)
    assert np_panel.sessions == panel.sessions
    assert np_panel.n() == panel.n()
    for s in UNIVERSE:
        assert len(np_panel.close[s]) == len(panel.close[s])
        real = np.asarray(panel.close[s], float)
        null = np.asarray(np_panel.close[s], float)
        r_vol = np.diff(real) / real[:-1]
        n_vol = np.diff(null) / null[:-1]
        # marginal daily vol within a wide band (same order of magnitude)
        assert 0.5 * r_vol.std() <= n_vol.std() <= 2.0 * r_vol.std()


def test_null_panel_keeps_cross_correlation(panel):
    """A common block index across symbols means the placebo retains the real
    cross-sectional correlation — the whole point of a joint resample over a
    per-symbol independent shuffle."""
    np_panel = null_panel(panel, np.random.default_rng(5), mean_block=21)
    def rets(p):
        a, b = "SPY", "IEF"
        ra = np.diff(np.asarray(p.close[a], float)) / np.asarray(p.close[a], float)[:-1]
        rb = np.diff(np.asarray(p.close[b], float)) / np.asarray(p.close[b], float)[:-1]
        return np.corrcoef(ra, rb)[0, 1]
    real_corr, null_corr = rets(panel), rets(np_panel)
    # same sign and same rough magnitude (block resample perturbs it somewhat)
    assert np.sign(real_corr) == np.sign(null_corr)
    assert abs(null_corr - real_corr) < 0.35


def test_null_panel_strips_ex_dates_but_keeps_rf(panel):
    """A placebo path has no true ex-dates: dividends and splits are cleared so
    the ledger cannot credit a fabricated event. The risk-free series is
    exogenous to the price null and stays real."""
    np_panel = null_panel(panel, np.random.default_rng(9), mean_block=21)
    assert all(len(d) == 0 for d in np_panel.dividends.values())
    assert all(len(s) == 0 for s in np_panel.splits.values())
    assert np_panel.rf_daily == panel.rf_daily


def test_null_panel_is_seed_deterministic_and_seed_sensitive(panel):
    """Same seed -> identical placebo (reproducible record); different seed ->
    a different path (real resampling, not a no-op)."""
    a = null_panel(panel, np.random.default_rng(11), mean_block=21)
    b = null_panel(panel, np.random.default_rng(11), mean_block=21)
    c = null_panel(panel, np.random.default_rng(12), mean_block=21)
    assert a.close["SPY"] == b.close["SPY"]
    assert a.close["SPY"] != c.close["SPY"]


def test_selector_rerun_finds_less_sharpe_on_null_than_real(panel):
    """The discriminating test the plan demands: rerunning the SAME selector
    through the SAME runner on a placebo panel finds markedly less Sharpe than
    on the real panel — pure search over null data does not manufacture the
    real edge. Uses the 4 simple controls (B1/B2/B3s) for speed."""
    from research.baselines.frontier import configs
    cfgs = [c for c in configs() if c[0] in ("B1", "B2", "B3-minvar", "B3-ivvol")]
    np_panel = null_panel(panel, np.random.default_rng(2), mean_block=21)
    _, real_best = best_in_sample_sharpe(panel, cfgs)
    _, null_best = best_in_sample_sharpe(np_panel, cfgs)
    assert real_best is not None and null_best is not None
    # real data must beat the placebo search by a clear margin
    assert real_best > null_best + 0.20


def test_null_distribution_reports_band(panel):
    """null_distribution returns per-rep placebo best Sharpes plus the real
    best read against them (percentile + z), with the band summarized."""
    from research.baselines.frontier import configs
    cfgs = [c for c in configs() if c[0] in ("B1", "B2")]   # tiny for speed
    res = null_distribution(panel, cfgs, reps=3, seed=1, mean_block=21)
    assert res["reps"] == 3
    assert len(res["null_best_sharpe"]) == 3
    assert res["null_min"] <= res["null_mean"] <= res["null_max"]
    assert 0.0 <= res["real_percentile"] <= 1.0
    assert res["real_best_sharpe"] is not None
    assert isinstance(res["outside_null_band"], bool)
