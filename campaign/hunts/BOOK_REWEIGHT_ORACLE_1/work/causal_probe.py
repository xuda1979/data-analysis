"""BOOK_REWEIGHT_ORACLE_1 — report-only CAUSAL probe: can any IS-only static in-book
rule capture part of the oracle headroom (+0.384 net OOS dSR)?

No seal. Purpose: decide whether a sealed in-book reweight HUNT is warranted, or
whether the oracle gap is pure hindsight (=> static in-book family causally closed).

Every candidate is a LAWFUL causal rule: fit ONLY on IS (<2017-01-01) via the
champion's own pipeline (fit_relw -> apply_brwt_cap -> cap_block(NG,0.28)), then
evaluated OOS. We test principled variance-reduction variants of the champion's
single SHRINK_D=0.70 max-Sharpe fit (NOT post-hoc sleeve exclusion):
  P<shrink>  : plain IS max-Sharpe at shrink in SHRINK_GRID
  B<shrink>  : bagged = bootstrap-average (B draws) of IS max-Sharpe fits
Also report IS-SR vs OOS-SR rank correlation across all candidates: if IS does not
predict OOS among lawful static reallocations, selection is impossible (family closed).

Run: .venv/bin/python campaign/hunts/BOOK_REWEIGHT_ORACLE_1/work/causal_probe.py
"""
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = "/home/david/software/data-analysis"
BUILDER = f"{ROOT}/campaign/scripts/rawew13v2_build.py"
CHAMP_CSV = f"{ROOT}/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"

OOS_START = pd.Timestamp("2017-01-02")
OOS_END = pd.Timestamp("2026-08-28")
IS_END = pd.Timestamp("2017-01-01")
SHRINK_GRID = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
N_BOOT = 120
BOOT_SEED = 20261130


def load_builder():
    spec = importlib.util.spec_from_file_location("rawew13v2_build", BUILDER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rawew13v2_build"] = mod
    spec.loader.exec_module(mod)
    mod.ROOT = ROOT
    return mod


def build_df(B):
    parts = {}
    for n in B.NAMES:
        s = B.load(B.PATHS[n])
        if n == "C5ngsum":
            s = s[s.index <= B.C5NGSUM_TRUNC]
        parts[n] = s.dropna()
    df = pd.DataFrame(parts)
    df = df.reindex(columns=list(B.NAMES))
    df = df[df.index >= "2008-03-31"]
    df = df[df.index <= B.VINTAGE_END]
    return df


def net_from_relw(B, df, relw):
    relw = pd.Series(relw, index=B.NAMES).astype(float)
    nav = (1 + df.fillna(0)).cumprod().shift(1).fillna(1.0)
    d2 = nav.div(nav.mean(axis=1), axis=0).mul(relw, axis=1)
    d2 = d2.div(d2.sum(axis=1), axis=0) * len(B.NAMES)
    Wg = d2 * (B.GEAR / len(B.NAMES))
    port = (df.fillna(0).values * Wg.values).sum(axis=1)
    to = (Wg.diff().abs().sum(axis=1)).fillna(0.0)
    return (pd.Series(port, index=df.index) - to * B.BPS / 1e4
            - np.maximum(B.GEAR - 1, 0) * B.RATE / 252)


def pipeline(B, isr, fit_relw_vec):
    """Apply champion post-fit caps to a raw fit vector -> lawful relw (sums 1)."""
    relw = pd.Series(fit_relw_vec, index=B.NAMES).astype(float)
    relw = B.apply_brwt_cap(relw, cap=B.W_BRWT_CAP)
    relw = B.cap_block(relw, B.NG_BLOCK, B.W_NG_CAP)
    relw = relw / relw.sum()
    return relw


def sr(r):
    r = np.asarray(r, float)
    return float(r.mean() / r.std(ddof=1) * np.sqrt(252))


def main():
    B = load_builder()
    df = build_df(B)
    idx = df.index
    om = np.asarray((idx >= OOS_START) & (idx <= OOS_END))
    champ = pd.read_csv(CHAMP_CSV, index_col=0).iloc[:, 0]
    champ.index = pd.to_datetime(champ.index)
    champ_v = champ.reindex(idx).values
    champ_oos = sr(champ_v[om])
    say = print
    say(f"[champ] OOS SR {champ_oos:.6f}  full {sr(champ_v):.6f}")

    isr = df[df.index < IS_END]  # keep ALL NAMES columns; fit_relw drops no-coverage sleeves itself

    results = []

    def record(tag, relw_json):
        relw = pd.Series(0.0, index=B.NAMES)
        for n, v in relw_json.items():
            relw[n] = v
        relw = relw / relw.sum()
        net = net_from_relw(B, df, relw.values)
        # IS SR: build IS net? IS selection metric uses returns on IS rows; report fit IS SR proxy
        # Use strategy-implied IS SR via cumprod on IS with same drift mechanics (approx = net on IS)
        is_net = net[net.index < IS_END]
        results.append({
            "tag": tag,
            "oos_sr": sr(net.values[om]),
            "full_sr": sr(net.values),
            "is_sr": sr(is_net.values),
            "weights": {n: float(relw[n]) for n in B.NAMES},
        })

    # ---- plain grid
    for sh in SHRINK_GRID:
        fit = B.fit_relw(isr, shrink_d=sh)
        rl = pipeline(B, isr, fit.values)
        record(f"P{sh:.2f}", rl.to_dict())

    # ---- bagged (bootstrap-average of IS max-Sharpe fits)
    rng = np.random.default_rng(BOOT_SEED)
    n = len(isr)
    for sh in [0.4, 0.5, 0.6, 0.7]:
        acc = np.zeros(len(B.NAMES))
        cov = []
        for _ in range(N_BOOT):
            pos = rng.integers(0, n, size=n)
            sample = isr.iloc[pos]
            try:
                f = B.fit_relw(sample, shrink_d=sh)
            except Exception:
                continue
            acc += f.values
            cov.append(1)
        acc /= max(len(cov), 1)
        rl = pipeline(B, isr, acc)
        record(f"B{sh:.2f}", rl.to_dict())

    # ---- summarize
    results.sort(key=lambda z: -z["oos_sr"])
    say("\n[rank by OOS SR]")
    for r in results:
        say(f"  {r['tag']:6s} OOS {r['oos_sr']:.6f}  full {r['full_sr']:.6f}  "
            f"IS {r['is_sr']:.6f}  dOOS {r['oos_sr']-champ_oos:+.6f}")

    oos = np.array([r["oos_sr"] for r in results])
    iss = np.array([r["is_sr"] for r in results])
    # Spearman-ish pearson on ranks
    def rank(a):
        return pd.Series(a).rank().values
    is_oos_corr = float(np.corrcoef(rank(iss), rank(oos))[0, 1])
    best = results[0]
    say(f"\n[best] {best['tag']} OOS {best['oos_sr']:.6f} dOOS {best['oos_sr']-champ_oos:+.6f}")
    say(f"[IS->OOS rank corr] {is_oos_corr:+.4f} (n={len(results)} candidates)")
    say(f"[gross oracle ceiling was +0.383958 net]")

    out = {
        "status": "REPORT_ONLY_NOT_A_HUNT",
        "champ_oos_sr": champ_oos,
        "gross_oracle_net_ceiling": 0.383958,
        "best_causal": best,
        "best_causal_dOOS": best["oos_sr"] - champ_oos,
        "is_oos_rank_corr": is_oos_corr,
        "n_candidates": len(results),
        "results": results,
    }
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "causal_probe.json"), "w") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
