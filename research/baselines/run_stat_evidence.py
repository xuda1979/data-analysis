"""Plan §7 statistical-evidence deliverable for the measured frontier.

Replays the same registered development configs as frontier.py (reusing
configs()) and emits the plan-required selection diagnostics on their daily
excess-return series:

  - Deflated Sharpe Ratio (R15) for the best-in-sample config, reported with
    the RAW registered trial count and an effective-trial sensitivity;
  - Probability of Backtest Overfitting (R16, CSCV) across the config panel,
    with an empirically-calibrated null (CSCV is upward-biased; see note);
  - Stationary block-bootstrap Sharpe confidence interval for the best config.

No gate or published number changes. Every figure is a retrospective
development diagnostic on 2007-07-26..2026-11-03 (pre-T0) per the
data-exposure registry — not confirmation evidence.

Run: .venv/bin/python research/baselines/run_stat_evidence.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines import stat_evidence as se
from research.baselines.frontier import END, configs
from research.baselines.panel import load_panel
from research.baselines.report import path_metrics
from research.baselines.runner import run_strategy

RAW_TRIALS = 24          # protocol trial_budget.max_development_configs
EFFECTIVE_TRIALS = (5, 10, 20, RAW_TRIALS)  # disclosed correlation sensitivity
PBO_BLOCKS = 16
PBO_NULL_REPS = 30       # pure-noise replicates to calibrate the CSCV null


def pbo_null(T: int, N: int, n_blocks: int, reps: int = PBO_NULL_REPS,
             seed: int = 20261105) -> dict:
    """Empirical CSCV null at the exact real panel shape (T obs x N configs).
    CSCV does not center at 0.5 in finite samples, so the null must be
    measured rather than assumed; the real PBO is read against this band."""
    rng = np.random.default_rng(seed)
    vals = [se.pbo_cscv(rng.normal(0.0, 0.01, (T, N)), n_blocks=n_blocks)["pbo"]
            for _ in range(reps)]
    v = np.asarray(vals)
    return {"mean": float(v.mean()), "sd": float(v.std(ddof=1)),
            "min": float(v.min()), "max": float(v.max()), "reps": reps}


def main() -> int:
    panel = load_panel(end=END)
    labels, series = [], []
    for label, cfg in configs():
        r = run_strategy(panel, cfg)
        series.append(se.daily_excess_returns(panel, r["days"]))
        labels.append((label, path_metrics(panel, r["days"], r["ledger"])))

    # Align on common length (all configs trade the same panel, so equal).
    T = min(len(s) for s in series)
    R = np.column_stack([np.asarray(s[:T]) for s in series])  # T x N

    # Per-config daily (per-sample) Sharpe -> cross-trial variance for SR0.
    per_sample = np.array([se._per_sample_sharpe(R[:, j]) for j in range(R.shape[1])])
    var_sr = float(np.var(per_sample, ddof=1))

    # Best-in-sample by annualized Sharpe (the frontier headline).
    ann = per_sample * math.sqrt(252.0)
    best_j = int(np.argmax(np.where(np.isfinite(ann), ann, -9)))
    best_label, best_m = labels[best_j]

    dsr_raw = se.deflated_sharpe_ratio(R[:, best_j], RAW_TRIALS, var_sr)
    dsr_sens = {k: se.deflated_sharpe_ratio(R[:, best_j], k, var_sr)["dsr"]
                for k in EFFECTIVE_TRIALS}
    pbo = se.pbo_cscv(R, n_blocks=PBO_BLOCKS)
    # Block-length sensitivity (plan §7: 21/63/126-session blocks).
    ci_by_block = {mb: se.block_bootstrap_sharpe_ci(R[:, best_j], mean_block=mb, n_boot=4000)
                   for mb in (21, 63, 126)}
    ess = se.effective_sample_size(R[:, best_j])
    # Paired portfolio-vs-benchmark Sharpe difference on the SAME resampled
    # dates (plan §7). Benchmark = B4, the primary control (P3/P4).
    bench_j = next(j for j, (lbl, _) in enumerate(labels) if lbl == "B4")
    paired = se.paired_block_bootstrap_sharpe_diff(R[:, best_j], R[:, bench_j],
                                                   mean_block=21, n_boot=4000)

    # ---- report ----
    print(f"panel: {T} daily excess-return obs across {R.shape[1]} configs "
          f"(end={END}); raw trial budget {RAW_TRIALS}")
    print(f"best-in-sample by Sharpe: {best_label}  "
          f"(ann Sharpe {best_m['sharpe']:.3f}, CAGR {best_m['cagr']*100:.2f}%, "
          f"MaxDD {best_m['maxdd']*100:.2f}%)")
    print()
    print("Deflated Sharpe Ratio (R15)")
    print(f"  raw N={RAW_TRIALS}:     DSR={dsr_raw['dsr']:.4f}  "
          f"(SR_ann {dsr_raw['sharpe_annualized']:.3f} vs E[max|null] {dsr_raw['expected_max_sharpe_annualized']:.3f})")
    for k, v in dsr_sens.items():
        print(f"  N_eff={k:<3}:        DSR={v:.4f}")
    print(f"  skew {dsr_raw['skew']:+.3f}, kurtosis {dsr_raw['kurtosis_non_excess']:.3f}, "
          f"cross-trial SR sd(ann) {math.sqrt(var_sr)*math.sqrt(252):.3f}")
    print()
    null = pbo_null(T, R.shape[1], PBO_BLOCKS)
    z = (pbo["pbo"] - null["mean"]) / null["sd"] if null["sd"] > 0 else float("nan")
    print("Probability of Backtest Overfitting (R16, CSCV, %d blocks)" % PBO_BLOCKS)
    print(f"  PBO={pbo['pbo']:.4f} over {pbo['n_splits']} splits, "
          f"mean OOS logit {pbo['mean_oos_logit']:+.3f}")
    print(f"  null at exact shape (T={T}, N={R.shape[1]}, {PBO_NULL_REPS} reps): "
          f"{null['mean']:.3f} +/- {null['sd']:.3f} "
          f"[{null['min']:.3f}, {null['max']:.3f}]; real z = {z:+.2f} sigma")
    verdict = ("inside the null band -> indistinguishable from overfitting"
               if abs(z) < 2 else "outside the null band")
    print(f"  verdict: {verdict}")
    print()
    print("Block-bootstrap Sharpe CI (stationary, 4000 resamples) — block sensitivity")
    for mb, c in ci_by_block.items():
        print(f"  mean block {mb:>3}: ann Sharpe {c['sharpe_annualized']:.3f} "
              f"[{c['ci_low']:.3f}, {c['ci_high']:.3f}] at {100*(1-c['alpha']):.0f}%; "
              f"excludes 0: {c['excludes_zero']}")
    print(f"  effective sample size (autocorr): {ess['ess']:.0f} of {ess['n']} "
          f"(sum rho {ess['sum_rho']:.3f} over {ess['k_used']} lags)")

    print()
    print("Paired Sharpe-difference bootstrap vs B4 control (same resampled dates)")
    print(f"  port {paired['sharpe_port_ann']:.3f} − bench {paired['sharpe_bench_ann']:.3f} "
          f"= {paired['sharpe_diff_ann']:+.3f}, 95% CI "
          f"[{paired['ci_low']:+.3f}, {paired['ci_high']:+.3f}]; "
          f"excludes 0: {paired['excludes_zero']}")

    # Plan §7 line 505: mark smooth/stale prices as a valuation concern. BIL is
    # a T-bill proxy whose return is distributions, not price — its long flat
    # runs are annotated as expected, not a defect; equity/bond ETFs are not.
    stale = se.stale_price_report(
        panel,
        symbols_note={"BIL": "cash proxy: return accrues as distributions, flat "
                             "close is expected (not a stale-data defect)"},
    )
    print()
    print("Valuation concern — smooth/stale prices (plan §7 line 505)")
    for sym, r in stale["symbols"].items():
        tag = " FLAGGED" if r["flagged"] else ""
        print(f"  {sym}: {r['zero_return_fraction']*100:5.2f}% flat closes, "
              f"longest run {r['longest_flat_run']}{tag}")

    out = {
        "end": END, "n_obs": T, "n_configs": int(R.shape[1]),
        "raw_trials": RAW_TRIALS,
        "best_label": best_label,
        "best_metrics": best_m,
        "dsr_raw": dsr_raw,
        "dsr_effective": dsr_sens,
        "pbo": pbo,
        "pbo_null": {**null, "real_z": z},
        "bootstrap_ci_by_block": {str(k): v for k, v in ci_by_block.items()},
        "effective_sample_size": ess,
        "paired_diff_vs_B4": paired,
        "stale_price_report": stale,
    }
    Path(ROOT / "research/baselines/STAT_EVIDENCE.json").write_text(
        json.dumps(out, indent=1, sort_keys=True))
    print(f"\nwrote research/baselines/STAT_EVIDENCE.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
