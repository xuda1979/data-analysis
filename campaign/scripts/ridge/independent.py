"""Independent causal recomputation of the Ridge targets.

Call verify(prices, weights) on the complete pinned ETF panel. Supply
expected_forecasts={5: fast, 21: slow} to check both intermediate series too.
No candidate module, provider data or future prices are loaded here.
"""
import numpy as np
import pandas as pd

from ..champion_reconcile import ASSETS, _forecast

PANEL = ASSETS + ["XLP", "XLV", "XLE"]
OUTPUT = ["SMH", "QQQ", "GLD", "UUP"]
POS = [PANEL.index(s) for s in OUTPUT]


def _features(values):
    """At t only use the 127 closes ending at t. No forecast labels here."""
    n = len(values)
    x = np.full((n, 4 * len(PANEL)), np.nan)
    risk = np.full((n, len(OUTPUT)), np.nan)
    for t in range(126, n):
        history = values[t-126:t+1]
        ret = history[-63:] / history[-64:-1] - 1
        sig = ret.std(axis=0, ddof=1)
        ratios = [(history[-1] / history[-1-k] - 1) / (sig * np.sqrt(k))
                  for k in (5, 21, 126)]
        logvol = np.log(ret[-10:].std(axis=0, ddof=1) / sig)
        x[t] = np.r_[np.clip(np.concatenate(ratios), -3, 3), np.clip(logvol, -2, 2)]
        risk[t] = sig[POS]
    return x, risk


