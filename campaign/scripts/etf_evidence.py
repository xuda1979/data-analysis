"""Rebuild derived return records from the two ETF runner output directories."""
from pathlib import Path
import sys

import pandas as pd


def returns(root, case, label):
    return pd.read_csv(root / case / f"{label}_daily.csv", index_col="date",
                       parse_dates=True, float_precision="round_trip").ret.rename(label)


def export(trial, v2, out):
    """Export net portfolio returns, without redistributing provider price tables."""
    held = pd.concat([returns(trial, "reserved", name) for name in ("breadth", "reference")]
                     + [returns(v2, "reused", "v2").rename("v2_retrospective")], axis=1)
    dev = pd.concat([returns(v2, "combined", name) for name in ("v2", "reference")], axis=1)
    for frame, name, count in [(held, "ETF_reserved.csv", 77), (dev, "ETF_development.csv", 2509)]:
        if len(frame) != count or frame.isna().any().any() or not frame.index.is_unique:
            raise ValueError("Unexpected evidence dates")
        frame.to_csv(out / name, float_format="%.15g")


if __name__ == "__main__":
    export(*(Path(p) for p in sys.argv[1:]))
