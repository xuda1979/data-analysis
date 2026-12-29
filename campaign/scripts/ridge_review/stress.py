"""Diagnostic variations after selection. No candidate replacement."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..champion_reconcile import reconcile
from ..ridge_rotation import cents
from . import rule, search


def variants(p, w, t):
    for key, values in (
        ("window", (50, 76)),
        ("averaging", (4, 6)),
        ("prior", (3, 5)),
        ("hurdle", (0.4, 0.6)),
        ("hedge", (0, 0.4, 0.6)),
        ("growth", (0, 0.2, 0.3)),
    ):
        for value in values:
            yield f"{key}_{value}", rule.positions(p, w, **{key: value}), {}
    for label, target in (("memory", w), ("response", t)):
        for size in (10000, 100000, 1000000):
            yield f"{label}_{size}", target, {"capital": size}
        yield f"{label}_triple", target, {"bps": 21}
        yield f"{label}_lag3", target, {"lag": 3}
        yield f"{label}_triple_lag3", target, {"lag": 3, "bps": 21}


def run(paths, output):
    p, e, y, w = search.inputs(paths)
    t = rule.targets(p, w)
    first = "2016-12-29"
    np.testing.assert_array_equal(
        t.loc[first:], dict(search.joint.family(p, w))[rule.PICK].loc[first:]
    )
    rows = []
    for name, target, options in variants(p, w, t):
        args = p, target, "2017-01-03", etf.LAST_TEST, e
        d, o = etf.simulate(*args, band=0.08, **options)
        audit = reconcile(*args, d, o, band=0.08, **options)
        if options.get("lag", 1) <= 2:
            cents.verify_limits(p, target, d, o, **options)
        metrics = etf.measures(d, y)
        names = (
            "cagr",
            "drawdown",
            "excess_sharpe",
            "zero_sharpe",
            "turnover_252",
            "min_cash",
            "max_gross",
            "costs",
        )
        rows.append({"case": name, **{k: metrics[k] for k in names}, **audit})
    pd.DataFrame(rows).to_csv(output, index=False, float_format="%.12g", mode="x")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "distributions", "rates", "output"):
        parser.add_argument("--" + flag, required=True, type=Path)
    a = parser.parse_args()
    run((a.extension, a.distributions, a.rates), a.output)
