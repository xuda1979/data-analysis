"""Sensitivity to the second December 24 closing-price revision. No forward inputs."""

import argparse
import json
from pathlib import Path

import numpy as np

from .. import champion_etf as trial
from .. import etf_inputs
from ..champion_reconcile import reconcile
from ..ridge import model, replay
from .rule import targets
from .verify import verify

REVISED = "e9fcb5f7224ebfe1724821c656d80aaa139aa4c8e0a8e5aa3aecc7c38b3e0351"


def compare(paths, revision):
    replay.verify_code()
    p, actions, rates, _ = etf_inputs.load(*paths, etf_inputs.CALENDAR[:0])
    if trial.digest(revision) != REVISED:
        raise ValueError("Expected the separately observed December 27 snapshot")
    alt = trial.read_prices(revision)
    if not p.index.equals(alt.index) or not p.iloc[:-1].equals(alt.iloc[:-1]):
        raise ValueError("Unexpected revision outside December 24")
    result = {
        "status": "development_sensitivity_only",
        "revision_sha256": REVISED,
        "changed_symbols": list(p.columns[p.iloc[-1] != alt.iloc[-1]]),
    }
    first = {}
    for tag, prices in (("pinned", p), ("revised", alt)):
        guard = model.guard(prices, actions, model.ridge(prices))
        rotation = targets(prices, guard)
        verify(prices, guard, rotation)
        for name, weights in (
            ("rotation", rotation),
            ("guard", guard),
            ("reference", trial.signals(prices, baseline=True)),
        ):
            args = prices, weights, "2017-01-03", trial.LAST_TEST, actions
            band = 0.0 if name == "reference" else 0.08
            daily, orders = trial.simulate(*args, band=band)
            reconcile(*args, daily, orders, band=band)
            metrics = trial.measures(daily, rates)
            record = result.setdefault(name, {})
            record[tag] = {k: metrics[k] for k in ("cagr", "drawdown", "excess_sharpe")}
            units = np.floor(100000 * weights.iloc[-1] / prices[trial.TRADED].iloc[-1])
            if name in first:
                prior, old_units = first[name]
                np.testing.assert_array_equal(prior.iloc[:-1], daily.ret.iloc[:-1])
                record["last_return_change_bp"] = (daily.ret.iloc[-1] - prior.iloc[-1]) * 1e4
                record["abs_desired_unit_change"] = int((units - old_units).abs().sum())
            else:
                first[name] = daily.ret, units
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "distributions", "rates", "revision"):
        parser.add_argument("--" + flag, type=Path, required=True)
    a = parser.parse_args()
    print(
        json.dumps(
            compare((a.extension, a.distributions, a.rates), a.revision), indent=2, allow_nan=False
        )
    )
