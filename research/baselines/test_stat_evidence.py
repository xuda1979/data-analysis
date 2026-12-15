"""Regression locks for the plan §7 statistical-evidence diagnostics.

These pin the *properties* the diagnostics must satisfy (monotonicity,
boundaries, null centering) so a later refactor cannot silently invert a
selection verdict. They do NOT pin the real-panel point estimates (those live
in STAT_EVIDENCE.json and are development diagnostics, not gates).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines import stat_evidence as se


def test_expected_max_sharpe_monotone_and_zero():
    assert se.expected_max_sharpe(0.001 ** 2, 1) == 0.0
    vals = [se.expected_max_sharpe(0.001 ** 2, n) for n in (2, 10, 24, 100)]
    assert vals == sorted(vals)            # non-decreasing in trial count
    assert vals[0] > 0.0


def test_dsr_single_trial_strong_is_high():
    rng = np.random.default_rng(0)
    strong = rng.normal(0.002, 0.01, 500)
    assert se.deflated_sharpe_ratio(strong, 1, 0.0)["dsr"] > 0.95


def test_dsr_is_uniform_mean_half_under_the_null():
    # Under H0 the DSR statistic is (Std)Normal, so DSR = Phi(.) is Uniform(0,1):
    # its mean over many independent noise draws must sit near 0.5 (a single
    # draw can land anywhere because its realized Sharpe can be negative).
    rng = np.random.default_rng(4)
    dsrs = [se.deflated_sharpe_ratio(rng.normal(0.0, 0.01, 500), 1, 0.0)["dsr"]
            for _ in range(400)]
    assert abs(np.mean(dsrs) - 0.5) < 0.06


def test_dsr_falls_as_trial_count_grows():
    rng = np.random.default_rng(1)
    x = rng.normal(0.001, 0.01, 1000)
    var_sr = (0.003) ** 2
    d1 = se.deflated_sharpe_ratio(x, 2, var_sr)["dsr"]
    d100 = se.deflated_sharpe_ratio(x, 100, var_sr)["dsr"]
    assert d100 <= d1                     # more trials deflates the survivor


def test_pbo_falls_toward_zero_with_a_real_edge():
    rng = np.random.default_rng(2)
    p_null, p_edge = [], []
    for _ in range(8):
        base = rng.normal(0.0, 0.01, (360, 4))
        p_null.append(se.pbo_cscv(base, n_blocks=8)["pbo"])
        edge = base.copy(); edge[:, 0] += 0.004
        p_edge.append(se.pbo_cscv(edge, n_blocks=8)["pbo"])
    assert np.mean(p_edge) < np.mean(p_null)
    assert np.mean(p_edge) < 0.15         # a clear edge is rarely overfit


def test_pbo_requires_even_blocks_and_two_configs():
    with pytest.raises(ValueError):
        se.pbo_cscv(np.zeros((100, 4)), n_blocks=5)
    with pytest.raises(ValueError):
        se.pbo_cscv(np.zeros((100, 1)), n_blocks=8)


def test_effective_sample_size_iid_and_autocorrelated():
    rng = np.random.default_rng(5)
    iid = rng.normal(0.0, 0.01, 1000)
    # ESS ~ T for iid; a single draw can stop early on one noisy positive lag,
    # so allow ordinary sampling slack rather than demanding ~exactly T.
    assert 700 < se.effective_sample_size(iid)["ess"] <= 1000
    x = np.zeros(1000)
    for t in range(1, 1000):
        x[t] = 0.5 * x[t - 1] + rng.normal(0.0, 0.01)
    ess = se.effective_sample_size(x)["ess"]
    assert ess < 450                                       # ~T/3 for AR(0.5)


def test_paired_diff_centers_on_edge_and_zero_when_identical():
    rng = np.random.default_rng(6)
    bench = rng.normal(0.0, 0.01, 800)
    port = bench + rng.normal(0.0008, 0.003, 800)          # same dates + edge
    d = se.paired_block_bootstrap_sharpe_diff(port, bench, n_boot=600)
    assert d["sharpe_diff_ann"] > 0 and d["excludes_zero"] and d["ci_low"] > 0
    self_d = se.paired_block_bootstrap_sharpe_diff(bench, bench, n_boot=300)
    assert self_d["sharpe_diff_ann"] == 0.0 and not self_d["excludes_zero"]
    a = se.paired_block_bootstrap_sharpe_diff(port, bench, n_boot=200, seed=9)
    b = se.paired_block_bootstrap_sharpe_diff(port, bench, n_boot=200, seed=9)
    assert a == b


def test_block_bootstrap_deterministic_and_excludes_zero_for_edge():
    rng = np.random.default_rng(3)
    x = rng.normal(0.002, 0.01, 800)
    a = se.block_bootstrap_sharpe_ci(x, n_boot=500, seed=7)
    b = se.block_bootstrap_sharpe_ci(x, n_boot=500, seed=7)
    assert a == b                         # seeded -> reproducible
    assert a["ci_low"] < a["sharpe_annualized"] < a["ci_high"]
    assert a["excludes_zero"] and a["ci_low"] > 0
