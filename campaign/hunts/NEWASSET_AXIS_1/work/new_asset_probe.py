#!/usr/bin/env python3
"""NEWASSET_AXIS_1 / new_asset_probe — REPORT_ONLY_NOT_A_HUNT reachability audit of the
NEW-ASSET-CLASS ETF axis (a genuinely fresh data axis absent from every prior hunt).

Why this probe: BB3 closed the *broad keyless ETF* axis using the ORIGINAL 20 panel ETFs
(overlap with champ families: SPY/QQQ/IWM equity, TLT/IEF/SHY/TIP rates, HYG/LQD credit,
GLD/SLV/GDX/DB/C commodities, IYR REIT, VEA/VWO/EEM/EWJ intl, BIL cash, UUP dollar). BB3's
20-ETF hindsight oracle cleared G1 (+0.180) but every causal rule collapsed. The remaining
open question: does a DISJOINT set of NEW asset-class ETFs — convertibles (CWB), leveraged
loans (BKLN), EM local/sovereign/PCY debt, munis (MUB), US sectors (XLE..XLB/XME/XBI),
commodity breadth (GSG/USO/UNG/DBA), currency baskets (FXE/FXY/FXA/FXB/FXF), MLP/infra
(AMLP/IGF), non-core REIT (REM/VNQ) — carry orthogonal information the champ 13 sleeves do
not, reachable by a causal rule under the sealed gate family?

This is a FEASIBILITY bound, exactly as FRONTIER_BOUNDS_1/2/3. No candidate weights, no
tradeable promotion, no seal, no DEAD row. A tradeable rule may only be promoted through a
sealed FINDINGS_PRECOMMIT.md (campaign law #147/#148).

Metrics follow sealed conventions: SR=mean/std(ddof=1)*sqrt(252); CAGR=exp(252*mean(log1p))-1;
OOS=2017-01-02..2026-08-28; IS<2017-01-01; G2 tol=0.5pp; cost 6.4bp/side on ETF-sleeve dW.

Run: .venv/bin/python campaign/hunts/NEWASSET_AXIS_1/work/new_asset_probe.py
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHAMP = ROOT / "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL_JSON = Path(__file__).resolve().parent / "new_etf_panel.json"
OOS_START = pd.Timestamp("2017-01-02")
IS_END = pd.Timestamp("2017-01-01")
G2_TOL = 0.005
COST = 6.4e-4


def sr(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else float("nan")


def cagr(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    return float(np.exp(252.0 * np.mean(np.log1p(r))) - 1.0)


def mdd(r):
    nav = np.cumprod(1.0 + np.asarray(r, float))
    peak = np.maximum.accumulate(nav)
    return float(np.min(nav / peak - 1.0))


def load_champ():
    df = pd.read_csv(CHAMP, index_col=0)
    df.index = pd.to_datetime(df.index)
    s = df["ret"] if "ret" in df else df.iloc[:, 0]
    return s.astype(float)


def main():
    champ = load_champ()
    idx = champ.index
    CH = champ.values.astype(float)
    panel = json.load(open(PANEL_JSON))
    # Keep only ETFs with full history across the champ window (inception <= 2008-03-31).
    SYMS = sorted([s for s, d in panel.items() if pd.Timestamp(d["first"]) <= pd.Timestamp("2008-03-31")])
    n_etf = len(SYMS)
    print(f"new-asset ETFs with full window: {n_etf} -> {SYMS}")

    def etf_level(sym):
        d = panel[sym]
        s = pd.Series(d["adjclose"], index=pd.to_datetime(d["dates"]))
        s = s.sort_index(); s = s[~s.index.duplicated(keep="last")]
        return s.reindex(idx, method="ffill").ffill().bfill()

    lvl = {s: etf_level(s) for s in SYMS}
    rets = {s: lvl[s].pct_change().fillna(0.0).values for s in SYMS}
    MV = np.column_stack([CH] + [rets[s] for s in SYMS])  # (N, 1+n_etf) col0 = champ
    n = MV.shape[1]
    IS = idx < IS_END
    OOS = idx >= OOS_START

    base_oos = sr(CH[OOS]); base_is_sr = sr(CH[IS])
    base_cagr = cagr(CH); base_is_cagr = cagr(CH[IS]); base_mdd = mdd(CH)
    print(f"champion: full SR {sr(CH):.6f}  IS SR {base_is_sr:.4f}  OOS SR {base_oos:.6f}  "
          f"CAGR {base_cagr:.6f}  IS CAGR {base_is_cagr:.6f}  MDD {base_mdd:.6f}")

    out = {"champion": {"full_sr": sr(CH), "is_sr": base_is_sr, "oos_sr": base_oos,
                        "cagr": base_cagr, "is_cagr": base_is_cagr, "mdd": base_mdd,
                        "rows": int(len(idx)), "start": str(idx[0].date()),
                        "end": str(idx[-1].date())},
           "universe": SYMS, "n_etf": n_etf,
           "shas": {}, "identity": None}

    # ---- rung 1: static SLSQP oracle over champ+new ETFs (max OOS SR s.t. full CAGR>=base-0.5pp)
    from scipy.optimize import minimize
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0},
            {"type": "ineq", "fun": lambda w: cagr(MV @ w) - (base_cagr - G2_TOL)}]
    bnds = [(0.0, 1.0)] * n
    starts = [np.r_[1.0, np.zeros(n - 1)],
              np.r_[0.95, np.full(n - 1, 0.05 / (n - 1))],
              np.r_[0.90, np.full(n - 1, 0.10 / (n - 1))]]
    best_static = None
    for s0 in starts:
        res = minimize(lambda w: -sr((MV @ w)[OOS]), np.asarray(s0, float), method="SLSQP",
                       bounds=bnds, constraints=cons, options={"maxiter": 800, "ftol": 1e-10})
        if res.success:
            w = res.x; d = sr((MV @ w)[OOS]) - base_oos
            if best_static is None or d > best_static["oos_dsr"]:
                best_static = {"oos_dsr": float(d), "w_champ": float(w[0]),
                               "w_etf": {s: float(w[j + 1]) for j, s in enumerate(SYMS)},
                               "cagr": float(cagr(MV @ w)),
                               "sac_pp": float((base_cagr - cagr(MV @ w)) * 100),
                               "mdd": mdd(MV @ w)}
    out["static_oracle"] = best_static
    if best_static:
        top = sorted(best_static["w_etf"].items(), key=lambda kv: -kv[1])
        print(f"\nstatic NEW-ASSET oracle: OOS dSR {best_static['oos_dsr']:+.6f} "
              f"(sac {best_static['sac_pp']:+.3f}pp) w_champ {best_static['w_champ']:.4f} "
              f"top {[(k, round(v, 3)) for k, v in top if v > 1e-3]}")

    # ---- rung 2: IS-only-fitted static blend (skill-free, no OOS in fit)
    cons_is = [{"type": "eq", "fun": lambda w: w.sum() - 1.0},
               {"type": "ineq", "fun": lambda w: cagr((MV @ w)[IS]) - (base_is_cagr - G2_TOL)}]
    best_isfit = None
    for s0 in starts:
        res = minimize(lambda w: -sr((MV @ w)[IS]), np.asarray(s0, float), method="SLSQP",
                       bounds=bnds, constraints=cons_is, options={"maxiter": 800, "ftol": 1e-10})
        if res.success:
            w = res.x; d = sr((MV @ w)[OOS]) - base_oos
            if best_isfit is None or sr((MV @ w)[IS]) > best_isfit["is_sr"]:
                best_isfit = {"is_sr": float(sr((MV @ w)[IS])), "oos_dsr": float(d),
                              "w_champ": float(w[0]),
                              "w_etf": {s: float(w[j + 1]) for j, s in enumerate(SYMS)},
                              "sac_pp": float((base_cagr - cagr(MV @ w)) * 100),
                              "mdd": mdd(MV @ w)}
    out["static_isfit"] = best_isfit
    if best_isfit:
        top = sorted(best_isfit["w_etf"].items(), key=lambda kv: -kv[1])
        print(f"static IS-fitted blend: IS SR {best_isfit['is_sr']:.4f} -> "
              f"OOS dSR {best_isfit['oos_dsr']:+.6f} (sac {best_isfit['sac_pp']:+.3f}pp) "
              f"top {[(k, round(v, 3)) for k, v in top if v > 1e-3]}")

    # ---- rung 3: causal trend-tilt on new ETFs (strict T+1 lag=1)
    def flags_for(lb, lag):
        f = {}
        for s in SYMS:
            L = lvl[s]
            above = (L > L.rolling(lb).mean()).astype(float).values
            if lag:
                above = np.r_[0.0, above[:-1]]
            f[s] = above
        return f

    def tilt(flags, s_mass):
        W = np.zeros((len(idx), n))
        rowsum = np.zeros(len(idx))
        for s in SYMS:
            j = 1 + SYMS.index(s)
            W[:, j] = flags[s]
            rowsum += flags[s]
        nz = rowsum > 0
        W[nz, 1:] = W[nz, 1:] / rowsum[nz, None] * s_mass
        W[nz, 0] = 1.0 - s_mass
        W[~nz, 0] = 1.0
        gross = np.einsum("ij,ij->i", W, MV)
        dW = np.abs(np.diff(W[:, 1:], axis=0)).sum(axis=1)
        cost = np.r_[0.0, dW] * COST
        return gross, gross - cost

    _, net0 = tilt(flags_for(100, 1), 0.0)
    ident = float(np.max(np.abs(net0 - CH)))
    out["identity"] = ident
    print(f"\nidentity max|net-champ| (mass=0): {ident:.2e}")

    grid = {}
    for lb in (100, 150, 200, 250):
        fl = flags_for(lb, 1)
        for sm in (0.05, 0.10, 0.15, 0.20, 0.30, 0.40):
            g, nt = tilt(fl, sm)
            grid[f"lb{lb}_m{sm:.2f}"] = {
                "lb": lb, "mass": sm,
                "is_sr": sr(g[IS]), "is_sac_pp": (base_is_cagr - cagr(g[IS])) * 100,
                "oos_dsr": sr(g[OOS]) - base_oos,
                "full_sac_pp": (base_cagr - cagr(nt)) * 100,
                "oos_dsr_net": sr(nt[OOS]) - base_oos, "mdd": mdd(nt)}
    out["grid"] = grid
    # IS-selected (declared rule: max IS SR s.t. IS CAGR >= IS-base - 0.5pp)
    feas = [(k, r) for k, r in grid.items() if r["is_sac_pp"] <= 0.5]
    out["is_selected"] = (max(feas, key=lambda kv: kv[1]["is_sr"])[1] if feas else None)
    print("\n== causal (strict T+1) new-ETF trend grid; IS-selected ==")
    for k, r in sorted(grid.items(), key=lambda kv: -kv[1]["oos_dsr_net"]):
        print(f"  {k:14s} IS SR {r['is_sr']:.3f} (sac {r['is_sac_pp']:+.2f}pp) | "
              f"OOS dSR net {r['oos_dsr_net']:+.4f} | full sac {r['full_sac_pp']:+.2f}pp")
    if out["is_selected"]:
        s = out["is_selected"]
        print(f"IS-selected: OOS dSR net {s['oos_dsr_net']:+.4f} full sac {s['full_sac_pp']:+.2f}pp")
    else:
        print("IS-selected: NONE passes IS gate")

    # ---- best causal G2-ok (whole axis): max OOS dSR net s.t. full sac <= 0.5pp
    g2ok = [(k, r) for k, r in grid.items() if r["full_sac_pp"] <= 0.5]
    out["best_causal_g2ok"] = (max(g2ok, key=lambda kv: kv[1]["oos_dsr_net"])[1] if g2ok else None)
    if out["best_causal_g2ok"]:
        b = out["best_causal_g2ok"]
        print(f"best causal G2-ok: OOS dSR net {b['oos_dsr_net']:+.4f} at full sac {b['full_sac_pp']:+.2f}pp")

    # ---- negative control: scramble flags in time (preserve active-day count)
    rng = np.random.default_rng(20261130)
    fl = flags_for(200, 1)
    sc = {s: rng.permutation(v) for s, v in fl.items()}
    _, nts = tilt(sc, 0.20)
    out["neg_control"] = {"oos_dsr_net": float(sr(nts[OOS]) - base_oos),
                          "full_sac_pp": float((base_cagr - cagr(nts)) * 100)}
    print(f"negative control (scrambled flags, mass 0.20): OOS dSR net "
          f"{out['neg_control']['oos_dsr_net']:+.4f}")

    # verdict
    oracle_d = best_static["oos_dsr"] if best_static else float("nan")
    g2ok_best = out["best_causal_g2ok"]["oos_dsr_net"] if out["best_causal_g2ok"] else float("nan")
    if not (oracle_d >= 0.15):
        verdict = f"ORACLE-UNREACHABLE (hindsight static ceiling {oracle_d:+.4f} < +0.15)"
    elif not (g2ok_best >= 0.15):
        # NaN-safe: no causal cell satisfies G2 (full sac <=0.5pp) => closed
        gtxt = "NONE (no causal cell meets G2<=0.5pp)" if g2ok_best != g2ok_best else f"{g2ok_best:+.4f}"
        verdict = f"CAUSALLY-CLOSED (oracle {oracle_d:+.4f} clears G1 but best causal G2-ok only {gtxt})"
    else:
        verdict = f"SEAM-OPEN (causal G2-ok {g2ok_best:+.4f} >= +0.15) -> candidate a sealed hunt"
    out["verdict"] = verdict
    print(f"\nVERDICT: {verdict}")

    with open(Path(__file__).resolve().parent / "new_asset_probe.json", "w") as f:
        json.dump(out, f, indent=1)
    print("WROTE new_asset_probe.json")


if __name__ == "__main__":
    main()
