"""Plan §7 statistical-evidence diagnostics for the measured frontier.

The plan (§7 "Model selection and statistical evidence") requires, on top of the
§1 metric contract:
  - daily excess-return Sharpe with ordinary and autocorrelation-aware
    uncertainty, plus paired block-bootstrap intervals on the same dates;
  - the Deflated Sharpe Ratio (R15) as a selection/non-normality diagnostic,
    reported with the RAW trial count and a disclosed effective-trial
    sensitivity — never a "convenient" effective count as truth;
  - the Probability of Backtest Overfitting (R16) and blocked placebos as
    supplementary diagnostics. The blocked-placebo selector-rerun null lives
    in `selector_null.py` (it reruns the ENTIRE selector on block-resampled
    placebo panels, as the plan requires — not a shuffle of one net-return
    series, which would understate search bias).

This module implements only diagnostics. It never changes a §1 gate or a
published number; it asks whether the best-in-sample config survives the
multiple-testing and selection-bias haircuts it is exposed to. Every figure is
a retrospective development diagnostic on 2007-07-26..2026-11-03 (pre-T0), per
the data-exposure registry — not confirmation evidence.

References
  R15 Bailey & López de Prado (2014), "The Deflated Sharpe Ratio".
  R16 Bailey, Borwein, López de Prado & Zhu (2015), "The Probability of
      Backtest Overfitting" (CSCV).
  Politis & Romano (1994), stationary bootstrap.
"""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

_N = NormalDist()
EULER_GAMMA = 0.5772156649015329  # Euler-Mascheroni constant (DSR expectation)


# --------------------------------------------------------------------------- #
# Return-series extraction
# --------------------------------------------------------------------------- #
def daily_excess_returns(panel, days) -> list[float]:
    """r_t - rf_t over the runner day path, aligned by session. The first day is
    a pre-interval mark (nav[0]); returns accrue from index 1 (metrics.py)."""
    rets = [days[i].nav / days[i - 1].nav - 1.0 for i in range(1, len(days))]
    rf = [panel.rf_daily[panel.idx(days[i].session)] for i in range(1, len(days))]
    return [r - f for r, f in zip(rets, rf)]


def _per_sample_sharpe(x: np.ndarray) -> float:
    if x.size < 2:
        return 0.0
    sd = x.std(ddof=1)
    return float(x.mean() / sd) if sd > 0 else 0.0


# --------------------------------------------------------------------------- #
# R15 — Deflated Sharpe Ratio
# --------------------------------------------------------------------------- #
def expected_max_sharpe(var_sr: float, n_trials: int) -> float:
    """E[max of N iid null Sharpes] ≈ sqrt(Var) * [ (1-γ)Φ⁻¹(1-1/N)
    + γ Φ⁻¹(1-1/(N e)) ], Var = variance of the per-sample Sharpe estimates
    across trials (Bailey & López de Prado 2014, eq. 4)."""
    if n_trials < 1:
        raise ValueError("n_trials must be >= 1")
    if n_trials == 1 or var_sr <= 0:
        return 0.0
    a = _N.inv_cdf(1.0 - 1.0 / n_trials)
    b = _N.inv_cdf(1.0 - 1.0 / (n_trials * math.e))
    return math.sqrt(var_sr) * ((1.0 - EULER_GAMMA) * a + EULER_GAMMA * b)


