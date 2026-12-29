"""Rebuild resource targets directly from dated changes and individual refresh windows."""

import numpy as np

from ..ridge_global.panel import CLOCK, DECISIONS, HISTORY

ORIGINAL = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
COUNTRIES = ["EWG", "EWP", "EWL", "EWU", "EWT", "EWY", "EWS", "FXI", "EWZ", "EWW"]
FUNDS = ["SLV", "GSG"]
COLUMNS = ORIGINAL + COUNTRIES + ["IEF"] + FUNDS
CHOICES = FUNDS + COUNTRIES
SIGNALS = ("trend", "hedge", "relay")
TOL = 1e-12


def _changes(p, volume, events):
    if (
        not p.index.equals(HISTORY)
        or not volume.index.equals(HISTORY)
        or not p.columns.is_unique
        or list(volume) != COUNTRIES + FUNDS
    ):
        raise ValueError("Unexpected history or trading volume universe")
    prices = p[COLUMNS].to_numpy(dtype=float)
    dollars = (volume[CHOICES] * p[CHOICES]).to_numpy(dtype=float)
    for arr in (prices, dollars):
        if not np.isfinite(arr).all() or (arr <= 0).any():
            raise ValueError("Invalid close or dollar turnover")
    # The first observed change starts at the Dec 30, 2016 close.
    observed = prices[-len(CLOCK) - 1 :]
    amounts = np.diff(observed, axis=0)
    for day, entries in events.items():
        i = CLOCK.get_loc(day)
        for ticker, _, cash in entries:
            amounts[i, COLUMNS.index(ticker)] += cash
    return amounts / observed[:-1], dollars[-len(CLOCK) :]


def _evidence(rows):
    risk = rows[:, 0] + rows[:, 1]
    defense = rows[:, 2] + rows[:, 3]
    breadth = rows[:, 5:15].sum(axis=1)
    changes = rows[:, [COLUMNS.index(s) for s in CHOICES]]
    center = changes.sum(axis=0) / len(changes)
    sigma = np.linalg.norm(changes - center, axis=0) / np.sqrt(len(changes) - 1)
    if not np.isfinite(sigma).all() or (sigma <= 0).any():
        raise ValueError("Constant or missing return window")

    def conditional(mask):
        idx = np.flatnonzero(mask)
        if len(idx) < 5:
            return np.zeros(len(CHOICES))
        return changes[idx].sum(axis=0) / (sigma * np.sqrt(len(idx)))

    trend = center * np.sqrt(len(changes)) / sigma
    shock = conditional((risk < 0) & (defense < 0))
    lagged = conditional(np.r_[False, breadth[:-1] > 0])
    return sigma, (trend, (trend + shock) / 2, (trend + lagged) / 2)


def _sleeves(returns, dollars, n):
    options = {
        (scope, signal): np.zeros((len(DECISIONS), len(COLUMNS)))
        for scope in ("real", "world")
        for signal in SIGNALS
    }
    threshold = np.array([20e6, 5e6] + [20e6] * len(COUNTRIES))
    for t in range(0, len(CLOCK), 5):
        if t + 1 < n:
            continue
        sigma, scores = _evidence(returns[t + 1 - n : t + 1])
        # Twenty-one prior trading days. Today's turnover cannot affect this ranking.
        median = np.sort(dollars[t - 21 : t], axis=0)[10]
        eligible = (scores[0] > 0) & (median >= threshold)
        for signal, score in zip(SIGNALS, scores, strict=True):
            order = sorted(np.flatnonzero(eligible & (score > 0)), key=lambda j: -score[j])
            for scope, size in (("real", 2), ("world", len(CHOICES))):
                ranked = [j for j in order if j < size]
                for j in ranked[:2]:
                    amount = 0.075 * min(1.0, score[j] / 2) * min(1.0, 0.01 / sigma[j])
                    col = COLUMNS.index(CHOICES[j])
                    options[scope, signal][t + 3 : t + 8, col] = amount
    return options


def _fund(base, sleeve, mode):
    # The parent changes daily even when the proposed sleeve stays unchanged.
    total = sleeve.sum(axis=1)
    if mode == "replace":
        result = sleeve.copy()
        result[:, :5] = base * ((0.95 - total) / 0.95)[:, None]
    else:
        available = (0.95 - base.sum(axis=1)).clip(min=0)
        factor = np.ones_like(total)
        limited = total > available
        factor[limited] = available[limited] / total[limited]
        result = sleeve * factor[:, None]
        result[:, :5] = base
    return result


def verify(p, volume, events, parents, trials):
    """Verify the complete 48-rule family, including its three pre-start decisions."""
    if set(parents) != {"retest", "increment"} or len(trials) != 48:
        raise ValueError("Missing parents or incomplete resource trial family")
    for parent in parents.values():
        if not parent.index.equals(DECISIONS) or list(parent) != ORIGINAL:
            raise ValueError("Unexpected parent targets")
    returns, dollars = _changes(p, volume, events)
    errors = {}
    for n in (63, 126):
        for (scope, signal), sleeve in _sleeves(returns, dollars, n).items():
            for name, parent in parents.items():
                base = parent.to_numpy(dtype=float)
                for mode in ("spare", "replace"):
                    key = f"{name}_{scope}_{signal}_{n}_{mode}"
                    frame = trials[key]
                    if not frame.index.equals(DECISIONS) or list(frame) != COLUMNS:
                        raise ValueError(f"Incorrect target panel {key}")
                    actual = frame.to_numpy(dtype=float)
                    if (
                        not np.isfinite(actual).all()
                        or (actual < 0).any()
                        or (actual.sum(axis=1) > 0.95 + TOL).any()
                    ):
                        raise ValueError(f"Invalid positions {key}")
                    expected = _fund(base, sleeve, mode)
                    np.testing.assert_array_equal(actual[:3], expected[:3], err_msg=key)
                    np.testing.assert_allclose(actual, expected, atol=TOL, rtol=0, err_msg=key)
                    errors[key] = float(np.max(np.abs(actual - expected)))
    if set(errors) != set(trials):
        raise ValueError("Unexpected resource rules")
    return {
        "target_rows": len(DECISIONS) * len(errors),
        "max_weight_error": max(errors.values()),
        "by_rule": errors,
    }
