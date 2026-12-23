"""Compare spread-only limits to a separate maximum-shock limit on each leg."""
import json

import numpy as np
import pandas as pd

from .replay import HERE, SPLIT, check, evaluate, inputs, net, paired
from .reserve import load_risks, prices, reserve

SEAL = "2e3be9cab274c4fcea8cec6635704617d0ad1968a75fbef90a08c163e09ecc4f"


def leg_risks(scale=1):
    oil, gas = load_risks()
    b, w, g = [np.log(x).diff().abs().rolling(10).max() for x in prices()]

    def maximum(*signals):
        # Different price calendars. Only carry past risk observations forward.
        return pd.concat(signals, axis=1).ffill().max(axis=1, skipna=False)

    oil_peak = maximum(b, w) / (.075 * scale)
    gas_peak = g / (.12 * scale)
    # Return in the original units of reserve(), with the larger risk binding.
    return maximum(oil, .03 * oil_peak), maximum(gas, .05 * gas_peak)


def books_for(c):
    stress = leg_risks()
    books = {k: reserve(c, stress, mode=k, floor=1/3) for k in ["M", "V", "P", "N"]}
    books.update(lag14=reserve(c, stress, delay=14, floor=1/3),
                 low=reserve(c, leg_risks(.75), floor=1/3),
                 high=reserve(c, leg_risks(1.25), floor=1/3),
                 spread=reserve(c, load_risks()))
    return books


def main():
    check(HERE / "LEG_PRECOMMIT.md", SEAL)
    r, _, c, frozen = inputs()
    books = books_for(c)
    result = evaluate(r, {"C": c, **books})
    result["identity"] = float(abs(frozen - net(r, c)[0]).max())
    result["pass"] = all(result["gates"].values())
    after = r.index >= SPLIT
    result["adjusted"] = {
        k: paired(net(r, books[k])[0][after], net(r, c)[0][after], 21, alpha=.05 / 6)
        for k in ["M", "spread"]
    }
    out = json.dumps(result, indent=2, allow_nan=False)
    (HERE / "legs.json").write_text(out + "\n")
    print(out)


if __name__ == "__main__":
    main()
