"""Test a separately funded residual basket under an energy risk cut."""
import json

import numpy as np
import pandas as pd

from .legs import leg_risks
from .replay import HERE, SPLIT, evaluate, inputs, net, paired
from .reserve import reserve
from .run import GAS, OIL



def diversify(w, c, fit):
    other = c.columns.difference(OIL + GAS)
    excess = w[other].sum(axis=1).sub(.10).clip(lower=0)
    live = c[other].div(c[other].sum(axis=1), axis=0)
    fixed = fit[other] / fit[other].sum()
    new = w.copy()
    new[other] = .10*live + np.outer(excess, fixed)
    return new


def candidates(c, fit):
    risk = leg_risks()

    def build(key="M", delay=7, floor=.50):
        return diversify(reserve(c, risk, mode=key, delay=delay, floor=floor), c, fit)

    arms = {k: build(k) for k in ["M", "V", "P", "N"]}
    arms.update(lag14=build(delay=14), only_floor=reserve(c, risk, floor=.50),
                only_basket=build(floor=1/3))
    return arms


def main():
    r, fit, c, frozen = inputs()
    books = candidates(c, fit)
    result = evaluate(r, {"C": c, **books})
    result["identity"] = float(abs(frozen - net(r, c)[0]).max())
    result["pass"] = all(result["gates"].values())
    after = r.index >= SPLIT
    x = net(r, books["M"])[0]
    result["adjusted"] = paired(x[after], net(r, c)[0][after], 21, alpha=.05 / 8)
    paths = pd.DataFrame({"C": frozen, "M": x})
    result["years"] = np.expm1(np.log1p(paths).groupby(paths.index.year).sum()).to_dict()
    out = json.dumps(result, indent=2, allow_nan=False)
    (HERE / "diversity.json").write_text(out + "\n")
    print(out)


if __name__ == "__main__":
    main()