def _predictions(dates, values, x, risk, horizon):
    """Rebuild labels at each quarterly refit from already realized exits."""
    size, dim = 1260, x.shape[1]
    penalty = np.sqrt(size) * np.eye(dim)
    raw = np.zeros((len(dates), len(OUTPUT)))
    refits, previous = 0, None
    for t in range(1500, len(dates)):
        period = min((dates[t].year, (dates[t].month - 1) // 3), (2026, 3))
        if period != previous:
            # The last training outcome exits one full session before the fit.
            exits = np.arange(t-size, t)
            entries = exits - horizon
            decisions = entries - 1
            if decisions[0] < 126 or exits[-1] >= t:
                raise ValueError("Invalid trailing training window")
            realized = values[exits][:, POS] / values[entries][:, POS] - 1
            label = np.clip(realized / risk[decisions] / np.sqrt(horizon), -4, 4)
            fit = x[decisions]
            mu, sigma = fit.mean(axis=0), fit.std(axis=0)
            design = np.vstack(((fit - mu) / sigma, penalty))
            y = np.vstack((label - label.mean(axis=0), np.zeros((dim, len(OUTPUT)))))
            beta, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
            if rank != dim:
                raise ValueError("Unexpected rank deficiency")
            previous = period
            refits += 1
        raw[t] = ((x[t] - mu) / sigma) @ beta
    avg = np.full_like(raw, np.nan)
    for t in range(4, len(dates)):
        avg[t] = raw[t-4:t+1].mean(axis=0)
    return avg, refits


def _controls(trailing):
    """Independent five-day defensive reduction and bond allocation."""
    reductions = []
    shifts = []
    for end in range(len(trailing)-4, len(trailing)+1):
        window = trailing[end-64:end]
        perf = window[-1] / window[0] - 1
        growth = (perf[0] + perf[1]) / 2
        gap = (perf[5] + perf[6]) / 2 - growth
        moves = window[1:] / window[:-1] - 1
        cut = shift = 0.
        if min(perf[5], perf[6]) > perf[7] and gap > 0:
            dispersion = (moves[:, 5] + moves[:, 6] - moves[:, 0] - moves[:, 1]) / 2
            cut = min(2., gap / (dispersion.std(ddof=1) * np.sqrt(63))) / 4
        if gap > 0 and perf[3] > 0:
            sig = moves[-21:, 3].std(ddof=1) * np.sqrt(252)
            shift = .5 * min(1., .12 / sig)
        reductions.append(cut)
        shifts.append(shift)
    return np.mean(reductions), np.mean(shifts)


def verify(prices, weights, expected_forecasts=None):
    """Return summary only. Raise on any target or supplied forecast discrepancy."""
    dates = prices.index
    if (dates[0] != pd.Timestamp("2007-03-01") or dates[-1] < pd.Timestamp("2026-12-24")
            or not dates.is_unique or not dates.is_monotonic_increasing
            or not weights.index.equals(dates) or list(weights) != ASSETS):
        raise ValueError("Require aligned prices and target weights")
    start = dates.get_loc(pd.Timestamp("2017-01-03")) - 2
    values = prices[PANEL].to_numpy()
    x, risk = _features(values)
    predictions, info = {}, {}
    for h in (5, 21):
        pred, refits = _predictions(dates, values, x, risk, h)
        predictions[h] = pred
        info[f"refits_{h}"] = refits
        if expected_forecasts is not None:
            external = expected_forecasts[h]
            if not external.index.equals(dates) or list(external) != OUTPUT:
                raise ValueError("Forecast dates or symbols differ")
            original = external.to_numpy()[4:]
            np.testing.assert_allclose(pred[4:], original, rtol=0, atol=1e-10, equal_nan=False)
            info[f"max_abs_forecast_error_{h}"] = float(np.abs(pred[4:] - original).max())
    rebuilt = []
    for t in range(start, len(dates)):
        tail = values[t-201:t+1]
        w = _forecast(tail[:, :len(ASSETS)], "dollar")
        budget = sum(w[POS])
        bump = np.clip((predictions[5][t] + predictions[21][t]) / 2, -.5, .5)
        tilted = w[POS] * (1 + bump)
        if budget:
            w[POS] = tilted * (budget / sum(tilted))
        cut, shift = _controls(tail)
        w[:2] *= 1 - cut
        w[3], w[4] = w[4] * shift, w[4] * (1 - shift)
        rebuilt.append(w)
    original = weights.to_numpy()[start:]
    np.testing.assert_allclose(rebuilt, original, rtol=0, atol=1e-10, equal_nan=False)
    return {**info, "target_rows": len(rebuilt), "first_target": str(dates[start].date()),
            "last_target": str(dates[-1].date()),
            "max_abs_target_error": float(np.abs(original - np.asarray(rebuilt)).max())}


def verify_overlay(p, events, ridge, candidate):
    """Compare every target from two signals before 2017 onward, including live appends."""
    names = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
    if (not p.index.is_unique or not p.index.is_monotonic_increasing
            or not p.index.equals(ridge.index) or not p.index.equals(candidate.index)
            or list(ridge.columns) != names or list(candidate.columns) != names):
        raise ValueError("Mismatched prices or target grids")
    begin = p.index.get_loc("2017-01-03")
    first = begin - 2
    if first < 201:
        raise ValueError("Insufficient trend warmup")
    prices = p[names + ["XLP", "XLV", "XLE"]].to_numpy()
    stocks = prices[:, [0, 1, 5, 6, 7]]
    base = ridge.to_numpy()
    expected = base[first:].copy()
    claims = np.zeros((len(p), 2))
    flags, transfers = [], []

    for i in range(first - 2, len(p)):
        # Fit slopes on 126 changes before the most recent three moves.
        window = stocks[i-129:i+1]
        changes = window[1:] / window[:-1] - 1
        past, impulse = changes[:-3], changes[-3:].sum(axis=0)
        stress = np.count_nonzero(impulse < -np.sqrt(3)*past.std(axis=0, ddof=1)) >= 3
        eligible = (impulse[:2] < 0) & (stocks[i, :2] > stocks[i-199:i+1, :2].mean(axis=0))
        size = np.zeros(2)
        if not stress and eligible.any():
            factor = past[:, 2:].mean(axis=1)
            design = np.column_stack((np.ones(126), factor))
            fit = np.linalg.lstsq(design, past[:, :2], rcond=None)[0]
            residual = past[:, :2] - design @ fit
            risk = np.maximum(residual.std(axis=0, ddof=1), 1e-6) * np.sqrt(3)
            score = (fit[1]*impulse[2:].mean() - impulse[:2])/risk
            size = np.clip(score - 1, 0, 1) * eligible
        flags.append((size[0], size[1], float(stress)))
        if i < first:
            continue

        w = expected[i-first]
        effect = np.mean(flags[-3:], axis=0)
        w[:2] += .5 * min(.10, max(0., .95 - sum(w))) * effect[:2]
        release = .25 * effect[2] * w[:2]
        w[:2] -= release
        if prices[i, 2] > prices[i-63, 2]:
            w[2] += sum(release)

        # Accrue only today's ex-date entitlements. Never spend them as cash here.
        for symbol, _, amount in events.get(p.index[i], ()):
            if symbol in ("TLT", "UUP"):
                claims[i, int(symbol == "UUP")] += amount
        if i < begin + 62:
            continue
        px = prices[i-63:i+1, 3:5]
        accrual = claims[i-62:i+1]
        gain = (px[-1] + accrual.sum(axis=0) - px[0])/px[0]
        moves = (np.diff(px, axis=0) + accrual)/px[:-1]
        spread = (moves[:, 0] - moves[:, 1]).std(ddof=1) * np.sqrt(63)
        risk = moves[-21:, 0].std(ddof=1) * np.sqrt(252)
        relative = np.clip((gain[0] - gain[1])/spread, 0., 1.)
        transfers.append(.5*relative*min(1., .12/risk) if gain[0] > 0. else 0.)
        if len(transfers) >= 5:
            fraction = np.mean(transfers[-5:])
            w[3:5] = sum(w[3:5]) * np.array([fraction, 1 - fraction])

    observed = candidate.to_numpy()[first:]
    np.testing.assert_allclose(observed, expected, rtol=0, atol=1e-11, equal_nan=False,
                               err_msg="Overlay disagrees with causal reconstruction")
    return float(np.max(np.abs(expected - observed)))
