"""Development attribution and sensitivity to a later observed provider snapshot."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..champion_reconcile import reconcile
from ..ridge import model
from ..ridge_memory import rule as memory
from ..ridge_rotation import revisions
from ..ridge_rotation import rule as rotation
from . import independent, rule, search

OVERLAP = "54c6350e0abec3cae7b6d3d49bd20a5481418eaff640ebc06cad7cee0bddf0fc"


def contributions(net):
    """Report all calendar years, including dependence on the best year."""
    diff = np.log1p(net.response) - np.log1p(net.memory)
    annual = diff.groupby(diff.index.year).sum()
    total = annual.sum()
    return {
        "total_log_gain": float(total),
        "years": {
            str(year): {"log_gain": float(value), "other_years_log_gain": float(total - value)}
            for year, value in annual.items()
        },
    }


def compare(paths, revision, overlap):
    p, e, y, w = search.inputs(paths)
    if etf.digest(revision) != revisions.REVISED or etf.digest(overlap) != OVERLAP:
        raise ValueError("Unexpected December 27 snapshots")
    revised = etf.read_prices(revision)
    same = pd.read_csv(overlap, index_col="date", parse_dates=True)
    pd.testing.assert_frame_equal(same, revised.tail(50), check_exact=True)
    pd.testing.assert_frame_equal(p.iloc[:-1], revised.iloc[:-1], check_exact=True)
    revised_memory = memory.targets(
        revised, rotation.targets(revised, model.guard(revised, e, model.ridge(revised)))
    )
    target = rule.targets(revised, revised_memory)
    independent.verify(revised, revised_memory, target)
    np.testing.assert_array_equal(rule.targets(p, w).iloc[:-1], target.iloc[:-1])
    args = (revised, target, "2017-01-03", etf.LAST_TEST, e)
    daily, orders = etf.simulate(*args, band=0.08)
    audit = reconcile(*args, daily, orders, band=0.08)
    original = pd.read_csv(
        Path(__file__).resolve().parents[2] / "results/RESPONSE_development.csv",
        index_col="date",
        parse_dates=True,
        float_precision="round_trip",
    )
    pd.testing.assert_index_equal(original.index, daily.index)
    np.testing.assert_array_equal(original.response.iloc[:-1], daily.ret.iloc[:-1])
    metrics = etf.measures(daily, y)
    return {
        "status": "development_sensitivity_only",
        "overlap_pairs": same.size,
        "revised_closes": int((p.iloc[-1] != revised.iloc[-1]).sum()),
        "last_return_difference_bp": float((daily.ret.iloc[-1] - original.response.iloc[-1]) * 1e4),
        "revision_sha256": revisions.REVISED,
        "overlap_sha256": OVERLAP,
        "audit": audit,
        "revised": {key: metrics[key] for key in ("cagr", "excess_sharpe", "drawdown")},
        "response_vs_memory": contributions(original),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "distributions", "rates", "revision", "overlap"):
        parser.add_argument("--" + flag, type=Path, required=True)
    a = parser.parse_args()
    print(
        json.dumps(
            compare((a.extension, a.distributions, a.rates), a.revision, a.overlap),
            indent=2,
            allow_nan=False,
        )
    )
