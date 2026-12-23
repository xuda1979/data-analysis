"""Regression and causality checks for the separate V7.1 research comparison."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import v71_rotation as sim


def test_sync_costs_and_drift():
    panel = pd.DataFrame([[.10, 0], [0, 0]], index=pd.to_datetime(["2017-01-03", "2017-01-04"]),
                         columns=["a/brwt7.csv", "b/C4_construct_v2.csv"])
    w = np.full((2, 2), .5)
    net = sim.replay(panel, w)
    fee = .6 * .053 / 252
    expected = [.08 - fee - 1.6 * .00064 * 1.5,
                -fee - 1.6 * .00064 * 3 * (.55 / 1.05 - .5)]
    np.testing.assert_allclose(net, expected, atol=1e-14)
    drifted = sim.incumbent(panel, w[0], w[0])
    np.testing.assert_allclose(drifted[1], [.55 / 1.05, .5 / 1.05])
    assert sim.replay(panel, drifted).iloc[1] == pytest.approx(-fee)


def test_lag_and_caps():
    panel = pd.DataFrame(np.random.default_rng(75).normal(.0003, .008, (300, 20)),
                         index=pd.bdate_range("2016-10-01", periods=300))
    w = sim.rotation(panel)
    changed = panel.copy()
    changed.iloc[100:] *= -4
    other = sim.rotation(changed)
    np.testing.assert_allclose(w[:101], other[:101], rtol=0, atol=1e-13)
    assert not np.allclose(w[110:], other[110:])
    assert w.min() >= .005 and w.max() <= .15
    np.testing.assert_allclose(w.sum(1), 1, rtol=0, atol=1e-12)
    with pytest.raises(ValueError):
        sim.rotation(panel, lag=0)


def test_campaign_replay():
    panel, a, b = sim.inputs()
    assert sum(Path(n).stem.startswith(sim.SPREADS) for n in panel.columns) == 10
    for w, expected in [
        (sim.incumbent(panel, a, b), [.310972, 3.671943, -.037437]),
        (sim.rotation(panel), [.302498, 3.618570, -.053757]),
        (sim.rotation(panel, recycle=False), [.358594, 3.545575, -.047912]),
    ]:
        net = sim.replay(panel, w).loc[sim.SPLIT:]
        np.testing.assert_allclose(sim.stats(net)[:3], expected, atol=1e-6, rtol=0)
        assert not np.any(sim.paired(net, net, draws=100))
