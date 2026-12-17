"""Plan §7 "blocked placebo / selector-rerun null".

The plan (§7, Model selection and statistical evidence) states: "Null tests
must rerun the ENTIRE selector and costs; shuffling only a winning strategy's
net returns understates search bias." This module implements exactly that.

Method (blocked placebo):
  1. Build a NULL panel by stationary-block-bootstrapping the joint daily
     close-to-close return matrix with ONE common block index across all
     symbols, so cross-sectional correlation and short-block autocorrelation
     survive but any long-horizon signal->outcome alignment is destroyed. Price
     levels are rebuilt from the resampled returns (open = prior close);
     exogenous items (risk-free) stay real, and dividends/splits are cleared
     (a placebo path has no true ex-dates).
  2. Rerun the WHOLE registered selector (frontier.configs() — every B/A
     configuration) through the FROZEN runner on that null panel, with the same
     clocks and costs as the real measurement.
  3. Record the best-in-sample annualized Sharpe the selector "finds" in that
     null path. Repeating over many placebo panels yields the null distribution
     of the search-maximum.

The real best-in-sample Sharpe is then read against this distribution: if it
sits inside the null band, the headline is indistinguishable from what pure
search over this data's statistical character would produce. This is a
retrospective development diagnostic (pre-T0); it changes no gate and no
published number.

Run: .venv/bin/python research/baselines/run_selector_null.py
"""
from __future__ import annotations

import math

import numpy as np

from research.baselines.panel import UNIVERSE, Panel
from research.baselines.report import path_metrics
from research.baselines.runner import run_strategy


def _stationary_block_index(n: int, mean_block: int, rng) -> np.ndarray:
    """Politis-Romano stationary-bootstrap index into range(n), circular.
    Geometric block lengths with mean `mean_block`; deterministic given rng."""
    if n < 2:
        raise ValueError("need >= 2 observations")
    p = 1.0 / max(mean_block, 1)
    idx = np.empty(n, dtype=int)
    idx[0] = rng.integers(0, n)
    for i in range(n - 1):
        if rng.random() < p:
            idx[i + 1] = rng.integers(0, n)      # new block start
        else:
            idx[i + 1] = (idx[i] + 1) % n        # continue block (circular)
    return idx


def null_panel(panel: Panel, rng, mean_block: int = 21) -> Panel:
    """Rebuild a price panel from a common-index stationary-block resample of
    the joint close-to-close returns. Preserves the session calendar, per-asset
    marginal volatility and cross-sectional correlation; destroys the real
    temporal signal. open = prior close; volume kept as real liquidity (it is
    exogenous to the price null); dividends/splits cleared; risk-free kept real.
    """
    syms = [s for s in UNIVERSE if s in panel.close]
    n = panel.n()
    close = np.column_stack([np.asarray(panel.close[s], dtype=float) for s in syms])
    rets = close[1:] / close[:-1] - 1.0                      # (n-1) x N
    idx = _stationary_block_index(rets.shape[0], mean_block, rng)
    null_rets = rets[idx]
    null_close = np.empty_like(close)
    null_close[0] = close[0]
    for t in range(1, n):
        null_close[t] = null_close[t - 1] * (1.0 + null_rets[t - 1])

    open_, close_, volume = {}, {}, {}
    for j, s in enumerate(syms):
        c = null_close[:, j]
        close_[s] = c.tolist()
        open_[s] = [c[0]] + c[:-1].tolist()      # open = prior close (no gap)
        volume[s] = list(panel.volume[s])        # real liquidity, same calendar
    dividends = {s: {} for s in syms}
    splits = {s: {} for s in syms}
    return Panel(panel.sessions, open_, close_, volume, dividends, splits,
                 list(panel.rf_daily), list(panel.rf_annual_pct))


def best_in_sample_sharpe(panel: Panel, configs: list) -> tuple:
    """Run the FULL registered selector on `panel` and return (label, annSharpe)
    of the best-in-sample configuration by annualized Sharpe. Same runner,
    clocks and costs as the real measurement — nothing is shortcut."""
    best_label, best_sharpe = None, -math.inf
    for label, cfg in configs:
        r = run_strategy(panel, cfg)
        m = path_metrics(panel, r["days"], r["ledger"])
        sh = m["sharpe"]
        if sh is not None and sh > best_sharpe:
            best_label, best_sharpe = label, sh
    return best_label, best_sharpe


def null_distribution(panel: Panel, configs: list, reps: int,
                      seed: int = 20261106, mean_block: int = 21) -> dict:
    """Best-in-sample Sharpe over `reps` placebo panels. Returns the per-rep
    values plus summary stats and the real best-in-sample Sharpe read against
    them (percentile rank + z)."""
    rng = np.random.default_rng(seed)
    best = []
    labels = []
    for _ in range(reps):
        lbl, sh = best_in_sample_sharpe(null_panel(panel, rng, mean_block),
                                        configs)
        labels.append(lbl)
        best.append(sh)
    v = np.asarray(best, dtype=float)
    real_label, real_best = best_in_sample_sharpe(panel, configs)
    mean = float(v.mean())
    sd = float(v.std(ddof=1)) if v.size > 1 else 0.0
    z = (real_best - mean) / sd if sd > 0 else float("nan")
    pct = float((v < real_best).mean())
    return {
        "reps": reps, "mean_block": mean_block, "seed": seed,
        "null_best_sharpe": best, "null_best_label": labels,
        "null_mean": mean, "null_sd": sd,
        "null_min": float(v.min()), "null_max": float(v.max()),
        "real_best_label": real_label, "real_best_sharpe": real_best,
        "real_percentile": pct, "real_z": z,
        "outside_null_band": bool(abs(z) >= 2.0),
    }
