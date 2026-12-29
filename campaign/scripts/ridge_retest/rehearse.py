"""Exercise the portfolio engine with real past sessions, without live inputs or outputs."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from ..ridge_auction import screen
from . import audit, engine, rule


def run(data):
    p, events, rates, response, bars = screen.inputs(data)
    dates = screen.CLOCK[-252:]
    expected = dict(rule.proposals(p, response, bars))[audit.PICK]
    observed = engine.weights(p, events, bars)[0][-1]
    pd.testing.assert_frame_equal(observed, expected, check_exact=True)
    # No date changes to prices, ex-dates, payment dates or Treasury observations.
    # Exercise the real liquidation boundary without invoking or advancing replay.
    history = None
    with patch.object(engine, "CLOCK", dates):
        for n in (1, 251, 252):
            end = dates[n - 1]
            info, net = engine.evaluate(
                p.loc[:end],
                {k: v for k, v in events.items() if k <= end},
                rates.loc[: end - pd.Timedelta(days=2)],
                [b.loc[:end] for b in bars],
                dates[:n],
            )
            json.dumps(info, allow_nan=False)
            terminal = n == 252
            if any((k in info) != terminal for k in ("screen", "intervals")):
                raise ValueError("Incorrect reporting boundary")
            for book in engine.BOOKS:
                for case in engine.replay.SCENARIOS:
                    if ("cagr" in info["books"][book][case]) != terminal:
                        raise ValueError("Incorrect metric boundary")
            if history is not None:
                pd.testing.assert_frame_equal(
                    history, net.iloc[: len(history)], check_exact=True, check_freq=False
                )
            history = net
            print(n, "development sessions verified", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("inputs", type=Path)
    run(cli.parse_args().inputs)
