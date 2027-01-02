"""Post-selection diagnostics only. No variant here can be promoted."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge_transfer import study as transfer
from . import final, joint, study


def review(first, second, third):
    combined, previous = final.previous(first, second)
    if (
        etf.digest(third / "all.csv")
        != "002b502fda439d018d6bdcc12aa90058e9f03a7cb808c7ee043b0b9296a3a757"
    ):
        raise ValueError("Wrong joint history")
    net = pd.read_csv(
        third / "all.csv", index_col="date", parse_dates=True, float_precision="round_trip"
    )
    grid = pd.read_csv(third / "grid.csv", float_precision="round_trip")
    expected = json.loads((third / "decision.json").read_text())
    study.validate(net, grid)
    if any(expected[k] != v for k, v in study.screen(grid, net, joint.NAMES, previous).items()):
        raise ValueError("Changed joint decision")
    all_net = pd.concat([combined, net[joint.NAMES]], axis=1, verify_integrity=True)
    key = joint.PREVIOUS
    excess = all_net.sub(etf.cash_rates(all_net.index), axis=0)
    if excess.apply(etf.sharpe).idxmax() != key:
        raise ValueError("Unexpected leader")
    yearly = (
        np.log1p(all_net[["reference", "retest", "event", key]]).groupby(all_net.index.year).sum()
    )
    relative = yearly[key] - yearly.event
    stats = {
        "leader": key,
        "intervals": transfer.bands(all_net, None, key),
        "years": np.expm1(yearly).to_dict(),
        "relative_wealth_vs_event": np.expm1(relative).to_dict(),
        "delete_each_year_vs_event": np.expm1(relative.sum() - relative).to_dict(),
    }
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("first", "second", "third", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    stats = review(args.first, args.second, args.third)
    args.out.write_text(json.dumps(stats, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
