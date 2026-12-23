"""Follow-up with separate sector risk limits. Research only."""
import json

import numpy as np
import pandas as pd

from .replay import HERE, ROOT, SPLIT, check, evaluate, inputs, net, paired, pinned
from .run import GAS, OIL

SEAL = "48d29bb72b0e68f170e1080c37f147222b65cb51a600748d3547a72354cdfa26"


def prices():
    path = ROOT / "tools/quant/hedge_fund_strats/data_fred"

    def price(name, digest):
        x = pinned(path / f"{name}.csv", digest)
        return x[x > 0]

    return (price("brent", "d976280fea7b31c1"), price("wti_full", "b6a2341fada3232e"),
            price("natgas", "e107c359d2fde668"))


def load_risks():
    brent, wti, gas = prices()
    oil = (brent / wti).dropna()
    return [np.log(x).diff().pow(2).rolling(10).mean().pow(.5) for x in (oil, gas)]


def reserve(c, risk, mode="M", delay=7, scale=1, floor=0):
    if delay < 1:
        raise ValueError("Price information must be lagged")
    dates = c.index - pd.DateOffset(months=6) if mode == "P" else c.index
    cut = dates - pd.Timedelta(days=delay)
    summer = dates.month.isin(range(4, 11))
    oil = np.where(summer, .60, .85)
    gas = .90 - oil
    if mode == "constant":
        oil = (.90*c[OIL].sum(axis=1)/c[OIL+GAS].sum(axis=1)).to_numpy()
        gas = .90 - oil
    if mode != "V":
        for mass, vol, threshold in zip([oil, gas], risk, [.03, .05]):
            observed = vol.reindex(cut, method="ffill").to_numpy()
            limit = threshold * scale
            mass *= np.maximum(floor, limit / np.maximum(limit, observed))
    if mode == "N":
        perm = np.random.default_rng(20261223).permutation(len(c))
        oil, gas, summer = oil[perm], gas[perm], summer[perm]
    other = c.columns.difference(OIL+GAS)
    w = c.copy()
    for names, total in [(OIL, oil), (other, 1-oil-gas)]:
        w[names] = c[names].mul(total / c[names].sum(axis=1), axis=0)
    if mode == "constant":
        w[GAS] = c[GAS].mul(gas / c[GAS].sum(axis=1), axis=0)
    else:
        w["C5ngsum"] = gas * summer
        w["C5ng"] = gas * ~summer
    return w


def main():
    check(HERE / "RESERVE_PRECOMMIT.md", SEAL)
    r, _, c, frozen = inputs()
    risk = load_risks()
    books = {k: reserve(c, risk, mode=k) for k in ["M", "V", "P", "N", "constant"]}
    books.update(lag14=reserve(c, risk, delay=14), low=reserve(c, risk, scale=.75),
                 high=reserve(c, risk, scale=1.25))
    result = evaluate(r, {"C": c, **books})
    result["identity"] = float(abs(frozen - net(r, c)[0]).max())
    result["pass"] = all(result["gates"].values())
    after = r.index >= SPLIT
    result["ci975"] = paired(net(r, books["M"])[0][after], net(r, c)[0][after], 21, alpha=.025)
    out = json.dumps(result, indent=2, allow_nan=False)
    (HERE / "reserve.json").write_text(out + "\n")
    print(out)


if __name__ == "__main__":
    main()