def deflated_sharpe_ratio(returns, n_trials: int,
                          var_sr_across_trials: float) -> dict:
    """DSR = Φ( (SR - SR0)·sqrt(T-1) / sqrt(1 - γ3·SR + ((γ4-1)/4)·SR²) ).

    SR is the PER-SAMPLE (daily) Sharpe of `returns`; γ3/γ4 are the skewness and
    (non-excess) kurtosis of the same series; SR0 is the expected maximum Sharpe
    under N trials with cross-trial variance `var_sr_across_trials`. Returns the
    probability that the true Sharpe exceeds SR0 (higher = more robust)."""
    x = np.asarray(returns, dtype=float)
    T = x.size
    if T < 3:
        raise ValueError("need >= 3 observations for DSR")
    sr = _per_sample_sharpe(x)
    m = x.mean()
    sd = x.std(ddof=1)
    z = (x - m) / sd if sd > 0 else np.zeros_like(x)
    skew = float((z ** 3).mean()) if sd > 0 else 0.0
    kurt = float((z ** 4).mean()) if sd > 0 else 3.0  # non-excess (normal = 3)
    sr0 = expected_max_sharpe(var_sr_across_trials, n_trials)
    denom = 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * sr * sr
    denom = math.sqrt(denom) if denom > 0 else float("nan")
    stat = (sr - sr0) * math.sqrt(T - 1) / denom
    dsr = _N.cdf(stat) if not math.isnan(stat) else float("nan")
    return {
        "sharpe_per_sample": sr,
        "sharpe_annualized": sr * math.sqrt(252.0),
        "skew": skew,
        "kurtosis_non_excess": kurt,
        "T": T,
        "n_trials": n_trials,
        "expected_max_sharpe_per_sample": sr0,
        "expected_max_sharpe_annualized": sr0 * math.sqrt(252.0),
        "dsr": dsr,
    }


# --------------------------------------------------------------------------- #
# R16 — Probability of Backtest Overfitting (CSCV)
# --------------------------------------------------------------------------- #
def pbo_cscv(returns_matrix: np.ndarray, n_blocks: int = 16) -> dict:
    """Combinatorially-Symmetric Cross-Validation PBO.

    returns_matrix: T×N (rows = dates, columns = configs). Split the T rows into
    `n_blocks` contiguous blocks (must be even). For every subset of n_blocks/2
    blocks used as in-sample (IS), the complement is OOS; rank configs by Sharpe
    in each, and record the IS-best config's OOS relative rank. PBO is the
    fraction of splits in which the IS-best config lands in the OOS bottom half
    (logit λ ≤ 0). Efficient via per-block sufficient statistics (mean/var)."""
    R = np.asarray(returns_matrix, dtype=float)
    T, N = R.shape
    if n_blocks % 2 != 0 or n_blocks < 2:
        raise ValueError("n_blocks must be even and >= 2")
    if N < 2:
        raise ValueError("PBO needs >= 2 configs")
    edges = np.linspace(0, T, n_blocks + 1, dtype=int)
    blk_cnt, blk_sum, blk_sq = [], [], []
    for b in range(n_blocks):
        seg = R[edges[b]:edges[b + 1], :]
        blk_cnt.append(seg.shape[0])
        blk_sum.append(seg.sum(axis=0))
        blk_sq.append((seg ** 2).sum(axis=0))
    blk_cnt = np.array(blk_cnt, float)          # (S,)
    blk_sum = np.array(blk_sum)                  # (S, N)
    blk_sq = np.array(blk_sq)                    # (S, N)

    tot_cnt = blk_cnt.sum()
    tot_sum = blk_sum.sum(axis=0)
    tot_sq = blk_sq.sum(axis=0)

    from itertools import combinations
    half = n_blocks // 2
    logits = []
    n_splits = 0
    for is_blocks in combinations(range(n_blocks), half):
        is_idx = list(is_blocks)
        ic = blk_cnt[is_idx].sum()
        isum = blk_sum[is_idx].sum(axis=0)
        isq = blk_sq[is_idx].sum(axis=0)
        oc = tot_cnt - ic
        osum = tot_sum - isum
        osq = tot_sq - isq
        if ic < 2 or oc < 2:
            continue
        is_sr = _sharpe_vec(isum, isq, ic)
        o_sr = _sharpe_vec(osum, osq, oc)
        best = int(np.argmax(is_sr))            # IS-selected config
        # OOS rank of the selected config, ascending (best OOS = N)
        rank = int((o_sr < o_sr[best]).sum() + (o_sr == o_sr[best]).sum())
        omega = rank / (N + 1.0)                 # in (0,1)
        omega = min(max(omega, 1e-9), 1 - 1e-9)
        logits.append(math.log(omega / (1.0 - omega)))
        n_splits += 1
    logits = np.array(logits)
    pbo = float((logits <= 0).mean()) if logits.size else float("nan")
    return {
        "pbo": pbo,
        "n_splits": n_splits,
        "n_blocks": n_blocks,
        "n_configs": N,
        "mean_oos_logit": float(logits.mean()) if logits.size else float("nan"),
    }


