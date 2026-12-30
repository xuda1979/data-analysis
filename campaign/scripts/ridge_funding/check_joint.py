"""Audit joint loss and gain labels by exhaustive ordered pairs of marks."""

import numpy as np

from ..ridge_global.panel import CLOCK, DECISIONS
from ..ridge_transfer.check_features import _inputs
from ..ridge_transfer.verify import _refit
from .check import _panel, _weights
from .check_paths import _match, _move

H = 42


def _extremes(close, cash, target, vol):
    # Exhaust all start/end pairs ordered first by endpoint and then by start.
    # The entry is a separate zero mark. A constant mix picks entry to entry.
    end, start = np.tril_indices(H + 1)
    labels = {key: np.full_like(close, np.nan) for key in ("loss", "gain")}
    net = np.zeros((H + 1, 5))
    for t in range(62, len(close) - H - 2):
        adverse = np.zeros(5)
        favorable = np.zeros(5)
        for lag in (1, 2):
            entry = t + lag
            holding = slice(entry + 1, entry + H + 1)
            initial = close[entry]
            sell = close[holding]
            entitlement = np.cumsum(cash[holding], axis=0)
            pnl = sell - initial + entitlement - 0.0014 * (sell + initial)
            net[1:] = pnl / (initial * 1.0014)
            mix = net @ target[t]
            gap = mix[end] - mix[start]
            lo, hi = np.argmin(gap), np.argmax(gap)
            adverse += net[end[lo]] - net[start[lo]]
            favorable += net[end[hi]] - net[start[hi]]
        scale = 2 * np.sqrt(H) * vol[t - 62]
        labels["loss"][t] = np.clip(adverse / scale, -3.0, 3.0)
        labels["gain"][t] = np.clip(favorable / scale, -3.0, 3.0)
    return labels


def _grouped(parent, scores):
    # Cash is a possible counterparty on both sides. Every transfer spends
    # only the source's initial budget and cannot be lent a second time.
    current = parent[3:]
    balances = [*current[:, :5].T, np.maximum(0.95 - current.sum(axis=1), 0.0)]
    predictions = [*scores.T, np.zeros(len(current))]
    new = np.array(balances)
    for src, opening in enumerate(balances):
        group = [0, 1, 5] if src < 2 else [2, 3, 4, 5] if src < 5 else list(range(5))
        demand = {
            j: np.clip((predictions[j] - predictions[src]) * 6 - 0.10, 0.0, 1.0)
            for j in group
            if src != j
        }
        per_unit = 0.2 * opening / np.maximum(1.0, sum(demand.values()))
        for dest, amount in demand.items():
            new[src] -= amount * per_unit
            new[dest] += amount * per_unit
    np.testing.assert_allclose(new.sum(axis=0), sum(balances), rtol=0, atol=1e-14)
    result = parent.copy()
    result[3:, :5] = new[:5].T
    return result


def _filter(marks, cash, targets):
    # Vectorize across proposed books. Preserve the unfiltered growth sleeve.
    widths = np.array([0.0075 if name.endswith("_half") else 0.015 for name in targets])[:, None]
    stack = np.stack(list(targets.values()))
    for i, credit in enumerate(cash):
        last = stack[:, i + 2]
        shares = last / marks[i]
        holdings = shares * marks[i + 1]
        net = 1 - last.sum(axis=1) + holdings.sum(axis=1) + shares @ credit
        passive = holdings[:, 2:] / net[:, None]
        today = stack[:, i + 3]
        goal = today[:, 2:]
        gap = goal - passive
        proposed = passive + np.sign(gap) * np.maximum(abs(gap) - widths, 0.0)
        proposed[goal == 0.0] = 0.0
        cap = np.maximum(0.95 - today[:, :2].sum(axis=1), 0.0)
        total = proposed.sum(axis=1)
        over = total > cap
        proposed[over] *= (cap[over] / total[over])[:, None]
        today[:, 2:] = proposed
    return dict(zip(targets, stack, strict=True))


def _targets(parent, surrender, forecast, marks, cash):
    loss, gain = forecast["loss"], forecast["gain"]
    predictors = {
        "single": surrender,
        "down": loss,
        "cycle": 0.5 * loss + 0.5 * gain,
        "blend": 0.5 * surrender + 0.5 * loss,
        "both": surrender + loss,
        "plus": surrender + 0.5 * loss + 0.5 * gain,
    }
    raw, filtered = {}, {}
    for label, score in predictors.items():
        for route in ("full", "split"):
            key = "event_joint_" + label + "_" + route
            values = _grouped(parent, score) if route == "split" else _move(parent, score, False)
            filtered[key + "_half"] = values
            if (label, route) != ("single", "full"):
                raw[key + "_raw"] = values
                filtered[key + "_wide"] = values
    return raw | _filter(marks, cash, filtered)


def verify(p, events, bases, x, surrender, y, scores, trials):
    """Condition on the already audited surrender forecast and historical parents."""
    if set(bases) != {"reference", "retest", "increment", "metal", "event"} or len(trials) != 34:
        raise ValueError("Incomplete joint design")
    if set(y) != {"loss", "gain"} or set(scores) != set(y) or surrender.shape != (len(CLOCK), 5):
        raise ValueError("Incomplete joint forecasts")
    if not np.isfinite(surrender).all() or np.any(surrender[:504]):
        raise ValueError("Invalid prior forecast")
    marks, cash, _ = _panel(p, events)
    retest = _weights(bases["retest"])[2:, :5]
    features, vol = _inputs(CLOCK, marks[:, :5], retest, cash[:, :5])
    labels = _extremes(marks[1:, :5], cash[:, :5], retest[1:], vol)
    feature_error, label_error, score_error = 0.0, 0.0, 0.0
    forecast = {}
    count = 0
    for key, rebuilt in labels.items():
        label_error = max(label_error, _match(y[key], rebuilt, key, allow_missing=True))
        fits = {}
        for family in ("price", "state"):
            design = features[family]
            feature_error = max(feature_error, _match(x[family][126:], design, family))
            padded = np.pad(design, ((126, 0), (0, 0), (0, 0)), constant_values=np.nan)
            fits[family], refits = _refit(padded, rebuilt, H)
            count += refits
        forecast[key] = fits["state"] - fits["price"]
        np.testing.assert_array_equal(scores[key][:504], 0.0)
        score_error = max(score_error, _match(scores[key], forecast[key], key))
    expected = _targets(_weights(bases["event"]), surrender, forecast, marks, cash)
    if set(trials) != set(expected):
        raise ValueError("Unexpected joint proposals")
    errors = []
    for key, values in expected.items():
        observed = _weights(trials[key])
        np.testing.assert_array_equal(observed[:3], values[:3], err_msg=key)
        errors.append(_match(observed, values, key))
    return {
        "proposals": len(errors),
        "decisions_per_rule": len(DECISIONS),
        "max_feature_error": feature_error,
        "max_label_error": label_error,
        "max_score_error": score_error,
        "max_abs_error": max(errors),
        "paired_refits": count // 2,
        "ordered_pairs_per_entry": (H + 1) * (H + 2) // 2,
        "last_mature_origin": str(CLOCK[-H - 3].date()),
        "unavailable_tail": H + 2,
    }
