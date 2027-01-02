"""Independent full-path reconstruction using least squares and direct windows."""

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows

ORIGINAL = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
MARKETS = ["EWG", "EWP", "EWL", "EWU", "EWT", "EWY", "EWS", "FXI", "EWZ", "EWW"]
BLOCKS = (slice(0, 4), slice(4, 8), slice(8, 10))
FAMILIES = ("residual", "resilience", "transmission", "dislocation")


def _changes(level):
    return np.diff(level, axis=0) / level[:-1]


def _centered_fit(r, usd):
    # Fit an intercept but keep it in the innovation. The design stops at t-1.
    factors = np.column_stack((r.mean(axis=1), usd, np.ones(len(r))))
    result = np.full_like(r, np.nan)
    for t in range(126, len(r)):
        slopes, _, rank, _ = np.linalg.lstsq(factors[t - 126 : t], r[t - 126 : t], rcond=None)
        if rank != 3:
            raise ValueError("Singular prior factor history")
        result[t] = r[t] - factors[t, :2] @ slopes[:2]
    return result


def _t_stat(rows):
    return rows.sum(axis=-1) / (rows.std(axis=-1, ddof=1) * np.sqrt(rows.shape[-1]))


def _correlation(a, b):
    x = a - a.mean(axis=-1, keepdims=True)
    y = b - b.mean(axis=-1, keepdims=True)
    return (x * y).sum(axis=-1) / (np.linalg.norm(x, axis=-1) * np.linalg.norm(y, axis=-1))


def _series(p, closes):
    r = _changes(closes)
    a, b, dollar, oil, mid, long = _changes(
        p[["SMH", "QQQ", "UUP", "XLE", "IEF", "TLT"]].to_numpy(dtype=float)
    ).T
    growth = (a + b) / 2
    spread = oil - growth
    regions = [r[:, group].mean(axis=1) for group in BLOCKS]
    relative, external = np.empty_like(r), np.empty_like(r)
    for k, group in enumerate(BLOCKS):
        relative[:, group] = r[:, group] - regions[k][:, None]
        external[:, group] = np.mean([x for j, x in enumerate(regions) if j != k], axis=0)[:, None]

    def prior_sd(x):
        return windows(x[:-1], 63, axis=0).std(axis=-1, ddof=1)

    events = (dollar[63:] > prior_sd(dollar)) | (spread[63:] < -prior_sd(spread))
    shock = np.full_like(r, np.nan)
    shock[63:] = np.where(events[:, None], relative[63:] / prior_sd(r), 0)
    foreign = np.full_like(r, np.nan)
    foreign[63:] = external[63:] / prior_sd(external)
    # Pair country surprises at t with standardized outside moves at t-2.
    delayed = np.full_like(r, np.nan)
    delayed[2:] = foreign[:-2]
    surprise = _centered_fit(r, dollar)
    down = np.where(growth[:, None] < 0, r - growth[:, None], 0)
    return r, surprise, down, shock, foreign, delayed, mid - long


def _leaders(features, horizon, dates, eligible, volatility):
    _, surprise, down, shock, foreign, delayed, _ = features
    # R[k] corresponds to price row k+1. Horizon window k ends at price row k+horizon.
    indices = dates[:, None] - horizon - np.arange(5)

    def recent(x):
        return windows(x, horizon, axis=0)[indices]

    selected = recent(surprise)
    response = _correlation(recent(delayed), selected)
    impulse = foreign[indices + horizon - 1].clip(-3, 3)
    scores = (
        _t_stat(selected),
        _t_stat(recent(down)),
        np.sqrt(horizon) * response * impulse,
        _t_stat(recent(shock)),
    )
    for family, score in zip(FAMILIES, scores, strict=True):
        strength = np.maximum(0.0, np.where(eligible, score.mean(axis=1), 0.0))
        if not np.isfinite(strength).all():
            raise ValueError("Invalid international ranking")
        fractions = np.zeros_like(strength)
        for group in BLOCKS:
            winner = np.argmax(strength[:, group], axis=1) + group.start
            key = np.arange(len(winner)), winner
            size = np.minimum(1, strength[key] / 2) * np.minimum(1, 0.2 / volatility[key])
            fractions[key] = size / 3
        yield family, fractions


