"""One prospective comparison with its own cash ledgers and fixed dates."""

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..champion_reconcile import reconcile
from ..ridge import independent as check_ridge
from ..ridge import model, replay
from ..ridge_auction import independent as direct
from ..ridge_memory import independent as check_memory
from ..ridge_memory import rule as memory
from ..ridge_review import independent as check_response
from ..ridge_review import pennies
from ..ridge_review import rule as response
from ..ridge_rotation import intervals
from ..ridge_rotation import rule as rotation
from ..ridge_rotation import verify as check_rotation
from . import audit, bars, independent, rule

WARMUP = 3  # Both T-1 and T-2 decisions must occur after registration.
CLOCK = bars.DATES[WARMUP:]
BOOKS = ["reference", "response", "retest"]


def weights(p, e, ohlc):
    ridge = model.ridge(p)
    guard = model.guard(p, e, ridge)
    base = rotation.targets(p, guard)
    prior = memory.targets(p, base)
    w = response.targets(p, prior)
    source = rule.auction(p, w, ohlc)
    candidate = rule.overlay(source, rule.pressure(ohlc, "open", 42), "rotation")
    # Rebuild the auction parent and the new transfer independently.
    other = audit.parent(p, w, ohlc)
    audits = {
        "guard_error": check_ridge.verify_overlay(p, e, ridge, guard),
        "rotation": check_rotation.verify(p, guard, base),
        "memory": check_memory.verify(p, base, prior),
        "response": check_response.verify(p, prior, w),
        "auction_error": direct.check(source, other),
        "retest_error": direct.check(candidate, independent.recompute(ohlc, other, audit.PICK)),
    }
    # The Ridge verifier requires the full archive. Shorter development
    # prefixes are exercised only by the offline regression rehearsal.
    if p.index[-1] >= etf.LAST_TEST:
        audits["ridge"] = check_ridge.verify(p, ridge, {h: model.forecasts(p, h) for h in (5, 21)})
    x = candidate.loc[direct.FIRST :].to_numpy()
    if not np.isfinite(x).all() or x.min() < 0 or x.sum(axis=1).max() > 0.95 + 1e-12:
        raise ValueError("Bad candidate exposure")
    return [etf.signals(p, baseline=True), w, candidate], audits


def uncertainty(net, y):
    if list(net) != BOOKS or not net.index.equals(CLOCK):
        raise ValueError("Expected the three complete matched ledgers")
    out = []
    for block in (21, 63):
        row = intervals.estimates(net.rename(columns={"response": "guard"}), y, "retest", block)
        row["response"] = row.pop("guard")
        out.append(row)
    return out


def evaluate(p, e, y, ohlc, clock):
    if (
        clock.empty
        or not clock.equals(CLOCK[: len(clock)])
        or not p.loc[CLOCK[0] :].index.equals(clock)
    ):
        raise ValueError("Unexpected Retest window")
    targets, checks = weights(p, e, ohlc)
    books = {}
    net = pd.DataFrame(index=clock)
    terminal = len(clock) == 252
    for name, target in zip(BOOKS, targets, strict=True):
        results = books[name] = {}
        for case, options in replay.SCENARIOS.items():
            opts = {"band": 0.0 if name == "reference" else 0.08, "liquidate": terminal, **options}
            args = p, target, clock[0], clock[-1], e
            daily, orders = etf.simulate(*args, **opts)
            info = reconcile(
                *args, daily, orders, book="reference" if name == "reference" else None, **opts
            )
            info["changed_buy_limits"] = pennies.verify(p, target, daily, orders, **opts)
            row = results[case] = {"audit": info, "costs": float(daily.cost.sum())}
            if case == "standard":
                net[name] = daily.ret
            if terminal:
                row.update(etf.measures(daily, y))
    net.index.name = "date"
    report = {"signals": checks, "books": books}
    if terminal:
        report["screen"] = etf.screen(books["retest"]["standard"], books["reference"]["standard"])
        report["intervals"] = uncertainty(net, y)
    return report, net
