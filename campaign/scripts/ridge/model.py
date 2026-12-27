"""The registered Ridge allocation and its separately evaluated Guard extension."""
import numpy as np
import pandas as pd

from .. import etf_dollar
from ..champion_etf import LAST_TEST

OUTPUT = ["SMH", "QQQ", "GLD", "UUP"]
GROWTH = ["SMH", "QQQ"]
SECTORS = ["XLP", "XLV", "XLE"]


def forecasts(prices, horizon, *, annual=False):
    """Rolling forecasts with an embargo. No forward label ever enters a fit."""
    r = prices.pct_change(fill_method=None)
    vol = r.rolling(63).std()
    features = []
    for span in (5, 21, 126):
        change = prices.pct_change(span, fill_method=None)
        features.append((change / (vol * np.sqrt(span))).clip(-3, 3))
    features.append(np.log(r.rolling(10).std() / vol).clip(-2, 2))
    x = np.column_stack([a.to_numpy() for a in features])
    history = prices.loc[:LAST_TEST, OUTPUT]
    future = history.shift(-1-horizon) / history.shift(-1) - 1
    y = (future / (vol.loc[history.index, OUTPUT] * np.sqrt(horizon))).clip(-4, 4).to_numpy()
    result = np.zeros((len(prices), len(OUTPUT)))
    current = None
    # The forecast uses the entire pinned warmup. Fit first at index 1500,
    # then at the first close of each quarter (or October for the stress).
    for i in range(1500, len(prices)):
        period = min(prices.index[i], LAST_TEST).to_period("Y-SEP" if annual else "Q")
        if current != period:
            current = period
            stop = i - 1 - horizon  # exclusive, last training exit at i-1
            sample = x[stop-1260:stop]
            obs = y[stop-1260:stop]
            center, scale = sample.mean(axis=0), sample.std(axis=0)
            design = (sample - center) / scale
            beta = np.linalg.solve(design.T @ design + 1260 * np.eye(design.shape[1]),
                                   design.T @ (obs - obs.mean(axis=0)))
        result[i] = ((x[i] - center) / scale) @ beta
    return pd.DataFrame(result, index=prices.index, columns=OUTPUT).rolling(5).mean()


def ridge(p, *, annual=False):
    """Original private registration, defensive_bonds. No parameter changes."""
    w = etf_dollar.targets(p)
    prediction = (forecasts(p, 5, annual=annual) + forecasts(p, 21, annual=annual)) * .5
    scaled = w[OUTPUT] * (1 + prediction.clip(-.5, .5))
    budget = w[OUTPUT].sum(axis=1)
    w[OUTPUT] = scaled.mul(budget / scaled.sum(axis=1).replace(0, 1), axis=0)
    r = p.pct_change(fill_method=None)
    m = p.pct_change(63, fill_method=None)
    gap = .5 * (m.XLP + m.XLV - m.SMH - m.QQQ)
    spread = .5 * (r.XLP + r.XLV - r.SMH - r.QQQ)
    loss = (gap / (spread.rolling(63).std() * np.sqrt(63))).clip(0, 2) / 4
    lead = (m.XLP > m.XLE) & (m.XLV > m.XLE)
    cut = (loss * lead).rolling(5).mean()
    active = (gap > 0) & (m.TLT > 0)
    scale = (.12 / (r.TLT.rolling(21).std() * np.sqrt(252))).clip(upper=1)
    bond = .5 * (active * scale).rolling(5).mean()
    w[GROWTH] = w[GROWTH].mul(1 - cut, axis=0)
    w.TLT = w.UUP * bond
    w.UUP -= w.TLT
    return w


def bond_share(p, events, horizon=63):
    """Compare realized per-share price gains plus cash earned, without reinvestment."""
    funds = ["TLT", "UUP"]
    px = p[funds]
    income = pd.DataFrame(0., index=p.index, columns=funds)
    income.loc[:"2016-12-31"] = np.nan  # actions start January 2017
    for day, rows in events.items():
        if day in px.index:
            for symbol, _, amount in rows:
                if symbol in funds:
                    income.at[day, symbol] += amount
    daily = (px.diff() + income) / px.shift(1)
    gain = (px.diff(horizon) + income.rolling(horizon).sum()) / px.shift(horizon)
    spread = (daily.TLT - daily.UUP).rolling(horizon).std() * np.sqrt(horizon)
    edge = ((gain.TLT - gain.UUP) / spread).clip(0, 1)
    cap = (.12 / (daily.TLT.rolling(21).std() * np.sqrt(252))).clip(upper=1)
    return .5 * (edge * (gain.TLT > 0) * cap).rolling(5).mean()


def pullback(p, horizon=3):
    """Distinguish unusual stock losses from a joint decline across sectors."""
    r = p.pct_change(fill_method=None)
    moves = r.rolling(horizon).sum()
    # No shock-window returns enter the historical estimate.
    prior = r.shift(horizon).rolling(126)
    shock = moves < -np.sqrt(horizon) * prior.std()
    broad = shock[GROWTH + SECTORS].sum(axis=1) >= 3
    sector = r[SECTORS].mean(axis=1)
    factor = sector.shift(horizon).rolling(126)
    strength = {}
    for symbol in GROWTH:
        beta = factor.cov(r[symbol].shift(horizon)) / factor.var()
        var = prior.var()[symbol] - beta.pow(2) * factor.var()
        residual = beta * sector.rolling(horizon).sum() - moves[symbol]
        z = residual / np.sqrt(horizon * var.clip(lower=1e-12))
        up = p[symbol] > p[symbol].rolling(200).mean()
        eligible = up & (moves[symbol] < 0) & ~broad
        strength[symbol] = ((z - 1).clip(0, 1) * eligible).rolling(3).mean()
    return pd.DataFrame(strength), broad.rolling(3).mean() * .25


def guard(p, events, base):
    """One secondary rule. Only the baseline Ridge book supplies initial weights."""
    w = base.copy()
    indicator, cut = pullback(p)
    spare = (.95 - w.sum(axis=1)).clip(0, .10)
    w[GROWTH] += indicator.mul(.5 * spare, axis=0)
    before = w[GROWTH].sum(axis=1)
    w[GROWTH] = w[GROWTH].mul(1 - cut, axis=0)
    freed = before - w[GROWTH].sum(axis=1)
    w.GLD += freed * (p.GLD > p.GLD.shift(63))
    # Retain the Ridge bond split until a full dated income history is available.
    share = bond_share(p, events)
    funds = w.UUP + w.TLT
    w.TLT = (funds * share).where(share.notna(), base.TLT)
    w.UUP = (funds - w.TLT).where(share.notna(), base.UUP)
    return w
