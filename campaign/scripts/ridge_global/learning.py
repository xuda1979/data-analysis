"""Historical counterfactual features. Each label waits for the later sale close."""

import numpy as np
import pandas as pd

from . import rule
from .panel import CLOCK


def outcomes(prices, events):
    """Rows are maturity dates, never the dates of the recommendations."""
    names = rule.COUNTRY + rule.RISK
    p = prices.loc[prices.index >= CLOCK[0], names]
    cash = pd.DataFrame(0.0, index=p.index, columns=names)
    for d, group in events.items():
        if d in cash.index:
            for s, _, amount in group:
                if s in cash:
                    cash.at[d, s] += amount
    # Country funds have no in-window splits. The SMH comparator is quoted
    # in adjusted units on both sides of its split. It is a passive comparison.
    observed = p[rule.COUNTRY]
    rounded = (observed * 10_000_000).round()
    if (rounded - observed * 10_000_000).abs().max().max() > 1e-4:
        raise ValueError("Unexpected quote precision")
    limits = (rounded.astype(np.int64) * 103 // 10_000_000) / 100
    filled = observed < limits.shift(1)
    legacy = observed < np.floor(observed.shift(1) * 1.03 * 100) / 100
    if not filled.equals(legacy):
        raise ValueError("Review paired eligibility at a cent boundary")
    paired = (filled & filled.shift(1, fill_value=False)).shift(10, fill_value=False)
    income = cash.rolling(10).sum()
    buy = p.shift(10)
    gross = (p + income) / buy - 1
    country = ((p * (1 - 0.0007) + income) / (buy * (1 + 0.0007)) - 1)[rule.COUNTRY]
    rotation = country.sub(gross[rule.RISK].mean(axis=1) + 0.0014, axis=0)
    return {
        mode: (benefit.shift(1).where(paired), benefit.where(paired))
        for mode, benefit in (("cash", country), ("rotate", rotation))
    }


def veto(legs, pair, source):
    """Pool by source before testing both delays. Never recycle a rejected weight."""
    dates = legs.index[::5]
    observed = legs.loc[legs.index >= CLOCK[0]] > 0
    observed.loc[~observed.index.isin(dates)] = False
    recommendation = observed.shift(12, fill_value=False)
    allowed = pd.DataFrame(False, index=legs.index, columns=legs.columns)
    for region in rule.REGIONS.values():
        cols = [s for s in rule.COUNTRY if s not in region]
        passes = []
        for benefit in pair:
            records = benefit.where(recommendation)
            hits = records.notna().astype(int).rolling(504, min_periods=1).sum()
            total = records.fillna(0.0).rolling(504, min_periods=1).sum()
            if source == "external":
                flag = (hits[cols].sum(axis=1) >= 8) & (total[cols].sum(axis=1) > 0)
                passes.append(pd.DataFrame({s: flag for s in region}))
            elif source == "own":
                passes.append((hits[region] >= 8) & (total[region] > 0))
            else:
                raise ValueError(source)
        valid = passes[0] & passes[1]
        allowed.loc[valid.index, region] = valid
    return legs.where(rule.refresh(allowed), 0.0)


def proposals(p, v, base, e, omit=None):
    labels = outcomes(p, e)
    for n in (42, 126):
        scores, bond = rule.features(p, n)
        for name, score in scores.items():
            legs = rule.allocate(p, v, score, omit)
            for mode, pair in labels.items():
                for source in ("own", "external"):
                    filtered = veto(legs, pair, source)
                    yield f"{name}_{n}_{mode}_{source}", rule.fund(base, filtered, mode, bond * 0)
