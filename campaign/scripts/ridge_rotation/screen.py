"""Development only. Replay every alternative using the registered simulator."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from .. import champion_etf as trial
from .. import etf_inputs
from ..ridge import model, replay
from .experiments import family


def simulate(spec):
    name, w, prices, events, rates = spec
    rows = []
    for case, options in replay.SCENARIOS.items():
        daily, _ = trial.simulate(
            prices,
            w,
            "2017-01-03",
            trial.LAST_TEST,
            events,
            band=0.0 if name == "reference" else 0.08,
            **options,
        )
        m = trial.measures(daily, rates)
        if case == "standard":
            returns = daily.ret
        row = {"name": name, "case": case}
        for key in ("cagr", "drawdown", "excess_sharpe", "zero_sharpe", "turnover_252"):
            row[key] = m[key]
        for tag, part in (("early", daily.loc[:"2020"]), ("late", daily.loc["2021":])):
            row[tag + "_cagr"] = trial.measures(part, rates)["cagr"]
        rows.append(row)
    return rows, returns


def run(paths, output, jobs):
    replay.verify_code()
    p, events, rates, _ = etf_inputs.load(*paths, etf_inputs.CALENDAR[:0])
    guard = model.guard(p, events, model.ridge(p))
    rules = [("reference", trial.signals(p, baseline=True)), ("guard", guard)]
    rules.extend(family(p, events, guard))
    if len(rules) != 62 or len(dict(rules)) != 62:
        raise ValueError("Incomplete or duplicated family")
    output.mkdir(parents=True, exist_ok=False)
    rows, net = [], {}
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        work = ((k, v, p, events, rates) for k, v in rules)
        for result, returns in pool.map(simulate, work):
            rows.extend(result)
            net[result[0]["name"]] = returns
    pd.DataFrame(rows).to_csv(output / "search.csv", index=False, float_format="%.12g")
    pd.DataFrame(net).to_csv(output / "family.csv", float_format="%.17g")
    print(len(rules), "books including two controls,", len(rows), "scenarios")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("extension", "distributions", "rates", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    run((args.extension, args.distributions, args.rates), args.output, args.jobs)
