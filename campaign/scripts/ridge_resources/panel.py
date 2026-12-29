"""Locked global panel with two commodity trusts. No prospective observations."""

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from ..ridge_global import panel as global_panel
from ..ridge_global.rule import COUNTRY
from ..ridge_transfer import check_increment, increment, model

CLOCK, HISTORY, DECISIONS = global_panel.CLOCK, global_panel.HISTORY, global_panel.DECISIONS
DIGESTS = {
    "SLV": "5e90375665f707ca85dab1f29f4fba4a4fc5e201c7020f9f1e4e9504683fdd5b",
    "GSG": "d1c6709f2784365f454b77fb5da87339825d93b194424d9f2ea277a68dd6b397",
}
ASSETS = global_panel.ASSETS + list(DIGESTS)
EXTRA = list(DIGESTS) + COUNTRY


def resources():
    prices, volumes = pd.DataFrame(index=HISTORY), pd.DataFrame(index=HISTORY)
    for ticker, digest in DIGESTS.items():
        path = etf.ETF_DIR / (ticker + ".csv")
        if etf.digest(path) != digest:
            raise ValueError("Unexpected commodity input " + ticker)
        frame = pd.read_csv(path, parse_dates=["date"], index_col="date").loc[
            HISTORY[0] : HISTORY[-1]
        ]
        if list(frame) != ["open", "high", "low", "close", "vol"] or not frame.index.equals(
            HISTORY
        ):
            raise ValueError("Archive calendar or schema changed")
        etf.validate(frame)
        if (frame.high < frame[["open", "close", "low"]].max(axis=1)).any() or (
            frame.low > frame[["open", "close"]].min(axis=1)
        ).any():
            raise ValueError("Invalid high or low")
        prices[ticker], volumes[ticker] = frame.close, frame.vol
    return prices, volumes


def read(core, cash):
    p, v, base, ref, e, y = global_panel.read(core, cash)
    price, volume = resources()
    p = p.join(price, validate="one_to_one")[ASSETS]
    v = v.join(volume, validate="one_to_one")
    original = {d: [row for row in events if row[0] in etf.TRADED] for d, events in e.items()}
    # Recompute only on the common prefix, including the cash labels. Verify
    # the 42-session model independently on this shorter history.
    child = dict(increment.proposals(p, original, base))["difference_42_free"]
    xs, labels = model.observations(p, original, base, 42)
    state, _ = check_increment._refit(xs["state"], labels, 42)
    reduced, _ = check_increment._refit(xs["price"], labels, 42)
    expected = check_increment._transfer(base.loc[CLOCK].to_numpy(), state, reduced, "difference")
    np.testing.assert_allclose(child.loc[CLOCK], expected, atol=1e-12, rtol=0)
    pd.testing.assert_frame_equal(child.iloc[:507], base.iloc[:507], check_exact=True)
    return p, v, {"reference": ref, "retest": base, "increment": child}, e, y
