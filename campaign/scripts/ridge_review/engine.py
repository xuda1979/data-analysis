"""Evaluate the additional matched cohort with fresh cash on every book."""

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs
from ..champion_reconcile import reconcile
from ..ridge import model, replay
from ..ridge_memory import independent as check_memory
from ..ridge_memory import rule as memory
from ..ridge_rotation import cents
from ..ridge_rotation import rule as rotation
from . import independent, pennies, rule, stats

# December 28 is a warmup observation for these three fresh accounts only.
ALL = etf_inputs.sessions("2026-12-28", "2027-12-29")
CLOCK = ALL[1:]
BOOKS = ["reference", "memory", "response"]


def evaluate(p, events, rates, clock, *, development):
    expected = (
        etf_inputs.sessions("2017-01-03", etf.LAST_TEST) if development else CLOCK[: len(clock)]
    )
    if clock.empty or not clock.equals(expected) or not p.loc[clock[0] :].index.equals(clock):
        raise ValueError("Unexpected Response window")
    # The original cohort checks the underlying Ridge and Rotation layers up
    # through its last observation, the last possible signal for Response.
    base = rotation.targets(p, model.guard(p, events, model.ridge(p)))
    current = memory.targets(p, base)
    new = rule.targets(p, current)
    report = {
        "memory_targets": check_memory.verify(p, base, current),
        "response_targets": independent.verify(p, current, new),
        "books": {},
    }
    net = pd.DataFrame(index=clock)
    closed = development or len(clock) == 252
    for name, w in zip(BOOKS, [etf.signals(p, baseline=True), current, new]):
        results = report["books"][name] = {}
        for label, options in replay.SCENARIOS.items():
            opts = {"band": 0.0 if name == "reference" else 0.08, "liquidate": closed, **options}
            args = p, w, clock[0], clock[-1], events
            daily, orders = etf.simulate(*args, **opts)
            audit = reconcile(
                *args, daily, orders, book=name if name == "reference" else None, **opts
            )
            if development:
                changed = cents.verify_limits(p, w, daily, orders, **opts)["changed_buy_limits"]
            else:
                changed = pennies.verify(p, w, daily, orders, **opts)
            audit["changed_buy_limits"] = changed
            row = results[label] = {"audit": audit, "costs": float(daily.cost.sum())}
            if closed:
                row.update(etf.measures(daily, rates))
            if label == "standard":
                net[name] = daily.ret
    if development:
        for filename, name in (("ETF", "reference"), ("MEMORY", "memory")):
            archive = pd.read_csv(
                replay.RESULTS / (filename + "_development.csv"),
                index_col="date",
                parse_dates=True,
                float_precision="round_trip",
            )
            pd.testing.assert_index_equal(net.index, archive.index, check_names=False)
            np.testing.assert_allclose(net[name], archive[name], rtol=0, atol=1e-14)
    elif closed:
        report["screen"] = etf.screen(
            report["books"]["response"]["standard"], report["books"]["reference"]["standard"]
        )
        report["intervals"] = stats.estimates(net, rates, "response", 21)
    net.index.name = "date"
    return report, net