def _sharpe_vec(s_sum: np.ndarray, s_sq: np.ndarray, n: float) -> np.ndarray:
    """Per-sample Sharpe from sufficient stats, per column (no annualization)."""
    mean = s_sum / n
    var = (s_sq - n * mean * mean) / (n - 1.0)
    var = np.where(var > 0, var, np.nan)
    return mean / np.sqrt(var)


# --------------------------------------------------------------------------- #
# Stationary block bootstrap Sharpe interval
# --------------------------------------------------------------------------- #
def effective_sample_size(returns, max_lag: int = 126) -> dict:
    """Autocorrelation-based effective sample size (plan §7: disclose ESS).

    ESS = T / (1 + 2·Σ_{k=1..K} ρ_k), K = first lag where the sample
    autocorrelation is no longer significantly positive (ρ_k ≤ 0) or `max_lag`.
    A serially independent series gives ESS ≈ T; strong positive
    autocorrelation (overlapping/trending daily excess returns) shrinks it."""
    x = np.asarray(returns, dtype=float)
    T = x.size
    if T < 3:
        raise ValueError("need >= 3 observations")
    z = x - x.mean()
    denom = float((z * z).sum())
    if denom == 0:
        return {"n": T, "ess": float(T), "sum_rho": 0.0, "k_used": 0}
    K = min(max_lag, T - 1)
    sum_rho = 0.0
    k_used = 0
    for k in range(1, K + 1):
        rho = float((z[:-k] * z[k:]).sum()) / denom
        if rho <= 0.0:
            break
        sum_rho += rho
        k_used = k
    factor = 1.0 + 2.0 * sum_rho
    ess = T / factor if factor > 0 else float(T)
    return {"n": T, "ess": float(ess), "sum_rho": sum_rho, "k_used": k_used}


def paired_block_bootstrap_sharpe_diff(port, bench, mean_block: int = 21,
                                       n_boot: int = 4000, alpha: float = 0.05,
                                       seed: int = 20261104) -> dict:
    """Paired stationary block bootstrap of the annualized Sharpe DIFFERENCE
    (portfolio − benchmark) on the SAME resampled date blocks (plan §7:
    'paired ... bootstrap on the same portfolio and benchmark dates').

    port/bench are equal-length daily excess-return series. Pairing the block
    indices preserves their contemporaneous covariance, so the CI is for the
    Sharpe difference (excess-Sharpe edge), not two independent CIs read
    together."""
    a = np.asarray(port, dtype=float)
    b = np.asarray(bench, dtype=float)
    if a.size != b.size:
        raise ValueError("port and bench must be equal length")
    T = a.size
    if T < 2:
        raise ValueError("need >= 2 observations")
    rng = np.random.default_rng(seed)
    p = 1.0 / max(mean_block, 1)
    diffs = np.empty(n_boot)
    for k in range(n_boot):
        idx = np.empty(T, dtype=int)
        idx[0] = rng.integers(0, T)
        i = 0
        while i < T - 1:
            if rng.random() < p:
                idx[i + 1] = rng.integers(0, T)
            else:
                idx[i + 1] = (idx[i] + 1) % T
            i += 1
        sa = a[idx]; sb = b[idx]
        sda = sa.std(ddof=1); sdb = sb.std(ddof=1)
        ra = (sa.mean() / sda) if sda > 0 else 0.0
        rb = (sb.mean() / sdb) if sdb > 0 else 0.0
        diffs[k] = (ra - rb) * math.sqrt(252.0)
    lo, hi = np.quantile(diffs, [alpha / 2.0, 1.0 - alpha / 2.0])
    sa_full = _per_sample_sharpe(a) * math.sqrt(252.0)
    sb_full = _per_sample_sharpe(b) * math.sqrt(252.0)
    return {
        "sharpe_port_ann": sa_full,
        "sharpe_bench_ann": sb_full,
        "sharpe_diff_ann": sa_full - sb_full,
        "ci_low": float(lo),
        "ci_high": float(hi),
        "alpha": alpha,
        "mean_block": mean_block,
        "n_boot": n_boot,
        "excludes_zero": bool(lo > 0.0 or hi < 0.0),
    }


