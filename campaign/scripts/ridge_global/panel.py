"""Read only the pre-extension country archive and dated payments on the common clock."""

from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs
from ..ridge_auction import screen
from ..ridge_retest import engine, replay
from . import rule

HERE = Path(__file__).resolve().parent
ASSETS = etf.TRADED + rule.EXTRA
HISTORY = etf_inputs.sessions("2015-01-02", etf.CUTOFF)
CLOCK = etf_inputs.sessions("2017-01-03", etf.CUTOFF)
DECISIONS = HISTORY[HISTORY >= rule.FIRST]
PINS = {
    name: checksum
    for checksum, name in (r.split("  ") for r in (HERE / "INPUTS.sha256").read_text().splitlines())
}


def countries():
    if len(HISTORY) != 2931 or len(CLOCK) != 2427 or not DECISIONS[3:].equals(CLOCK):
        raise ValueError("Fixed window changed")
    prices = pd.DataFrame(index=HISTORY)
    volumes = pd.DataFrame(index=HISTORY)
    for s in rule.EXTRA:
        path = etf.ETF_DIR / (s + ".csv")
        if etf.digest(path) != PINS[path.name]:
            raise ValueError("Unexpected country input " + s)
        raw = pd.read_csv(path, index_col="date", parse_dates=True).loc[HISTORY[0] : HISTORY[-1]]
        if not raw.index.equals(HISTORY):
            raise ValueError("Incomplete country calendar")
        prices[s] = raw.close
        if s in rule.COUNTRY:
            volumes[s] = raw.vol
    for frame in prices, volumes:
        etf.validate(frame)
    return prices, volumes


def distributions(path, check=True):
    if check and etf.digest(path) != PINS["international.csv"]:
        raise ValueError("Distribution vintage changed")
    data = pd.read_csv(path, parse_dates=["ex_date", "pay_date"])
    if (
        list(data) != ["ex_date", "pay_date", "symbol", "amount"]
        or len(data) != 280
        or set(data.symbol) != set(rule.EXTRA)
        or not data.ex_date.isin(CLOCK).all()
        or data.isna().any().any()
        or data.duplicated(["symbol", "ex_date"]).any()
        or (data.pay_date < data.ex_date).any()
        or not np.isfinite(data.amount).all()
        or (data.amount <= 0).any()
    ):
        raise ValueError("Invalid ex-date, payment date or cash amount")
    return data


def joined(events, records):
    out = {d: list(items) for d, items in events.items() if d <= CLOCK[-1]}
    for d, pay, symbol, amount in records.itertuples(index=False, name=None):
        out.setdefault(d, []).append((symbol, pay, amount))
    return out


def read(root, actions):
    replay.check_code()
    prices, volumes = countries()
    records = distributions(actions)
    # Validate the frozen vintage and construct the earlier prefix before fitting Retest.
    p, e, y, _, b = screen.inputs(root)
    p = p.loc[: etf.CUTOFF]
    e = {d: items for d, items in e.items() if d <= etf.CUTOFF}
    y = y.loc[: etf.CUTOFF - pd.Timedelta(days=2)]
    b = [x.loc[: etf.CUTOFF] for x in b]
    targets, _ = engine.weights(p, e, b)
    x = p.loc[HISTORY].join(prices, validate="one_to_one")
    etf.validate(x)
    return x, volumes, targets[2].loc[DECISIONS], targets[0].loc[DECISIONS], joined(e, records), y
