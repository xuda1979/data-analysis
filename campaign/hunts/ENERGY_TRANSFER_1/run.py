"""Run from the repository root with python -m campaign.hunts.ENERGY_TRANSFER_1.run."""
import itertools
import json

import numpy as np
import pandas as pd

from .replay import HERE, ROOT, SPLIT, check, drag, evaluate, inputs, net, pinned, stats

SEAL = "afbfa08d824ccdd63ba786749fa70a713d2495a354fe0f4beecd73d9e34e3054"
OIL = ["brwt10", "brwt7", "brwt5"]
GAS = ["C5ng", "C5ngsum"]


def state(index, days=7):
    if days < 1:
        raise ValueError("Require a positive price delay")
    path = ROOT / "tools/quant/hedge_fund_strats/data_fred"

    def price(name, digest):
        x = pinned(path / f"{name}.csv", digest)
        return x[x > 0]

    oil = np.log((price("brent", "d976280fea7b31c1") /
                  price("wti_full", "b6a2341fada3232e")).dropna())
    gas = np.log(price("natgas", "e107c359d2fde668"))
    week = index.to_period("W-SUN")
    first = index[~week.duplicated()]
    cut = first - pd.Timedelta(days=days)

    def delayed(x):
        return x.reindex(cut, method="ffill").to_numpy()

    def risk(x, scale):
        rms = x.diff().pow(2).rolling(42).mean().pow(.5)
        return np.clip(delayed(rms) / scale, .4, 4)

    ratio = oil.diff(5).pow(2).rolling(63).mean() / (5 * oil.diff().pow(2).rolling(63).mean())
    summer = first.month.isin(range(4, 11))
    relative = risk(oil, .018) / (risk(gas, .032) * np.where(summer, 1, .75))
    return pd.DataFrame({"relative": relative, "rev": delayed((1-ratio).clip(.2, 1)),
                         "summer": summer}, index=first)


def allocate(c, fit, signals, floor, b, p, q, mix, control="M"):
    multiplier = signals.relative.to_numpy() ** p * (.6 / signals.rev.to_numpy()) ** q
    if control == "P":
        multiplier = 1 / multiplier
    elif control == "N":
        multiplier = np.random.default_rng(20261223).permutation(multiplier)
    elif control == "V":
        multiplier = np.ones_like(multiplier)
    elif control != "M":
        raise ValueError(control)
    odds = b * multiplier
    share = pd.Series(np.clip(odds/(1+odds), .10, .55), index=signals.index)
    share = share.reindex(c.index, method="ffill")
    summer = signals.summer.reindex(c.index, method="ffill")
    other = c.columns.difference(OIL + GAS)
    reserve = c[other].sum(axis=1).clip(lower=floor)
    target = c.copy()
    for block, mass in [(other, reserve), (OIL, (1-reserve)*(1-share))]:
        target[block] = c[block].mul(mass / c[block].sum(axis=1), axis=0)
    target["C5ngsum"] = (1-reserve)*share * summer * fit["C5ngsum"]/fit[GAS].sum()
    target["C5ng"] = (1-reserve)*share - target["C5ngsum"]
    return (1-mix)*c + mix*target


def choose(r, fit, c, signals):
    if max(r.index) >= SPLIT or max(signals.index) >= SPLIT:
        raise ValueError("Selection accepts training rows only")
    ref, fees = net(r, c)
    hurdle = max(.20, stats(ref)["ann"] - .0025)
    rows = []
    grid = itertools.product([0, .15, .25], [.35, .5, .7], [.5, 1], [0, .5, 1], [.5, .75, 1])
    for args in grid:
        y, cost = net(r, allocate(c, fit, signals, *args))
        s = dict(**stats(y), **drag(cost, fees))
        valid = (s["ann"] >= hurdle and s["negative_years"] == 0 and
                 s["mdd"] >= -.04 and s["extra_bp"] <= 50 and s["rolling_bp"] <= 75)
        rows.append(dict(zip(["floor", "b", "p", "q", "mix"], args), eligible=valid, **s))
    table = pd.DataFrame(rows).sort_values(["eligible", "sr", "ann"], ascending=False)
    return table, table.iloc[0, :5].tolist()


def main():
    check(HERE / "FINDINGS_PRECOMMIT.md", SEAL)
    r, fit, c, frozen = inputs()
    signals = state(r.index)
    train = r.index < SPLIT
    table, args = choose(r[train], fit, c[train], signals[signals.index < SPLIT])
    table.to_csv(HERE / "training.csv", float_format="%.10g", index=False)
    books = {k: allocate(c, fit, signals, *args, control=k) for k in ["M", "V", "P", "N"]}
    books["lag14"] = allocate(c, fit, state(r.index, 14), *args)
    result = evaluate(r, {"C": c, **books})
    result["eligible"] = int(table.eligible.sum())
    result["args"] = args
    result["identity"] = float(abs(frozen - net(r, c)[0]).max())
    result["pass"] = bool(result["eligible"] and all(result["gates"].values()))
    output = json.dumps(result, indent=2, allow_nan=False)
    (HERE / "results.json").write_text(output + "\n")
    print(output)


if __name__ == "__main__":
    main()
