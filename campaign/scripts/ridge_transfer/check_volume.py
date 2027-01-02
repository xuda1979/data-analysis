"""Independent regression and per-date allocation checks from trailing slices."""

import numpy as np

MARKETS = ["EWG", "EWP", "EWL", "EWU", "EWT", "EWY", "EWS", "FXI", "EWZ", "EWW"]
CORE = ["SMH", "QQQ", "GLD", "TLT", "UUP"]


def _input(p, v, e):
    instruments = MARKETS + CORE[:2]
    prices = p.loc["2016-12-30":, instruments]
    closes = prices.to_numpy(dtype=float)
    cash = np.zeros_like(closes)
    for i, day in enumerate(prices.index):
        for symbol, _, amount in e.get(day, ()):
            if i and symbol in instruments:
                cash[i, instruments.index(symbol)] += amount
    gains = (closes[1:] + cash[1:]) / closes[:-1] - 1
    returns = np.column_stack((gains[:, :10], (gains[:, 10] + gains[:, 11]) * 0.5))
    activity = np.log(closes[1:, :10]) + np.log(
        v.loc[prices.index[1:], MARKETS].to_numpy(dtype=float)
    )
    months = prices.index.month.to_numpy()
    return returns, activity, months[:-1] != months[1:]


def _observations(r, activity, first, span):
    """Today's predictor and response never enter their own estimation sample."""
    z = np.empty((len(r) - span, 11))
    weights = np.empty((len(r) - span, 10))
    for i in range(span, len(r)):
        hist = slice(i - span, i)
        z[i - span] = r[i] / r[hist].std(axis=0, ddof=1)
        for col in range(10):
            design = np.column_stack((np.ones(span), np.abs(r[hist, col]), first[hist]))
            y = activity[hist, col]
            beta, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
            if rank != 3:
                raise ValueError("Rank-deficient activity model")
            sigma = np.linalg.norm(y - design @ beta) / np.sqrt(span)
            forecast = beta[0] + beta[1] * abs(r[i, col]) + beta[2] * first[i]
            weights[i - span, col] = max(0.0, min(1.0, (activity[i, col] - forecast) / sigma - 1.0))
    return z, weights


def _aggregate(votes):
    blocks = [votes[:, i:j].mean(axis=1) for i, j in ((0, 4), (4, 8), (8, 10))]
    return np.sort(np.column_stack(blocks), axis=1)[:, 1]


def verify(p, v, base, e, trials):
    """Compare all 24 rules, including zero activity throughout training."""
    r, activity, first = _input(p, v, e)
    if list(base) != CORE or not base.index[3:].equals(p.loc["2017-01-03":].index):
        raise ValueError("Unexpected Retest inputs")
    start = base.to_numpy(dtype=float)
    spare = np.minimum(0.10, np.maximum(0.0, 0.95 - start.sum(axis=1)))
    errors = {}
    for n in (63, 126):
        scores, observed = _observations(r, activity, first, n)
        for variant in ("volume", "price", "placebo"):
            z = -scores if variant == "placebo" else scores
            gap = z[:, :10] - z[:, 10:]
            rate = 0.075 if variant == "price" else observed
            stress = _aggregate(np.minimum(-gap, -z[:, :10]).clip(0, 1) * rate)
            upside = _aggregate(gap.clip(0, 1) * (-z[:, 10:]).clip(0, 1) * rate)
            for length in (5, 21):
                down = np.zeros(len(base))
                up = np.zeros(len(base))
                # At base row t use the preceding length completed observations.
                for t in range(3 + n + length, len(base)):
                    end = t - 3 - n
                    down[t] = min(0.5, 2 * stress[end - length : end].mean())
                    up[t] = min(0.5, 2 * upside[end - length : end].mean()) * spare[t]
                for mode in ("stress", "both"):
                    name = f"{variant}_{n}_{length}_{mode}"
                    frame = trials[name]
                    if not frame.index.equals(base.index) or list(frame) != CORE:
                        raise ValueError("Unexpected grid for " + name)
                    expected = start.copy()
                    expected[:, :2] -= down[:, None] * start[:, :2]
                    if mode == "both":
                        expected[:, :2] += up[:, None]
                    actual = frame.to_numpy(dtype=float)
                    np.testing.assert_allclose(
                        actual, expected, atol=1e-10, rtol=0, equal_nan=False
                    )
                    if actual.min() < 0 or actual.sum(axis=1).max() > 0.95 + 1e-12:
                        raise ValueError("Exposure breach in " + name)
                    errors[name] = float(np.abs(expected - actual).max())
    if set(errors) != set(trials):
        raise ValueError("Unexpected trials")
    return {
        "rules": len(errors),
        "dates": len(base),
        "target_rows": len(base) * len(errors),
        "max_abs_error": max(errors.values()),
    }
