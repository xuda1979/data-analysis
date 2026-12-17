"""
FRONTIER_BOUNDS_1 / part 4c - REPORT-ONLY causal long-short sleeve probe.
No seal. Decides whether a sealed long-short (sign-free) sleeve tilt HUNT is
warranted, or whether the +0.863 hindsight LS headroom is pure overfit (=> LS
class causally CLOSED, matching every prior lever).

Every candidate is a LAWFUL causal rule: fit ONLY on IS (<2017-01-01) by an
IS max-Sharpe tangency on the 12 sleeve streams ALLOWING NEGATIVE weights
(sign-free, ||w||_1 = 1), then evaluate OOS. This is the sign-free analogue of
the closed reweight/wf_refit family:
  LS<shrink>      : IS tangency w ~ shrunk_cov^-1 mu, shrink in grid, unit gross
  LSB<shrink>     : bagged = bootstrap-average of IS tangency fits
Two framings measured against the champion:
  REPLACEMENT book   R = F @ w_ls
  ADDITIVE OVERLAY   O = C + lambda*(F @ w_ls), lambda in grid  (champion preserved)
Report OOS SR, dSR vs champ, CAGR giveup (G2), MDD (G3), and IS->OOS rank corr.
If no causal candidate clears +0.15, the LS class is closed causally.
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
LAM_GRID = [0.25, 0.5, 1.0]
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


def sr(r):
    r = np.asarray(r, float)
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.clip(r, -0.999, None)))) - 1.0)


def mdd(r):
    nav = np.cumprod(1.0 + r)
    peak = np.maximum.accumulate(nav)
    return float((nav / peak - 1.0).min())


def is_tangency(X_is, shrink_d):
    """Sign-free IS max-Sharpe weights on sleeve columns X_is (T x k), unit gross.
    w ~ emean of Sigma_shrunk^-1 mu ; Sigma_shrunk = (1-d)*Sigma + d*diag(Sigma).
    Floors near-zero-var sleeves (CFX4 unpinned but ~0) to avoid blowup."""
    mu = X_is.mean(axis=0)
    Sig = np.cov(X_is, rowvar=False, ddof=1)
    dg = np.diag(np.diag(Sig))
    Sig = (1.0 - shrink_d) * Sig + shrink_d * dg
    d = np.diag(Sig).copy()
    d[d < 1e-12] = 1e-12
    Sig = Sig + np.diag(np.where(np.diag(Sig) < 1e-12, 1e-12, 0.0))
    try:
        w = np.linalg.solve(Sig, mu)
    except np.linalg.LinAlgError:
        w = np.linalg.lstsq(Sig, mu, rcond=None)[0]
    n1 = np.abs(w).sum()
    if n1 <= 1e-14:
        return np.zeros_like(w)
    return w / n1


def main():
    B = load_builder()
    df = build_df(B)
    idx = df.index
    F = df.fillna(0.0).values
    names = list(df.columns)
    om = np.asarray((idx >= OOS_START) & (idx <= OOS_END))
    im = np.asarray(idx < IS_END)
    champ = pd.read_csv(CHAMP_CSV, index_col=0).iloc[:, 0]
    champ.index = pd.to_datetime(champ.index)
    C = champ.reindex(idx).values
    champ_oos = sr(C[om]); champ_cagr = cagr(C); champ_mdd = mdd(C)
    say = print
    say(f"[champ] OOS SR {champ_oos:.6f}  full {sr(C):.6f}  CAGR {champ_cagr:.4f}  MDD {champ_mdd:.4f}")

    X_is = F[im]

    results = []

    def eval_vec(tag, w_ls, lam, framing):
        tilt = F @ w_ls
        if framing == "overlay":
            book = C + lam * tilt
        else:  # replacement
            book = tilt
        dsr = sr(book[om]) - champ_oos
        results.append({
            "tag": tag, "framing": framing, "lam": lam,
            "oos_sr": sr(book[om]), "full_sr": sr(book),
            "is_sr": sr(book[im]),
            "dsr": dsr,
            "cagr": cagr(book), "cagr_give_pp": (champ_cagr - cagr(book)) * 100.0,
            "mdd": mdd(book),
            "gross_short": float(np.abs(w_ls[w_ls < 0]).sum()),
            "weights": {n: float(round(x, 4)) for n, x in zip(names, w_ls)},
        })

    # ---- plain grid
    for sh in SHRINK_GRID:
        w = is_tangency(X_is, sh)
        eval_vec(f"LS{sh:.2f}", w, 0.0, "replacement")
        for lam in LAM_GRID:
            eval_vec(f"LS{sh:.2f}@l{lam:.2f}", w, lam, "overlay")

    # ---- bagged sign-free tangency
    rng = np.random.default_rng(BOOT_SEED)
    n = len(X_is)
    for sh in [0.4, 0.5, 0.6, 0.7]:
        acc = np.zeros(len(names)); cnt = 0
        for _ in range(N_BOOT):
            pos = rng.integers(0, n, size=n)
            acc += is_tangency(X_is[pos], sh); cnt += 1
        acc /= max(cnt, 1)
        n1 = np.abs(acc).sum()
        if n1 > 0:
            acc /= n1
        eval_vec(f"LSB{sh:.2f}", acc, 0.0, "replacement")
        for lam in LAM_GRID:
            eval_vec(f"LSB{sh:.2f}@l{lam:.2f}", acc, lam, "overlay")

    results.sort(key=lambda z: -z["dsr"])
    say("\n[rank by OOS dSR vs champ]")
    for r in results[:15]:
        say(f"  {r['tag']:16s} {r['framing']:11s} OOS {r['oos_sr']:.4f}  "
            f"dSR {r['dsr']:+.4f}  give {r['cagr_give_pp']:+.3f}pp  "
            f"MDD {r['mdd']:+.4f}  short {r['gross_short']:.2f}")

    oos = np.array([r["oos_sr"] for r in results])
    iss = np.array([r["is_sr"] for r in results])
    rk = lambda a: pd.Series(a).rank().values
    is_oos_corr = float(np.corrcoef(rk(iss), rk(oos))[0, 1])
    best = results[0]
    clear = best["dsr"] >= 0.15
    say(f"\n[best] {best['tag']} {best['framing']} dSR {best['dsr']:+.6f}")
    say(f"[IS->OOS rank corr] {is_oos_corr:+.4f} (n={len(results)})")
    say(f"[G1 +0.150] causal LS clears? {clear}")

    out = {
        "status": "REPORT_ONLY_NOT_A_HUNT",
        "champ_oos_sr": champ_oos, "champ_cagr": champ_cagr, "champ_mdd": champ_mdd,
        "hindsight_ls_bound_dsr": 0.863057,
        "best_causal": best,
        "best_causal_dsr": best["dsr"],
        "clears_g1": bool(clear),
        "is_oos_rank_corr": is_oos_corr,
        "verdict": "LS_CAUSAL_CLEARS_G1_HUNT_WARRANTED" if clear else "LS_CAUSAL_CANNOT_CLEAR_G1_CLASS_CLOSED",
        "n_candidates": len(results),
        "results": results,
    }
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "ls_causal_probe.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    say("VERDICT:", out["verdict"])


if __name__ == "__main__":
    main()
