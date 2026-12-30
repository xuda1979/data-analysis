"""Independent market controls, explicit loss windows and partially penalized fits."""

import numpy as np

from ..ridge_funding.check import ASIA, EUROPE, LATIN, SYMBOLS, _panel, _weights
from ..ridge_funding.check_joint import _filter
from ..ridge_funding.check_paths import _labels, _match, _move
from ..ridge_global.panel import CLOCK, DECISIONS
from ..ridge_transfer.check_features import _inputs
from ..ridge_transfer.verify import _refit

H = 42


def _design(marks, cash, weights):
    core = marks[:, :5]
    features, vol = _inputs(CLOCK, core, weights, cash[:, :5])
    policy = features["state"]
    moves = (marks[1:] - marks[:-1] + cash) / marks[:-1]
    world = np.zeros(len(CLOCK))
    for group in (EUROPE, ASIA, LATIN):
        for symbol in group:
            world += moves[:, SYMBOLS.index(symbol)] / (3 * len(group))
    returns = moves[:, :5]
    designs = {"policy": policy}
    for key, market in (("equal", returns.sum(axis=1) / 5), ("world", world)):
        matrix = policy.copy()
        for i in range(126, len(CLOCK)):
            reference = market[i - 20 : i + 1]
            gaps = returns[i - 20 : i + 1] - reference[:, None]
            downside = gaps[reference < 0].sum(axis=0) / (np.sqrt(21) * vol[i - 62])
            matrix[i - 126, :, 5] = np.clip(downside, -3, 3)
            sample = np.column_stack((returns[i - 62 : i + 1], market[i - 62 : i + 1]))
            matrix[i - 126, :, 6] = np.corrcoef(sample.T)[-1, :5]
        matrix[:, :, 13] = matrix[:, :, 7] * matrix[:, :, 5]
        designs[key] = matrix
    return designs, vol


def _lasting(close, credit, vol):
    # Enumerate 33 ten-close tests. Only peaks before the tested block count.
    # The initial mark is zero P&L. Entry-day income is excluded.
    paid = close[:-H]
    received = np.zeros_like(paid)
    pnl = [np.zeros_like(paid)]
    for j in range(1, H + 1):
        sold = close[j : j + len(paid)]
        received += credit[j : j + len(paid)]
        pnl.append(sold - paid + received - 0.0014 * (paid + sold))
    high = gap = pnl[0]
    for start in range(1, H - 10 + 2):
        high = np.maximum(high, pnl[start - 1])
        best = np.maximum.reduce(pnl[start : start + 10])
        gap = np.minimum(gap, best - high)
    scaled = gap / (1.0014 * paid)
    result = np.full_like(close, np.nan)
    t = np.arange(62, len(CLOCK) - H - 2)
    value = (scaled[t + 1] + scaled[t + 2]) / (2 * np.sqrt(H) * vol[t - 62])
    result[t] = np.clip(value, -3, 0)
    return result


def _partial(x, y):
    """Fit one augmented model penalizing only state, then subtract pure control OLS.

    By elimination of the unpenalized coefficients this equals the residualized
    forecast. No fitted projection of the allocation variables is reused.
    """
    raw = np.zeros_like(y)
    count = 0
    for day in range(504, len(CLOCK), 21):
        mature = np.arange(126, day)
        t = mature[mature + H + 2 < day][-1008:]
        if t[-1] + H + 2 != day - 1 or not np.isfinite(y[t]).all():
            raise ValueError("Unexpected training cutoff")
        fit = x[t].reshape(-1, 14)
        target = y[t].ravel()
        center = fit.mean(axis=0)
        scale = np.maximum(0.05, fit.std(axis=0))
        features = (fit - center) / scale
        regularizer = np.eye(14)[7:] * np.sqrt(len(target) / 5)
        augmented = np.vstack([features, regularizer])
        rhs = target - target.mean()
        full, _, rank, _ = np.linalg.lstsq(augmented, np.pad(rhs, (0, 7)), rcond=None)
        reduced, _, rank0, _ = np.linalg.lstsq(features[:, :7], rhs, rcond=None)
        if (rank, rank0) != (14, 7):
            raise ValueError("Singular partial model")
        future = (x[day : day + 21] - center) / scale
        raw[day : day + 21] = future @ full - future[:, :, :7] @ reduced
        count += 1
    result = np.zeros_like(raw)
    for lag in range(5):
        result[lag:] += raw[: len(raw) - lag] / 5
    return result, count


def _refits(design, target):
    scores = {}
    paired = partial = 0
    for key, matrix in design.items():
        padded = np.pad(matrix, ((126, 0), (0, 0), (0, 0)), constant_values=np.nan)
        for label, response in target.items():
            state, n = _refit(padded, response, H)
            base, n0 = _refit(padded[:, :, :7], response, H)
            scores[key, "spread", label] = state - base
            scores[key, "residual", label], nr = _partial(padded, response)
            if n != n0 or n != nr or n != len(CLOCK[504::21]):
                raise ValueError("Unexpected refit count")
            paired += n
            partial += nr
        for method in ("spread", "residual"):
            a, b = (scores[key, method, name] for name in ("lasting", "surrender"))
            scores[key, method, "blend"] = 0.5 * (a + b)
    return scores, paired, partial


def verify(p, e, bases, x, y, scores, trials):
    """Verify all 36 arms, including both previously tested controls, without returns."""
    marks, cash, _ = _panel(p, e)
    weights = _weights(bases["retest"])[2:, :5]
    design, vol = _design(marks, cash, weights)
    close, credit = marks[1:, :5], cash[:, :5]
    target = {
        "surrender": _labels(close, credit, vol)["surrender"],
        "lasting": _lasting(close, credit, vol),
    }
    if set(x) != set(design) or set(y) != set(target):
        raise ValueError("Unexpected control or label set")
    feature_error = max(_match(x[k][126:], a, k) for k, a in design.items())
    label_error = max(_match(y[k], a, k, allow_missing=True) for k, a in target.items())
    rebuilt, paired, partial = _refits(design, target)
    if set(scores) != set(rebuilt):
        raise ValueError("Unexpected forecast set")
    raw, filtered, score_error = {}, {}, 0.0
    event = _weights(bases["event"])
    for key, forecast in rebuilt.items():
        name = "event_" + "_".join(key)
        np.testing.assert_array_equal(scores[key][:504], 0.0)
        score_error = max(score_error, _match(scores[key], forecast, name))
        moved = _move(event, forecast, False)
        raw[name + "_raw"] = moved
        filtered[name + "_half"] = moved
    expected = raw | _filter(marks, cash, filtered)
    if set(expected) != set(trials) or len(expected) != 36:
        raise ValueError("Incomplete survival study")
    errors = []
    for name, reference in expected.items():
        actual = _weights(trials[name])
        np.testing.assert_array_equal(actual[:3], reference[:3], err_msg=name)
        errors.append(_match(actual, reference, name))
    return {
        "proposals": len(errors),
        "decisions_per_rule": len(DECISIONS),
        "max_feature_error": feature_error,
        "max_label_error": label_error,
        "max_score_error": score_error,
        "max_abs_error": max(errors),
        "paired_refits": paired,
        "partial_refits": partial,
        "last_mature_origin": str(CLOCK[-H - 3].date()),
        "unavailable_tail": H + 2,
    }