def verify(p, volume, base, trials):
    """Rebuild all 32 candidates on every decision date. Allow the four diagnostics."""
    start = p.index.get_loc("2016-12-28")
    dates = p.index[start:]
    baseline = base.loc[dates]
    if (
        not p.index.is_unique
        or not p.index.is_monotonic_increasing
        or start < 260
        or not volume.index.equals(p.index)
        or list(baseline) != ORIGINAL
        or not baseline.index.equals(dates)
    ):
        raise ValueError("Unexpected verification calendar or columns")
    prices = p[MARKETS].to_numpy(dtype=float)
    shares = volume[MARKETS].to_numpy(dtype=float)
    held = baseline.to_numpy(dtype=float)
    if not all(np.isfinite(x).all() for x in (prices, shares, held)):
        raise ValueError("Nonfinite input")
    features = _series(p, prices)
    update = np.arange(start, len(p), 5)
    active = np.arange(len(dates)) // 5
    liquid = np.median(windows(prices * shares, 21, axis=0)[update - 20], axis=-1) >= 2e6
    valid = liquid & (prices[update] > prices[update - 63])
    volatility = windows(features[0], 63, axis=0)[update - 63].std(axis=-1, ddof=1) * np.sqrt(252)
    result = {}

    def compare(name, target):
        actual = trials[name]
        if not actual.index.equals(dates) or list(actual) != ORIGINAL + MARKETS + ["IEF"]:
            raise ValueError("Incorrect target grid for " + name)
        delta = np.abs(actual.to_numpy(dtype=float) - target)
        peak = float(delta.max())
        if not np.isfinite(peak) or peak > 1e-8:
            i, j = np.unravel_index(np.argmax(delta), delta.shape)
            raise ValueError(f"Different {name} on {dates[i]} for {actual.columns[j]} by {peak}")
        result[name] = peak

    risk = held[:, :2].sum(axis=1)
    cash = np.clip(0.95 - held.sum(axis=1), 0, 0.15)
    capacity = np.minimum(0.3 * risk, 0.15)
    for horizon in (42, 126):
        rate_windows = windows(features[-1], horizon)[start - horizon - 4 :]
        daily = np.clip(_t_stat(rate_windows), 0, 2) / 4
        transfer = windows(daily, 5).mean(axis=1) * held[:, 3]
        for family, leg in _leaders(features, horizon, update, valid, volatility):
            for mode, budget in (("cash", cash), ("rotate", capacity)):
                country = leg[active] * budget[:, None]
                shares_left = held.copy()
                if mode == "rotate":
                    spent = country.sum(axis=1)
                    mask = risk > 0
                    shares_left[mask, :2] -= held[mask, :2] / risk[mask, None] * spent[mask, None]
                for tag in ("plain", "duration"):
                    target = np.column_stack((shares_left, country, np.zeros(len(dates))))
                    if tag == "duration":
                        target[:, 3] -= transfer
                        target[:, -1] = transfer
                    compare(f"{family}_{horizon}_{mode}_{tag}", target)
        key = f"duration_{horizon}"
        if key in trials:
            check = np.column_stack((held, np.zeros((len(dates), 10)), transfer))
            check[:, 3] -= transfer
            compare(key, check)
    for name in ("equal", "momentum"):
        if name in trials:
            funds = np.full((len(update), 10), 0.01425)
            if name == "momentum":
                gross = prices[update] / prices[update - 126]
                winners = np.argsort(-gross, axis=1, kind="stable")[:, :3]
                funds.fill(0)
                np.put_along_axis(funds, winners, 0.0475, axis=1)
            compare(name, np.column_stack((0.85 * held, funds[active], np.zeros(len(dates)))))
    if set(result) != set(trials):
        raise ValueError("Unexpected proposals")
    return {
        "rules": len(result),
        "dates": len(dates),
        "refreshes": len(update),
        "target_rows": len(dates) * len(result),
        "max_abs_error": max(result.values()),
    }
