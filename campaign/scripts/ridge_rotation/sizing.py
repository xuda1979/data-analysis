"""Development sensitivity to the size of the cash account at standard costs."""

import argparse
from pathlib import Path

import pandas as pd

from .. import champion_etf as trial
from .. import etf_inputs
from ..champion_reconcile import reconcile
from ..ridge import model
from . import cents, replay, rule, verify


def compare(paths):
    replay.check_code()
    p, events, rates, _ = etf_inputs.load(*paths, etf_inputs.CALENDAR[:0])
    guard = model.guard(p, events, model.ridge(p))
    rotation = rule.targets(p, guard)
    verify.verify(p, guard, rotation)
    books = {"reference": trial.signals(p, baseline=True), "guard": guard, "rotation": rotation}
    for capital in (10_000, 100_000, 1_000_000):
        for name, w in books.items():
            args = p, w, "2017-01-03", trial.LAST_TEST, events
            config = {"capital": capital, "band": 0.0 if name == "reference" else 0.08}
            d, orders = trial.simulate(*args, **config)
            audit = reconcile(*args, d, orders, **config)
            exact = cents.verify_limits(p, w, d, orders, **config)
            metrics = trial.measures(d, rates)
            yield {
                "capital": capital,
                "name": name,
                **{
                    k: metrics[k]
                    for k in (
                        "cagr",
                        "drawdown",
                        "excess_sharpe",
                        "zero_sharpe",
                        "turnover_252",
                        "costs",
                        "min_cash",
                        "max_gross",
                    )
                },
                **audit,
                "changed_buy_limits": exact["changed_buy_limits"],
            }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "distributions", "rates"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    rows = list(compare((args.extension, args.distributions, args.rates)))
    print(pd.DataFrame(rows).to_csv(index=False, float_format="%.12g"), end="")
