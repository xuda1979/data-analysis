#!/usr/bin/env python3
"""FRONTIER_BOUNDS_3 — report-only G2-constrained hindsight oracle on the UNLEVERED ETF
asset-class axis (SPY/VEA/VWO/IEF/TLT/TIP/GLD/BIL) blended into the champion.

REPORT_ONLY_NOT_A_HUNT: no seal, no candidate weight vector, no gate statistic on a
tradeable rule. Mirrors FRONTIER_BOUNDS_1/2 convention. Purpose: before spending a sealed
cycle, test the feasibility ceiling of the one remaining lawful seam — a genuinely NEW data
axis (plain long-only asset-class ETF beta, absent from the 12 futures/spread/rates sleeves —
on-disk at research/data/panel/, Yahoo-v8 adjclose, full 2000..2026, all 8 inception before
the 2008-03-31 champion start, zero nulls).

Question: does there EXIST a static long-only weight vector over
{champion, SPY, VEA, VWO, IEF, TLT, TIP, GLD, BIL} summing to gross 1.0 that clears
G1 (OOS dSR >= +0.150) at G2 (full-window CAGR sacrifice <= 0.5pp)? The oracle sees the
full sample when choosing weights, so its OOS dSR is an UPPER BOUND on any causal static
rule. If the oracle cannot clear +0.150, no static blend can.

Metrics use sealed conventions: SR=mean/std(ddof=1)*sqrt(252); CAGR=exp(252*mean(log1p))-1;
OOS=2017-01-02..2026-08-28; G2 tol = 0.5pp full-window CAGR.

Run: .venv/bin/python campaign/hunts/FRONTIER_BOUNDS_3/work/etf_oracle.py
"""
import json, os, numpy as np, pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHAMP = ROOT / "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL = ROOT / "research/data/panel"
ETFS = ["SPY", "VEA", "VWO", "IEF", "TLT", "TIP", "GLD", "BIL"]
OOS_START = pd.Timestamp("2017-01-02")
G2_TOL = 0.005

