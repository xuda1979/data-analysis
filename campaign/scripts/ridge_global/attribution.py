"""Explain annual growth differences from executed positions. Diagnostic only."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay as ridge
from . import book, learning, panel, rule, study
from .panel import ASSETS, CLOCK

FIRST = ["residual_126_rotate_plain", "transmission_42_cash_duration"]
SECOND = ["residual_126_rotate_own", "transmission_42_cash_own"]
YEARS = (CLOCK[-1] - CLOCK[0]).days / 365.25


def log_effects(prices, received, units, signed, daily, fee):
    """Link per-asset close-to-close P&L, earned cash and fees to log wealth."""
    # Express physical orders in constant split-adjusted units, including SMH.
    changes = signed * units
    holdings = changes.cumsum(axis=0) - changes
    if changes.sum(axis=0).any() or holdings.min() < 0:
        raise ValueError("Unexpected terminal positions or short")
    marks = prices.loc[CLOCK].to_numpy()
    pnl = holdings * (prices.diff().loc[CLOCK].to_numpy() + received)
    pnl -= abs(changes) * marks * fee
    prev_nav = 100000.0 + np.r_[0.0, pnl.sum(axis=1).cumsum()[:-1]]
    components = pnl / prev_nav[:, None]
    r = daily[:, 0]
    np.testing.assert_allclose(components.sum(axis=1), r, atol=1e-12, rtol=0)
    scale = np.divide(np.log1p(r), r, out=np.ones_like(r), where=r != 0)
    effects = (components * scale[:, None]).sum(axis=0) / YEARS
    np.testing.assert_allclose(effects.sum(), np.log1p(r).sum() / YEARS, atol=1e-12, rtol=0)
    return pd.Series(effects, index=ASSETS)


def run(data, output):
    p, v, base, ref, e, _ = data
    original, _ = study.generate(p, v, base, ref)
    later = dict(learning.proposals(p, v, base, e))
    selected = {k: original[k] for k in ["retest"] + FIRST} | {k: later[k] for k in SECOND}
    prices = p[ASSETS]
    prepared = book.prepare(prices, e)
    grid = pd.concat(
        [
            pd.read_csv(
                study.RESULTS / ("GLOBAL_" + s + "search.csv"), float_precision="round_trip"
            ).query("name in @names")
            for s, names in [("", ["retest"] + FIRST), ("follow_", SECOND)]
        ]
    )
    index = grid.set_index(["name", "case"], verify_integrity=True)
    output_rows = []
    for case, options in ridge.SCENARIOS.items():
        daily, _, fills, *_ = book.run(prepared, selected, **options)
        groups = {}
        cagr = {}
        for i, name in enumerate(selected):
            groups[name] = log_effects(
                prices,
                prepared[1],
                prepared[3],
                fills[:, i],
                daily[:, i],
                options.get("bps", 7) / 10000,
            )
            cagr[name] = np.expm1(groups[name].sum())
            np.testing.assert_allclose(
                cagr[name], index.at[(name, case), "cagr"], atol=1e-12, rtol=0
            )
        for name in FIRST + SECOND:
            gain = cagr[name] - cagr["retest"]
            diff = groups[name] - groups["retest"]
            scale = gain / diff.sum() if diff.sum() else 1.0 + cagr["retest"]
            parts = diff * scale * 10000
            original_bp = parts[etf.TRADED].sum()
            country_bp = parts[rule.COUNTRY].sum()
            np.testing.assert_allclose(
                original_bp + country_bp + parts.IEF, gain * 10000, atol=1e-8, rtol=0
            )
            output_rows.append(
                {
                    "name": name,
                    "case": case,
                    "cagr_gain_bp": gain * 10000,
                    "country_bp": country_bp,
                    "original_assets_bp": original_bp,
                    **{k + "_bp": v for k, v in parts.items()},
                }
            )
    pd.DataFrame(output_rows).to_csv(output, index=False, mode="x")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("inputs", "cash", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    run(panel.read(args.inputs, args.cash), args.output)
