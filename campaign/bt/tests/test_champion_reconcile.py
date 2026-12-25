"""Offline execution checks using the actual archive, without a performance test."""
import pandas as pd
import pytest

from scripts import champion_etf as trial, champion_forward as forward, etf_dollar
from scripts.champion_reconcile import reconcile


@pytest.mark.parametrize("book,band,bps,lag", [
    ("v2", .08, 7, 1), ("reference", 0, 14, 2), ("dollar", .08, 7, 1)])
def test_replay_across_smh_split(book, band, bps, lag):
    start, stop = "2023-04-03", "2023-06-30"
    p = trial.read_prices(end=pd.Timestamp(stop))
    w = {"v2": forward.targets, "reference": lambda x: trial.signals(x, baseline=True),
         "dollar": etf_dollar.targets}[book](p)
    args = dict(band=band, bps=bps, lag=lag)
    d, orders = trial.simulate(p, w, start, stop, {}, **args)

    def audit():
        return reconcile(p, w, start, stop, {}, d, orders, book=book, **args)

    stats = audit()
    assert stats["sessions"] == len(d)
    assert stats["orders"] == len(orders) > 0
    assert stats["max_abs_return_error"] < 1e-12

    for frame, field in [(d, "ret"), (d, "cash"), (d, "SMH"), (orders, "cost"),
                         (orders, "shares_filled"), (orders, "buy_limit")]:
        original = frame.at[frame.index[0], field]
        frame.at[frame.index[0], field] += 1
        with pytest.raises(AssertionError, match=field):
            audit()
        frame.at[frame.index[0], field] = original

    w.at[orders.signal.iloc[0], "QQQ"] += .001
    with pytest.raises(AssertionError, match="Signal"):
        audit()
