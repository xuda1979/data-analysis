"""Reconstruct both lagged examples and all 32 second-stage target histories."""

from collections import deque
from decimal import Decimal

import numpy as np

from . import rule

BASE = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
MARKETS = ["EWG", "EWP", "EWL", "EWU", "EWT", "EWY", "EWS", "FXI", "EWZ", "EWW"]
REGION = np.repeat(np.arange(3), [4, 4, 2])
FUNDING = ("cash", "rotate")


def _examples(p, events):
    """A pair is dated by the later exit. No entitlement on the purchase date."""
    tickers = MARKETS + ["SMH", "QQQ"]
    prices = p.loc["2017-01-03":, tickers]
    marks = prices.to_numpy(dtype=float)
    payouts = np.zeros_like(marks)
    for day, actions in events.items():
        if day not in prices.index:
            continue
        for symbol, _, cash in actions:
            if symbol in tickers:
                payouts[prices.index.get_loc(day), tickers.index(symbol)] += cash
    # Axes are maturity, market, funding method and entry lag.
    values = np.full((len(prices), 10, 2, 2), np.nan)
    fee = 7 / 10000
    for origin in range(len(prices) - 12):
        valid = np.ones(10, dtype=bool)
        for slot, lag in enumerate((1, 2)):
            buy = origin + lag
            exit_day = buy + 10
            cap = np.array([int(Decimal(str(x)) * 103) / 100 for x in marks[buy - 1, :10]])
            valid &= marks[buy, :10] < cap
            income = payouts[buy + 1 : exit_day + 1].sum(axis=0)
            gain = marks[exit_day] - marks[buy] + income
            expense = fee * (marks[buy, :10] + marks[exit_day, :10])
            capital = marks[buy, :10] * (1 + fee)
            net = (gain[:10] - expense) / capital
            hurdle = (gain[-2:] / marks[buy, -2:]).mean() + 2 * fee
            values[origin + 12, :, 0, slot] = net
            values[origin + 12, :, 1, slot] = net - hurdle
        values[origin + 12, ~valid] = np.nan
    return prices.index, values


def _compare_labels(clock, pairs, labels):
    error = 0.0
    if set(labels) != set(FUNDING):
        raise ValueError("Unexpected funding labels")
    for mode, name in enumerate(FUNDING):
        if len(labels[name]) != 2:
            raise ValueError("Expected two entry delays")
        for lag, actual in enumerate(labels[name]):
            if not actual.index.equals(clock) or list(actual) != MARKETS:
                raise ValueError("Incorrect label grid")
            expected = pairs[:, :, mode, lag]
            got = actual.to_numpy(dtype=float)
            np.testing.assert_allclose(expected, got, rtol=0, atol=1e-12, equal_nan=True)
            error = max(error, float(np.nanmax(np.abs(expected - got))))
    return error


def _gates(actions, pairs, offset):
    """Use a FIFO of mature observations. No recommendation enters immediately."""
    bucket = deque()
    flags = np.zeros((len(actions), 10, 2, 2), dtype=bool)
    own_count = np.zeros(10, dtype=int)
    own_total = np.zeros((10, 2, 2))
    added = 0
    for t in range(len(actions)):
        maturity = t - offset
        if maturity >= 12 and (t - 12) % 5 == 0:
            for market in np.flatnonzero(actions[t - 12] > 0):
                example = pairs[maturity, market]
                if not np.isfinite(example).all():
                    continue
                added += 1
                bucket.append((t, market, example))
                own_total[market] += example
                own_count[market] += 1
        while bucket and t - bucket[0][0] >= 504:
            _, market, example = bucket.popleft()
            own_total[market] -= example
            own_count[market] -= 1
        if t % 5:
            flags[t] = flags[t - 1]
            continue
        for market in range(10):
            for source, members in enumerate(([market], np.flatnonzero(REGION != REGION[market]))):
                count = own_count[members].sum()
                if count >= 8:
                    mean = own_total[members].sum(axis=0) / count
                    flags[t, market, :, source] = (mean > 0).all(axis=1)
    return flags, added


def _finance(start, weights, rotation):
    """Budget and transfers use the current Retest weights, even between refreshes."""
    out = np.zeros((len(start), 16))
    out[:, :5] = start
    if rotation:
        risk = start[:, 0] + start[:, 1]
        out[:, 5:15] = weights * np.minimum(risk * 0.30, 0.15)[:, None]
        active = risk > 0
        share = start[active, :2] / risk[active, None]
        out[active, :2] -= share * out[active, 5:15].sum(axis=1)[:, None]
    else:
        budget = np.clip(0.95 - start.sum(axis=1), 0, 0.15)
        out[:, 5:15] = weights * budget[:, None]
    return out


def verify(p, v, base, e, trials, labels=None):
    """Recompute labels and gates independently. Optionally compare the raw label arrays."""
    clock, pairs = _examples(p, e)
    dates = p.loc["2016-12-28":].index
    offset = dates.get_loc(clock[0])
    if not dates[offset:].equals(clock) or list(base) != BASE or not v.index.equals(p.index):
        raise ValueError("Unexpected history for second stage")
    held = base.loc[dates].to_numpy(dtype=float)
    errors = {}
    count = 0
    for n in (42, 126):
        signals, _ = rule.features(p, n)
        for family, score in signals.items():
            initial = rule.allocate(p, v, score)
            if not initial.index.equals(dates) or list(initial) != MARKETS:
                raise ValueError("Unexpected first-stage recommendations")
            weights = initial.to_numpy(dtype=float)
            flags, examples = _gates(weights, pairs, offset)
            count += examples
            for mode, funding in enumerate(FUNDING):
                for source, group in enumerate(("own", "external")):
                    name = f"{family}_{n}_{funding}_{group}"
                    candidate = trials[name]
                    if list(candidate) != BASE + MARKETS + ["IEF"] or not candidate.index.equals(
                        dates
                    ):
                        raise ValueError("Unexpected trial grid for " + name)
                    approved = weights * flags[:, :, mode, source]
                    target = _finance(held, approved, mode == 1)
                    difference = np.abs(target - candidate.to_numpy(dtype=float))
                    high = float(difference.max())
                    if not np.isfinite(high) or high > 1e-8:
                        i, j = np.unravel_index(np.argmax(difference), difference.shape)
                        raise ValueError(f"Mismatch in {name} on {dates[i]} {candidate.columns[j]}")
                    errors[name] = high
    if set(errors) != set(trials) or len(errors) != 32:
        raise ValueError("Incomplete or unexpected trial family")
    result = {
        "rules": len(errors),
        "dates": len(dates),
        "target_rows": len(errors) * len(dates),
        "mature_recommendations": count,
        "max_abs_error": max(errors.values()),
    }
    if labels is not None:
        result["max_label_error"] = _compare_labels(clock, pairs, labels)
    return result
