"""Diagnostic only. Check whether finer published amounts for IEF change the decision."""

import argparse
from pathlib import Path

import pandas as pd

from .. import champion_etf as etf
from ..ridge import replay as ridge
from . import panel, study

ALT = "a8e54d76e4b2da6fd5f5c3f5eb47b0c10d735ea8e5e71b01418248edd8c6245a"


def compare(inputs, cash, alternative):
    if etf.digest(alternative) != ALT:
        raise ValueError("Changed IEF vintage")
    keys = ["symbol", "ex_date", "pay_date"]
    more = pd.read_csv(alternative, parse_dates=["ex_date", "pay_date"])
    original = panel.distributions(cash).query("symbol == 'IEF'")
    if len(original) != 115 or not more[keys].equals(original[keys].reset_index(drop=True)):
        raise ValueError("Changed IEF dates")
    diff = (original.amount.reset_index(drop=True) - more.amount).abs()
    if diff.max() > 0.000051:
        raise ValueError("IEF discrepancy exceeds the printed precision")
    print("Changed amounts", int((diff != 0).sum()), "Max absolute change", diff.max(), flush=True)
    p, v, base, ref, events, y = panel.read(inputs, cash)
    other = {d: [row for row in group if row[0] != "IEF"] for d, group in events.items()}
    books, _ = study.generate(p, v, base, ref)
    measure = study.assess(p[panel.ASSETS], panel.joined(other, more), y, v)
    rows = []
    for case, options in ridge.SCENARIOS.items():
        table, net = measure(books, case, **options)
        if case == "standard":
            standard = net
        rows.append(table)
    table = pd.concat(rows, ignore_index=True)
    decision = study.rank(table, standard)
    print("Eligible", decision["eligible"], "Highest standard", decision["highest_standard"])
    idx = ["name", "case"]
    recorded = pd.read_csv(
        study.RESULTS / "GLOBAL_search.csv", float_precision="round_trip"
    ).set_index(idx)
    delta = (table.set_index(idx) - recorded).abs()
    if not delta.index.equals(recorded.index):
        raise ValueError("Mismatched portfolios")
    print("Maximum absolute changes over all four settings")
    print(delta[study.FIELDS + ["orders", "fills"]].max().to_string())
    print("Settings with different order counts", int(delta.orders.ne(0).sum()))
    print("Settings with different fill counts", int(delta.fills.ne(0).sum()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "cash", "alternative"):
        parser.add_argument(key, type=Path)
    opts = parser.parse_args()
    compare(opts.inputs, opts.cash, opts.alternative)
