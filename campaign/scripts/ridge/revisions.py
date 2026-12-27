"""Measure a specific pre-registration vendor revision on development dates only."""
import argparse
import json
from pathlib import Path

import numpy as np

from .. import champion_etf as trial, etf_inputs
from ..champion_reconcile import reconcile
from . import independent, model, replay

REVISED_SHA = "ab2b988a63707a86e5a8988e2fde18aa888e1309c85553a1c6b97046f9d772b9"


def compare(extension, distributions, rates, revision):
    replay.verify_code()
    initial, actions, yields, _ = etf_inputs.load(extension, distributions, rates,
                                                 etf_inputs.CALENDAR[:0])
    if trial.digest(revision) != REVISED_SHA:
        raise ValueError("Expected the separate December 25 revision snapshot")
    other = trial.read_prices(revision)
    if not other.index.equals(initial.index) or other.index[-1] != trial.LAST_TEST:
        raise ValueError("Unexpected revision window")
    np.testing.assert_array_equal(initial.iloc[:-1], other.iloc[:-1])
    changed = initial.iloc[-1] != other.iloc[-1]
    if set(initial.columns[changed]) != {"QQQ", "GLD"}:
        raise ValueError("Revision differs from the observed two-price change")

    result, paths, targets = {}, [], []
    for name, prices in (("registered", initial), ("sensitivity_only", other)):
        base = model.ridge(prices)
        w = model.guard(prices, actions, base)
        independent.verify_overlay(prices, actions, base, w)
        args = prices, w, "2017-01-03", trial.LAST_TEST, actions
        daily, orders = trial.simulate(*args, band=.08)
        reconcile(*args, daily, orders, band=.08)
        metrics = trial.measures(daily, yields)
        result[name] = {k: metrics[k] for k in ("cagr", "drawdown", "excess_sharpe")}
        paths.append(daily.ret)
        # Indicative desired units only. No future price or fill is assumed.
        targets.append(np.floor(100_000 * w.iloc[-1] / prices[trial.TRADED].iloc[-1]))
    np.testing.assert_array_equal(paths[0].iloc[:-1], paths[1].iloc[:-1])
    result["last_return_change_bp"] = float(1e4 * (paths[1] - paths[0]).iloc[-1])
    result["abs_target_unit_change"] = int((targets[1] - targets[0]).abs().sum())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("extension", "distributions", "rates", "revision"):
        parser.add_argument("--" + key, type=Path, required=True)
    print(json.dumps(compare(**vars(parser.parse_args())), indent=2, allow_nan=False))