# --------------------------------------------------------------------------- #
# Valuation concern: smooth / stale prices (plan §7 line 505)
# --------------------------------------------------------------------------- #
def stale_price_report(panel, symbols=None, symbols_note: dict | None = None,
                       run_threshold: int = 3) -> dict:
    """Mark smooth or stale prices as a valuation concern (plan §7: 'Daily NAV
    includes non-trade days and accrued cash, not only winning trades ... Mark
    smooth or stale prices as a valuation concern').

    A close equal to the prior close is a zero-return day. For a liquid equity
    or bond ETF that is a rare stale print; a run of them inflates risk-adjusted
    metrics by understating volatility (a smoothed series). A cash-proxy ETF such
    as BIL carries its return as distributions, so a long run of flat closes is
    expected and NOT a data defect — it is disclosed, not excused silently.

    For each symbol this returns:
      - zero_return_days / n_days / zero_return_fraction
      - longest_flat_run  (max consecutive identical closes)
      - flagged           (longest_flat_run >= run_threshold)
    plus a per-symbol `note` for the caller to annotate expected case (BIL).

    This is a *diagnostic*: it changes no gate, metric or NAV. It exists so the
    valuation concern the plan requires marking is recorded with the returns."""
    syms = list(symbols) if symbols is not None else list(panel.close.keys())
    notes = symbols_note or {}
    out = {"run_threshold": run_threshold, "symbols": {}}
    flagged = []
    for s in syms:
        c = panel.close[s]
        n = len(c)
        zero = 0
        best = run = 0
        for i in range(1, n):
            if c[i] == c[i - 1]:
                zero += 1
                run += 1
                best = max(best, run)
            else:
                run = 0
        frac = zero / (n - 1) if n > 1 else 0.0
        is_flagged = best >= run_threshold
        out["symbols"][s] = {
            "zero_return_days": zero,
            "n_days": n - 1,
            "zero_return_fraction": frac,
            "longest_flat_run": best,
            "flagged": is_flagged,
            "note": notes.get(s, ""),
        }
        if is_flagged:
            flagged.append(s)
    out["flagged_symbols"] = flagged
    return out


def block_bootstrap_sharpe_ci(returns, mean_block: int = 21, n_boot: int = 2000,
                              alpha: float = 0.05, seed: int = 20261104) -> dict:
    """Politis-Romano stationary bootstrap CI for the annualized Sharpe.

    Geometric block lengths with mean `mean_block`; circular wrap. Deterministic
    via `seed` so the record is reproducible."""
    x = np.asarray(returns, dtype=float)
    T = x.size
    if T < 2:
        raise ValueError("need >= 2 observations")
    rng = np.random.default_rng(seed)
    p = 1.0 / max(mean_block, 1)
    out = np.empty(n_boot)
    for b in range(n_boot):
        idx = np.empty(T, dtype=int)
        i = 0
        idx[0] = rng.integers(0, T)
        while i < T - 1:
            if rng.random() < p:
                idx[i + 1] = rng.integers(0, T)      # new block start
            else:
                idx[i + 1] = (idx[i] + 1) % T        # continue block (circular)
            i += 1
        s = x[idx]
        sd = s.std(ddof=1)
        out[b] = (s.mean() / sd) if sd > 0 else 0.0
    out *= math.sqrt(252.0)
    lo, hi = np.quantile(out, [alpha / 2.0, 1.0 - alpha / 2.0])
    ann = _per_sample_sharpe(x) * math.sqrt(252.0)
    return {
        "sharpe_annualized": ann,
        "ci_low": float(lo),
        "ci_high": float(hi),
        "alpha": alpha,
        "mean_block": mean_block,
        "n_boot": n_boot,
        "excludes_zero": bool(lo > 0.0),
    }
