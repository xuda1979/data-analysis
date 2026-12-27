"""Paired circular-block intervals. Account for the recorded search on development only."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs


def estimates(net, rates, pick, block=21, samples=5000):
    n = len(net)
    if not net.index.is_unique or not net.index.is_monotonic_increasing or n < block:
        raise ValueError("Expected aligned sessions")
    if list(net.columns[:2]) != ["reference", "guard"] or not net.columns.is_unique:
        raise ValueError("Expected two controls first")
    k = net.columns.get_loc(pick)
    years = (net.index[-1] - net.index[0]).days / 365.25
    x = net.to_numpy() - etf.cash_rates(net.index, rates).to_numpy()[:, None]
    log_returns = np.log1p(net.iloc[:, [0, 1, k]].to_numpy())
    rng = np.random.default_rng(20261227)
    # Use a prefix sum for moments, keeping the identical date draws for
    # CAGR and path-dependent drawdowns. Include the initial unit of capital.
    moments = np.c_[x, x * x]
    prefix = np.vstack((np.zeros(moments.shape[1]), np.tile(moments, (2, 1)).cumsum(axis=0)))
    lengths = np.minimum(block, n - np.arange(0, n, block))
    draws = []
    for offset in range(0, samples, 64):
        starts = rng.integers(n, size=(min(samples - offset, 64), len(lengths)))
        total = (prefix[starts + lengths] - prefix[starts]).sum(axis=1)
        mean, square = np.split(total / n, 2, axis=1)
        sr = np.sqrt(252) * mean / np.sqrt((square - mean * mean) * n / (n - 1))
        ix = ((starts[:, :, None] + np.arange(block)) % n).reshape(len(starts), -1)[:, :n]
        if offset == 0:
            direct = x[ix[:2]]
            np.testing.assert_allclose(
                sr[:2],
                np.sqrt(252) * direct.mean(axis=1) / direct.std(axis=1, ddof=1),
                rtol=0,
                atol=1e-10,
            )
        path = log_returns[ix].cumsum(axis=1)
        peak = np.maximum.accumulate(path, axis=1).clip(min=0)
        draws.append((sr, np.expm1(path[:, -1] / years), -np.expm1((path - peak).min(axis=1))))
    sharpes, growth, risk = [np.vstack(items) for items in zip(*draws)]

    def bounds(data):
        return np.quantile(data, [0.025, 0.975]).tolist()

    out = {"samples": samples, "block": block, "excess_sharpe": bounds(sharpes[:, k])}
    for j in (0, 1):
        out[net.columns[j]] = {
            "cagr_gain": bounds(growth[:, 2] - growth[:, j]),
            "drawdown_reduction": bounds(risk[:, j] - risk[:, 2]),
            "sharpe_gain": bounds(sharpes[:, k] - sharpes[:, j]),
        }
    if net.shape[1] > 3:
        # Conditional on this family. Earlier research and adaptive design
        # are outside the scope of the simultaneous comparison.
        point = np.sqrt(252) * x.mean(axis=0) / x.std(axis=0, ddof=1)
        gain = point[2:] - point[1]
        delta = sharpes[:, 2:] - sharpes[:, [1]]
        scale = delta.std(axis=0, ddof=1)
        maxima = np.abs((delta - gain) / scale).max(axis=1)
        margin = scale[k - 2] * np.quantile(maxima, 0.95)
        out["family_size"] = len(gain)
        out["simultaneous_sharpe_gain_vs_guard"] = [gain[k - 2] - margin, gain[k - 2] + margin]
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", type=Path)
    args = parser.parse_args()
    data = pd.read_csv(
        args.family, index_col="date", parse_dates=True, float_precision="round_trip"
    )
    if len(data.columns) != 62 or not data.index.equals(
        etf_inputs.sessions("2017-01-03", etf.LAST_TEST)
    ):
        raise ValueError("Expected all development trials and sessions")
    reports = [estimates(data, None, "half_tilt", block) for block in (21, 63)]
    print(json.dumps(reports, indent=2, allow_nan=False))