def sr(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else np.nan

def cagr(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    return float(np.exp(252.0 * np.mean(np.log1p(r))) - 1.0)

def load_champ():
    df = pd.read_csv(CHAMP, index_col=0)
    df.index = pd.to_datetime(df.index)
    return df["ret"].astype(float)

def load_etf_ret(sym, champ_index):
    """Total-return daily ret from Yahoo-v8 adjclose, aligned onto the champion calendar by
    level-reindex+ffill (non-trading day -> 0 return), first row = 0."""
    d = json.load(open(PANEL / f"{sym}.json"))
    bars = d["bars"]
    dates = pd.to_datetime([b["data"]["date"] for b in bars])
    adj = pd.Series([b["data"]["adjclose"] for b in bars], index=dates).sort_index()
    adj = adj[~adj.index.duplicated(keep="last")]
    lvl = adj.reindex(champ_index, method="ffill").ffill().bfill()
    ret = lvl.pct_change().fillna(0.0)
    return ret

def build():
    champ = load_champ()
    idx = champ.index
    cols = {"CHAMP": champ.values}
    for s in ETFS:
        cols[s] = load_etf_ret(s, idx).values
    M = pd.DataFrame(cols, index=idx)
    return M

def metrics(r, idx):
    r = np.asarray(r, float)
    oos = idx >= OOS_START
    return sr(r), sr(r[oos]), cagr(r), float(np.min(np.minimum.accumulate(r)))

def mdd(r):
    nav = np.cumprod(1.0 + np.asarray(r, float))
    peak = np.maximum.accumulate(nav)
    return float(np.min(nav / peak - 1.0))

def score(weights, M, idx, names):
    w = np.asarray(weights, float)
    r = M[names].values @ w
    full_sr = sr(r); oos = idx >= OOS_START
    return {"w": dict(zip(names, w.tolist())), "full_sr": full_sr, "oos_sr": sr(r[oos]),
            "cagr": cagr(r), "mdd": mdd(r)}

def main():
    M = build()
    idx = M.index
    names = list(M.columns)  # CHAMP + 8 ETFs
    r_champ = M["CHAMP"].values
    base_full, oos = sr(r_champ), idx >= OOS_START
    base_oos_sr = sr(r_champ[oos]); base_cagr = cagr(r_champ); base_mdd = mdd(r_champ)
    print(f"champion: full SR {base_full:.6f}  OOS SR {base_oos_sr:.6f}  CAGR {base_cagr:.6f}  MDD {base_mdd:.6f}")
    print(f"champion rows {len(idx)}  {idx[0].date()}..{idx[-1].date()}")

    # per-ETF standalone diagnostics on champion window
    diag = {}
    for s in ETFS:
        v = M[s].values
        diag[s] = {"full_sr": sr(v), "oos_sr": sr(v[oos]), "cagr": cagr(v), "mdd": mdd(v),
                   "corr_champ_full": float(np.corrcoef(v, r_champ)[0, 1]),
                   "corr_champ_oos": float(np.corrcoef(v[oos], r_champ[oos])[0, 1])}
        print(f"  {s:4s}: full SR {diag[s]['full_sr']:.3f}  OOS SR {diag[s]['oos_sr']:.3f}  "
              f"corr(champ) full {diag[s]['corr_champ_full']:+.3f} OOS {diag[s]['corr_champ_oos']:+.3f}")

    results = {"champion": {"full_sr": base_full, "oos_sr": base_oos_sr, "cagr": base_cagr,
                            "mdd": base_mdd, "rows": len(idx), "start": str(idx[0].date()),
                            "end": str(idx[-1].date())},
               "etf_diag": diag, "single_sweep": {}, "greedy_multi": {}, "dirichlet": {}}

    # ---- Arm A: single-ETF, champion reduced by w, sweep w in [0,0.60] (greedy G2-constrained)
    print("\n== single-ETF sweep (max OOS dSR s.t. CAGR sacrifice <= 0.5pp) ==")
    for s in ETFS:
        best = None; best_any = None
        for w in np.arange(0.0, 0.6001, 0.005):
            r = (1.0 - w) * r_champ + w * M[s].values
            o = sr(r[oos]); c = cagr(r); d = o - base_oos_sr; sac = base_cagr - c
            rec = {"w": float(w), "oos_dsr": float(d), "oos_sr": float(o), "cagr": c,
                   "sac_pp": float(sac * 100), "mdd": mdd(r)}
            if best_any is None or rec["oos_dsr"] > best_any["oos_dsr"]:
                best_any = rec
            if sac <= G2_TOL and (best is None or rec["oos_dsr"] > best["oos_dsr"]):
                best = rec
        results["single_sweep"][s] = {"g2_ok_best": best, "unconstrained_best": best_any}
        g = best["oos_dsr"] if best else float("nan")
        print(f"  {s:4s}: G2-ok max OOS dSR {g:+.6f} (w={best['w'] if best else None}) | "
              f"any max {best_any['oos_dsr']:+.6f} (w={best_any['w']}, sac {best_any['sac_pp']:+.3f}pp)")

    # ---- Arm B: champion + equal-mass over subsets, sweep total ETF mass s in [0,0.6]
    print("\n== champion + equal-weight ETF basket, sweep total ETF mass ==")
    baskets = {"ALL8": ETFS, "EQ_BOND": ["SPY","VEA","VWO"], "RATES": ["IEF","TLT","TIP","BIL"],
               "GLD_BIL": ["GLD","BIL"], "EQUITY": ["SPY","VEA","VWO"]}
    for bname, members in baskets.items():
        best = None; best_any = None
        for s_tot in np.arange(0.0, 0.6001, 0.005):
            w_etf = np.array([s_tot / len(members) if m in members else 0.0 for m in ETFS])
            r = (1.0 - s_tot) * r_champ + sum(w * M[m].values for w, m in zip(w_etf, ETFS))
            o = sr(r[oos]); c = cagr(r); d = o - base_oos_sr; sac = base_cagr - c
            rec = {"s_tot": float(s_tot), "oos_dsr": float(d), "cagr": c, "sac_pp": float(sac*100)}
            if best_any is None or rec["oos_dsr"] > best_any["oos_dsr"]:
                best_any = rec
            if sac <= G2_TOL and (best is None or rec["oos_dsr"] > best["oos_dsr"]):
                best = rec
        results["greedy_multi"][bname] = {"g2_ok_best": best, "unconstrained_best": best_any}
        g = best["oos_dsr"] if best else float("nan")
        print(f"  {bname:8s}: G2-ok max OOS dSR {g:+.6f} (s={best['s_tot'] if best else None}) | "
              f"any max {best_any['oos_dsr']:+.6f} (s={best_any['s_tot']}, sac {best_any['sac_pp']:+.3f}pp)")

    # ---- Arm C: full 9-simplex Dirichlet hindsight search (upper bound), G2-constrained
    rng = np.random.default_rng(20261130)
    print("\n== 9-asset Dirichlet hindsight search (G2-constrained max OOS dSR) ==")
    best_g2 = None; best_any = None; n_g2_ok = 0; n_tot = 0
    max_etf_share_in_best = None
    # Champion-favouring priors: alpha vector with champ component boosted.
    for champ_boost in (5.0, 10.0, 20.0, 40.0, 80.0):
        alpha = np.ones(9); alpha[0] = champ_boost
        draws = rng.dirichlet(alpha, size=20000)
        for w in draws:
            n_tot += 1
            r = M.values @ w
            o = sr(r[oos]); d = o - base_oos_sr; c = cagr(r); sac = base_cagr - c
            etf_share = float(w[1:].sum())
            if best_any is None or d > best_any["oos_dsr"]:
                best_any = {"oos_dsr": float(d), "etf_share": etf_share,
                            "w_champ": float(w[0]), "cagr": c, "sac_pp": float(sac*100),
                            "mdd": mdd(r)}
            if sac <= G2_TOL:
                n_g2_ok += 1
                if best_g2 is None or d > best_g2["oos_dsr"]:
                    best_g2 = {"oos_dsr": float(d), "etf_share": etf_share,
                               "w_champ": float(w[0]), "w_etfs": dict(zip(ETFS, w[1:].tolist())),
                               "cagr": c, "sac_pp": float(sac*100), "mdd": mdd(r)}
        print(f"  champ_boost {champ_boost:5.1f}: running G2-ok max {best_g2['oos_dsr'] if best_g2 else float('nan'):+.6f}")
    results["dirichlet"] = {"n_tot": n_tot, "n_g2_ok": n_g2_ok,
                            "frac_g2_ok": n_g2_ok / n_tot,
                            "g2_ok_best": best_g2, "unconstrained_best": best_any}
    print(f"  total {n_tot} draws, G2-ok {n_g2_ok} ({100*n_g2_ok/n_tot:.3f}%)")
    print(f"  G2-ok max OOS dSR {best_g2['oos_dsr'] if best_g2 else float('nan'):+.6f} vs bar +0.150")
    print(f"  unconstrained max OOS dSR {best_any['oos_dsr']:+.6f} (etf_share {best_any['etf_share']:.3f}, sac {best_any['sac_pp']:+.3f}pp)")

    # ---- Arm D: direct constrained optimisation of OOS SR (true G2-constrained ceiling)
    # Dirichlet(1) under-samples the near-champion region; an explicit optimiser finds the
    # actual ceiling. Maximise OOS SR over the 9-simplex s.t. full-window CAGR >= base-0.5pp.
    print("\n== constrained optimizer (max OOS SR s.t. full CAGR >= base-0.5pp) ==")
    from scipy.optimize import minimize
    Mv = M.values.astype(float); n = Mv.shape[1]
    def oos_sr_w(w):
        r = Mv @ w; return sr(r[oos])
    def full_cagr_w(w):
        return cagr(Mv @ w)
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0},
            {"type": "ineq", "fun": lambda w: full_cagr_w(w) - (base_cagr - G2_TOL)}]
    bnds = [(0.0, 1.0)] * n
    best_opt = None
    starts = [np.r_[1.0, np.zeros(n-1)],
              np.r_[0.95, 0.05, np.zeros(n-2)],
              np.r_[0.955, 0.0, 0.0, 0.0, 0.0, 0.0, 0.045, 0.0, 0.0],  # near SPY optimum
              np.r_[0.95, 0.0, 0.0, 0.0, 0.0, 0.0, 0.05, 0.0, 0.0]]
    for s0 in starts:
        res = minimize(lambda w: -oos_sr_w(w), s0, method="SLSQP", bounds=bnds,
                       constraints=cons, options={"maxiter": 500, "ftol": 1e-10})
        if res.success:
            w = res.x; d = oos_sr_w(w) - base_oos_sr
            if best_opt is None or d > best_opt["oos_dsr"]:
                best_opt = {"oos_dsr": float(d), "oos_sr": float(oos_sr_w(w)),
                            "w_champ": float(w[0]), "w_etfs": dict(zip(ETFS, w[1:].tolist())),
                            "cagr": float(full_cagr_w(w)), "sac_pp": float((base_cagr-full_cagr_w(w))*100),
                            "mdd": mdd(Mv @ w)}
    results["optimizer"] = best_opt
    if best_opt:
        top = sorted(best_opt["w_etfs"].items(), key=lambda kv: -kv[1])
        print(f"  SLSQP ceiling: OOS dSR {best_opt['oos_dsr']:+.6f} (sac {best_opt['sac_pp']:+.3f}pp) "
              f"w_champ {best_opt['w_champ']:.4f} top-ETFs {[(k, round(v,3)) for k,v in top if v>1e-3]}")
    else:
        print("  SLSQP found no feasible improving point")

    best_all = max([best_g2["oos_dsr"] if best_g2 else -9,
                    best_opt["oos_dsr"] if best_opt else -9,
                    max(v["g2_ok_best"]["oos_dsr"] for v in results["single_sweep"].values() if v["g2_ok_best"]),
                    max(v["g2_ok_best"]["oos_dsr"] for v in results["greedy_multi"].values() if v["g2_ok_best"])])
    verdict_g1 = "REACHABLE" if best_all >= 0.150 else "UNREACHABLE"
    results["verdict"] = verdict_g1
    results["best_g2_ok_oos_dsr"] = float(best_all)
    print(f"\nVERDICT (oracle, G2-constrained): {verdict_g1}  "
          f"(best G2-ok OOS dSR across all arms {best_all:+.6f} vs bar +0.150)")

    out = Path(__file__).with_suffix(".json")
    out.write_text(json.dumps(results, indent=1))
    print(f"\nwrote {out}")

if __name__ == "__main__":
    main()
