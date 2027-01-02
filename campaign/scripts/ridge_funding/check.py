"""Recompute the funding overlays from trailing observations and passive shares."""

from math import ceil

import numpy as np

from ..ridge_global.panel import CLOCK, DECISIONS, HISTORY

EUROPE = ["EWG", "EWP", "EWL", "EWU"]
ASIA = ["EWT", "EWY", "EWS", "FXI"]
LATIN = ["EWZ", "EWW"]
DEFENSE = ["GLD", "TLT", "UUP"]
SYMBOLS = ["SMH", "QQQ"] + DEFENSE + EUROPE + ASIA + LATIN + ["IEF", "SLV", "GSG"]
TOL = 1e-12


def _panel(p, events):
    if not p.index.equals(HISTORY) or list(p) != SYMBOLS or not DECISIONS[3:].equals(CLOCK):
        raise ValueError("Expected the complete funding archive")
    marks = p.to_numpy(dtype=float)
    if not np.isfinite(marks).all() or marks.min() <= 0:
        raise ValueError("Invalid close")
    marks = marks[-len(CLOCK) - 1 :]
    cash = np.zeros_like(marks[1:])
    for date, actions in events.items():
        if date not in CLOCK:
            raise ValueError("Ex-date outside the study period")
        t = CLOCK.get_loc(date)
        for sym, pay, amount in actions:
            j = SYMBOLS.index(sym)
            if pay < date or not 0 < amount < np.inf or cash[t, j]:
                raise ValueError("Invalid distribution")
            cash[t, j] = amount
    moves = (marks[1:] + cash) / marks[:-1] - 1
    return marks, cash, moves


def _weights(frame):
    if not frame.index.equals(DECISIONS) or list(frame) != SYMBOLS:
        raise ValueError("Unaligned targets")
    w = frame.to_numpy(dtype=float)
    if not np.isfinite(w).all() or w.min() < 0 or w.sum(axis=1).max() > 0.95 + TOL:
        raise ValueError("Invalid portfolio")
    return w


def _paths(moves, parents):
    # The final five-day path in each ranking ends at the decision close.
    paths = np.array([moves[i - 4 : i + 1].sum(axis=0) for i in range(4, len(moves))])
    regions = [
        paths[:, [SYMBOLS.index(s) for s in group]].mean(axis=1) for group in (EUROPE, ASIA, LATIN)
    ]
    world = np.sort(regions, axis=0)[1]
    raw, cuts = {}, {}
    for name, base in parents.items():
        for n in (63, 252):
            for side in ("world", "own"):
                prefix = f"{name}_{n}_{side}_"
                idle, hedge = base.copy(), base.copy()
                hits = routed = 0
                for end in range(n, len(paths) + 1):
                    # end paths include end+4 daily moves and three warmup targets.
                    row = end + 6
                    current = base[row]
                    window = paths[end - n : end]
                    score = world[end - n : end] if side == "world" else window @ current
                    worst = np.argsort(score, kind="mergesort")[: ceil(n / 10)]
                    selected = window[worst]
                    loss = -(selected @ current).mean()
                    if loss <= 0.03:
                        continue
                    hits += 1
                    retained = max(0.5, 0.03 / loss)
                    idle[row, :2] *= retained
                    hedge[row, :2] = idle[row, :2]
                    safe = selected[:, 2:5].mean(axis=0)
                    trend = moves[end + 4 - 63 : end + 4, 2:5].sum(axis=0)
                    eligible = [j for j in range(3) if safe[j] > 0 and trend[j] > 0]
                    if eligible:
                        released = current[:2].sum() - idle[row, :2].sum()
                        winner = max(eligible, key=lambda j: safe[j])
                        hedge[row, 2 + winner] += min(0.10, released)
                        routed += int(released > 0)
                raw[prefix + "cash"] = idle
                raw[prefix + "hedge"] = hedge
                cuts[prefix.rstrip("_")] = {
                    "loss_above_threshold": hits,
                    "positive_transfer": routed,
                }
    return raw, cuts


def _filter(marks, cash, desired):
    # Treat yesterday's unit of wealth as shares plus uninvested cash. Revalue
    # shares separately from the day's new claims, then move only the excess
    # distance outside the no-trade band. Each series has its own feedback loop.
    adjusted = np.stack(list(desired.values()))
    for i, income in enumerate(cash):
        t = i + 3
        prior = adjusted[:, t - 1]
        shares = prior / marks[i]
        funds = shares * marks[i + 1]
        free = 1 - prior.sum(axis=1)
        value = free + funds.sum(axis=1) + shares @ income
        passive = funds / value[:, None]
        goal = adjusted[:, t]
        gap = goal - passive
        next_w = passive + np.sign(gap) * np.maximum(abs(gap) - 0.015, 0.0)
        next_w[goal == 0] = 0
        adjusted[:, t] = next_w / np.maximum(1.0, next_w.sum(axis=1, keepdims=True) / 0.95)
    return {key + "_cost": w for key, w in zip(desired, adjusted, strict=True)}


def verify(p, events, bases, trial):
    """Audit all 34 proposals, including pre-study decisions, without account data."""
    if set(bases) != {"reference", "retest", "increment", "metal", "event"} or len(trial) != 34:
        raise ValueError("Incomplete funding design")
    marks, cash, moves = _panel(p, events)
    parents = {k: _weights(bases[k]) for k in ("increment", "event")}
    raw, counts = _paths(moves, parents)
    expected = {k + "_direct": w for k, w in raw.items()}
    expected.update(_filter(marks, cash, parents | raw))
    if set(expected) != set(trial):
        raise ValueError("Unexpected funding proposals")
    error = {}
    for name, w in expected.items():
        actual = _weights(trial[name])
        np.testing.assert_array_equal(actual[:3], w[:3], err_msg=name)
        np.testing.assert_allclose(actual, w, rtol=0, atol=TOL, err_msg=name, equal_nan=False)
        error[name] = float(np.max(abs(actual - w)))
    return {
        "proposals": len(error),
        "decisions_per_rule": len(DECISIONS),
        "max_abs_error": max(error.values()),
        "path_counts": counts,
    }
