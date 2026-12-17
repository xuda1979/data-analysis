#!/usr/bin/env python3
"""FRONTIER_BOUNDS_3 / trend_tilt_probe — REPORT_ONLY_NOT_A_HUNT reachability audit of the
broad-universe (20-ETF) causal trend-tilt seam.

Purpose: the static long-only ETF blend over the 8 panel ETFs is oracle-UNREACHABLE
(etf_oracle.py: ceiling +0.118 < +0.150). Broadening the keyless long-only universe to 20
ETFs lifts the hindsight static ceiling, but the IS-only-fitted static blend collapses to
~+0.06 (BB2 pattern). The one remaining candidate is a *causal trend-tilt*: give each ETF
weight iff its price sits above a trailing MA, scale the flagged basket to a fixed total
mass, leave the champion at 1-mass.

The prior ad-hoc probe used a 1-DAY-LOOKAHEAD signal (MA at t vs return at t). This script
measures BOTH the unlagged (suspect) and the STRICTLY T+1-LAGGED rule and reports which one
is causal. It also scores the anti-degeneration twin (SPY-only trend), the IS-fit parameter
selection, OOS sub-windows, MDD, and cost.

Nothing here is a candidate for promotion and no DEAD row is written: this is a feasibility /
reachability statement, exactly as FRONTIER_BOUNDS_1/2/3 and BB2 §4.3 (reachability_rules.py)
were. A tradeable rule may only be promoted through a sealed FINDINGS_PRECOMMIT.md.

Metrics follow sealed conventions regardless: SR=mean/std(ddof=1)*sqrt(252);
CAGR=exp(252*mean(log1p))-1; OOS=2017-01-02..2026-08-28; G2 tol = 0.5pp; cost 6.4bp/side on
ETF-sleeve weight turnover.

Run: .venv/bin/python campaign/hunts/FRONTIER_BOUNDS_3/work/trend_tilt_probe.py
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHAMP = ROOT / "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL = ROOT / "research/data/panel"
SYMS = ["SPY", "VEA", "VWO", "IEF", "TLT", "TIP", "GLD", "BIL",
        "QQQ", "IWM", "DBC", "HYG", "LQD", "SLV", "IYR", "SHY", "UUP", "GDX", "EEM", "EWJ"]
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


def etf_level(sym, champ_index):
    d = json.load(open(PANEL / f"{sym}.json"))
    s = pd.Series({b["data"]["date"]: b["data"]["adjclose"]
                   for b in d["bars"] if b["data"].get("adjclose") is not None})
    s.index = pd.to_datetime(s.index)
    s = s.sort_index(); s = s[~s.index.duplicated(keep="last")]
    return s.reindex(champ_index, method="ffill").ffill().bfill()


def main():
    champ = load_champ()
    idx = champ.index
    CH = champ.values.astype(float)
    lvl = {s: etf_level(s, idx) for s in SYMS}
    rets = {s: lvl[s].pct_change().fillna(0.0).values for s in SYMS}
    MV = np.column_stack([CH] + [rets[s] for s in SYMS])  # (N, 21) col0 = champ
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
                        "end": str(idx[-1].date())}}

    # ---- rung 1: 20-asset static SLSQP oracle (max OOS SR s.t. full CAGR >= base - 0.5pp)
    from scipy.optimize import minimize
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0},
            {"type": "ineq", "fun": lambda w: cagr(MV @ w) - (base_cagr - G2_TOL)}]
    bnds = [(0.0, 1.0)] * n
    starts = [np.r_[1.0, np.zeros(n - 1)],
              np.r_[0.95, np.full(n - 1, 0.05 / (n - 1))],
              np.r_[0.92, 0.02, 0, 0, 0, 0, 0.01, 0, 0.04, 0.01, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]]
    starts = [s for s in starts if len(s) == n]
    best_static = None
    for s0 in starts:
        res = minimize(lambda w: -sr((MV @ w)[OOS]), np.asarray(s0, float), method="SLSQP",
                       bounds=bnds, constraints=cons, options={"maxiter": 600, "ftol": 1e-10})
        if res.success:
            w = res.x; d = sr((MV @ w)[OOS]) - base_oos
            if best_static is None or d > best_static["oos_dsr"]:
                best_static = {"oos_dsr": float(d), "w_champ": float(w[0]),
                               "w_etf": {s: float(w[j + 1]) for j, s in enumerate(SYMS)},
                               "cagr": float(cagr(MV @ w)),
                               "sac_pp": float((base_cagr - cagr(MV @ w)) * 100),
                               "mdd": mdd(MV @ w)}
    out["static_oracle_20"] = best_static
    if best_static:
        top = sorted(best_static["w_etf"].items(), key=lambda kv: -kv[1])
        print(f"\nstatic 20-ETF SLSQP ceiling: OOS dSR {best_static['oos_dsr']:+.6f} "
              f"(sac {best_static['sac_pp']:+.3f}pp) w_champ {best_static['w_champ']:.4f} "
              f"top {[(k, round(v, 3)) for k, v in top if v > 1e-3]}")

    # ---- rung 2: IS-only-fitted static blend (ridge/skill-free): pick static w on IS only
    # Fit: maximise IS SR subject to IS CAGR >= IS base - 0.5pp; then measure OOS honestly.
    cons_is = [{"type": "eq", "fun": lambda w: w.sum() - 1.0},
               {"type": "ineq", "fun": lambda w: cagr((MV @ w)[IS]) - (base_is_cagr - G2_TOL)}]
    best_isfit = None
    for s0 in starts:
        res = minimize(lambda w: -sr((MV @ w)[IS]), np.asarray(s0, float), method="SLSQP",
                       bounds=bnds, constraints=cons_is, options={"maxiter": 600, "ftol": 1e-10})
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
        print(f"static IS-fitted blend (no OOS in fit): IS SR {best_isfit['is_sr']:.4f} -> "
              f"OOS dSR {best_isfit['oos_dsr']:+.6f} (sac {best_isfit['sac_pp']:+.3f}pp) "
              f"top {[(k, round(v, 3)) for k, v in top if v > 1e-3]}")

    # ---- trend-tilt engine -------------------------------------------------
    def flags_for(lb, lag):
        """flag[t] true iff ETF above its lb-day MA. lag=1 => signal uses data through t-1."""
        f = {}
        for s in SYMS:
            L = lvl[s]
            above = (L > L.rolling(lb).mean()).astype(float)
            v = above.values
            if lag:
                v = np.r_[0.0, v[:-1]]  # strictly T+1: weight at t uses MA state at t-1
            f[s] = v
        return f

    def tilt(flags, s_mass, members=None):
        members = members or SYMS
        W = np.zeros_like(MV)
        rowsum = np.zeros(len(idx))
        for s in members:
            j = 1 + SYMS.index(s)
            W[:, j] = flags[s]
            rowsum += flags[s]
        Wn = np.zeros_like(MV)
        nz = rowsum > 0
        Wn[nz, 1:] = W[nz, 1:] / rowsum[nz, None] * s_mass
        Wn[nz, 0] = 1.0 - s_mass
        Wn[~nz, 0] = 1.0
        gross = np.einsum("ij,ij->i", Wn, MV)
        # ETF-sleeve turnover cost: sum |dW_etf| * COST (champ turnover already net in CH)
        dW = np.abs(np.diff(Wn[:, 1:], axis=0)).sum(axis=1)
        cost = np.r_[0.0, dW] * COST
        net = gross - cost
        return gross, net, Wn, cost

    # identity control: s_mass = 0 must equal champion exactly
    _, net0, _, _ = tilt(flags_for(100, 1), 0.0)
    ident = float(np.max(np.abs(net0 - CH)))

    # negative control: scramble each ETF's flag time series (permutation preserves #active days)
    rng = np.random.default_rng(20261130)
    def scramble(flags):
        return {s: rng.permutation(v) for s, v in flags.items()}

    grid = {}
    for lag in (0, 1):
        for lb in (100, 150, 200, 250):
            fl = flags_for(lb, lag)
            for sm in (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40):
                g, nt, Wn, _ = tilt(fl, sm)
                rec = {"lag": lag, "lb": lb, "mass": sm,
                       "is_sr": sr(g[IS]), "is_cagr": cagr(g[IS]),
                       "is_sac_pp": (base_is_cagr - cagr(g[IS])) * 100,
                       "oos_dsr": sr(g[OOS]) - base_oos,
                       "oos_dsr_net": sr(nt[OOS]) - base_oos,
                       "full_sac_pp": (base_cagr - cagr(g)) * 100,
                       "full_sac_pp_net": (base_cagr - cagr(nt)) * 100,
                       "mdd": mdd(nt)}
                grid[f"lag{lag}_lb{lb}_m{sm:.2f}"] = rec
    out["grid"] = grid

    # IS-selected cell (declared rule: max IS SR s.t. IS CAGR >= IS base - 0.5pp), per lag
    sel = {}
    for lag in (0, 1):
        cells = [(k, r) for k, r in grid.items() if r["lag"] == lag and r["is_sac_pp"] <= 0.5]
        if not cells:
            sel[f"lag{lag}"] = None
            continue
        k, r = max(cells, key=lambda kv: kv[1]["is_sr"])
        sel[f"lag{lag}"] = {"key": k, **r}
    out["is_selected"] = sel

    print("\n== trend grid (lag=0 unlagged vs lag=1 strict T+1); IS-selected cell per lag ==")
    print("   (declared IS rule: max IS SR s.t. IS CAGR >= IS-base - 0.5pp)")
    for lag in (0, 1):
        print(f"\n  --- lag={lag} {'(UNLAGGED, suspect lookahead)' if lag == 0 else '(strict T+1)'} ---")
        print("    lb  mass   IS_SR   IS_sac  OOS_dSR  OOS_dSR_net  full_sac_net  MDD")
        for lb in (100, 150, 200, 250):
            for sm in (0.10, 0.20, 0.30, 0.40):
                r = grid[f"lag{lag}_lb{lb}_m{sm:.2f}"]
                print(f"   {lb:4d} {sm:4.2f}  {r['is_sr']:6.3f}  {r['is_sac_pp']:+6.2f}  "
                      f"{r['oos_dsr']:+7.4f}  {r['oos_dsr_net']:+9.4f}  {r['full_sac_pp_net']:+9.2f}  "
                      f"{r['mdd']:+.4f}")
        s = sel[f"lag{lag}"]
        if s:
            print(f"    IS-SELECTED {s['key']}: OOS dSR {s['oos_dsr']:+.5f} "
                  f"(net {s['oos_dsr_net']:+.5f}), full SAC net {s['full_sac_pp_net']:+.2f}pp")

    # ---- controls on the lag=1 IS-selected cell -----------------------------
    def cell_eval(flags, sm):
        g, nt, Wn, cost = tilt(flags, sm)
        # standalone trend sleeve (normalise ETF weights to 1 on active days)
        etf_w = Wn[:, 1:]; on = etf_w.sum(1) > 0
        sleeve = np.where(on, np.einsum("ij,ij->i", etf_w, MV[:, 1:]) / np.where(on, etf_w.sum(1), 1), 0.0)
        return {"gross": g, "net": nt, "Wn": Wn, "cost": cost, "sleeve": sleeve, "on": on}

    diag = {}
    for lag in (1,):  # causal only
        s = sel[f"lag{lag}"]
        if not s:
            continue
        lb, sm = s["lb"], s["mass"]
        fl = flags_for(lb, 1)
        e = cell_eval(fl, sm)
        sl = e["sleeve"][OOS]
        win = {}
        for a, b in [("2017_2019", "2017-01-01", "2020-01-01"),
                     ("2020_2022", "2020-01-01", "2023-01-01"),
                     ("2023_2026", "2023-01-01", "2026-12-31")]:
            m = (idx >= pd.Timestamp(a)) & (idx < pd.Timestamp(b))
            win[a] = {"dsr_gross": sr(e["gross"][m]) - base_oos if m.sum() else None,
                      "dsr_net": sr(e["net"][m]) - base_oos if m.sum() else None}
        # SPY-only anti-degeneration twin at same lb/mass
        gS, ntS, _, _ = tilt(flags_for(lb, 1), sm, members=["SPY"])
        # scramble negative control
        gN, ntN, _, _ = tilt(scramble(fl), sm)
        diag[f"lag{lag}_lb{lb}_m{sm:.2f}"] = {
            "key": s["key"],
            "sleeve_oos_sr": sr(sl), "sleeve_oos_vol": float(np.std(sl, ddof=1) * np.sqrt(252)),
            "corr_sleeve_champ_oos": float(np.corrcoef(sl, CH[OOS])[0, 1]),
            "corr_sleeve_spy_oos": float(np.corrcoef(sl, MV[OOS, 1 + SYMS.index("SPY")])[0, 1]),
            "frac_days_active": float(e["on"].mean()),
            "avg_cost_bp_per_day": float(e["cost"].mean() * 1e4),
            "windows": win,
            "spy_only_twin": {"oos_dsr": sr(gS[OOS]) - base_oos,
                              "oos_dsr_net": sr(ntS[OOS]) - base_oos,
                              "full_sac_pp_net": (base_cagr - cagr(ntS)) * 100},
            "scramble_neg": {"oos_dsr": sr(gN[OOS]) - base_oos,
                             "oos_dsr_net": sr(ntN[OOS]) - base_oos,
                             "full_sac_pp_net": (base_cagr - cagr(ntN)) * 100},
        }
    out["diag_lag1_selected"] = diag
    out["identity_maxabs"] = ident

    # ---- rung 3: other causal ETF rule classes (broaden the closure beyond MA-trend) ----
    # All strictly T+1: weights at t use ETF data through t-1.
    def lagged(v):
        return np.r_[0.0, v[:-1]]

    etfR = MV[:, 1:]  # (N, 20) ETF returns
    # (a) constant equal-weight blend: no signal, no fit -- pure diversification
    ew = etfR.mean(axis=1)
    const_blend = {}
    for sm in (0.02, 0.05, 0.08, 0.10, 0.15, 0.20, 0.30):
        g = (1 - sm) * CH + sm * ew
        const_blend[f"m{sm:.2f}"] = {"oos_dsr_net": sr(g[OOS]) - base_oos,
                                      "full_sac_pp_net": (base_cagr - cagr(g)) * 100,
                                      "mdd": mdd(g)}
    out["causal_rules"] = {"const_ew_blend": const_blend}

    # trailing-return level for cross-sectional momentum / inverse-vol (causal via lag1)
    def trail_level(sym):
        return lvl[sym].values  # price level, aligned to idx

    # (b) cross-sectional momentum: hold TOP-k ETFs by trailing H-day return, equal weight, mass sm
    xmom = {}
    for H in (63, 126, 252):
        retH = np.column_stack([trail_level(s) for s in SYMS])  # (N,20) prices
        prev = np.full_like(retH, np.nan)
        prev[H:] = retH[:-H]  # price H days ago, NaN first H rows
        mom = retH / prev - 1.0  # trailing H-day return, NaN first H rows
        for k in (3, 5, 8):
            for sm in (0.10, 0.20, 0.30):
                g = np.empty(len(idx))
                for t in range(len(idx)):
                    mrow = mom[t]
                    if not np.isfinite(mrow).all():
                        g[t] = CH[t]
                        continue
                    # causal: use mom at t-1
                    mt = mom[t - 1] if t > 0 else np.full(20, np.nan)
                    if not np.isfinite(mt).all():
                        g[t] = CH[t]
                        continue
                    top = np.argsort(-mt)[:k]
                    w = np.zeros(20); w[top] = sm / k
                    g[t] = (1 - sm) * CH[t] + float(etfR[t] @ w)
                xmom[f"H{H}_k{k}_m{sm:.2f}"] = {"oos_dsr_net": sr(g[OOS]) - base_oos,
                                                 "full_sac_pp_net": (base_cagr - cagr(g)) * 100,
                                                 "mdd": mdd(g)}
    out["causal_rules"]["xmom_topk"] = xmom

    # (c) inverse-volatility blend over all ETFs (causal: 60d vol lagged), mass sm
    vol = np.column_stack([pd.Series(trail_level(s)).pct_change().rolling(60).std().values for s in SYMS])
    invvol = {}
    for sm in (0.05, 0.10, 0.20, 0.30):
        g = np.empty(len(idx))
        for t in range(len(idx)):
            vt = vol[t - 1] if t > 0 else np.full(20, np.nan)
            if not np.isfinite(vt).all() or vt.sum() <= 0:
                g[t] = CH[t]; continue
            w = (1.0 / vt) / (1.0 / vt).sum()
            g[t] = (1 - sm) * CH[t] + sm * float(etfR[t] @ w)
        invvol[f"m{sm:.2f}"] = {"oos_dsr_net": sr(g[OOS]) - base_oos,
                                "full_sac_pp_net": (base_cagr - cagr(g)) * 100,
                                "mdd": mdd(g)}
    out["causal_rules"]["invvol_blend"] = invvol

    # summary: best causal OOS dSR (net) across ALL causal rule classes + MA-trend lag1
    all_causal = []
    for r in grid.values():
        if r["lag"] == 1:
            all_causal.append(("ma_trend_" + f"lb{r['lb']}_m{r['mass']:.2f}", r["oos_dsr_net"],
                                r["full_sac_pp_net"]))
    for k, r in const_blend.items():
        all_causal.append((f"const_ew_{k}", r["oos_dsr_net"], r["full_sac_pp_net"]))
    for k, r in xmom.items():
        all_causal.append((f"xmom_{k}", r["oos_dsr_net"], r["full_sac_pp_net"]))
    for k, r in invvol.items():
        all_causal.append((f"invvol_{k}", r["oos_dsr_net"], r["full_sac_pp_net"]))
    best_causal = max(all_causal, key=lambda x: x[1])
    best_causal_g2ok = [x for x in all_causal if x[2] <= 0.5]
    best_causal_g2ok = max(best_causal_g2ok, key=lambda x: x[1]) if best_causal_g2ok else None
    out["causal_summary"] = {
        "n_rule_classes": len(all_causal),
        "best_any_oos_dsr_net": {"rule": best_causal[0], "oos_dsr_net": best_causal[1],
                                 "full_sac_pp_net": best_causal[2]},
        "best_g2ok_oos_dsr_net": ({"rule": best_causal_g2ok[0], "oos_dsr_net": best_causal_g2ok[1],
                                   "full_sac_pp_net": best_causal_g2ok[2]}
                                  if best_causal_g2ok else None),
    }
    print("\n== rung 3: other causal rule classes (strict T+1) ==")
    print("  const equal-weight blend:")
    for k, r in const_blend.items():
        print(f"    {k}: OOS dSR net {r['oos_dsr_net']:+.4f}  full SAC net {r['full_sac_pp_net']:+.2f}pp")
    print("  xmom top-k:")
    for k, r in xmom.items():
        print(f"    {k}: OOS dSR net {r['oos_dsr_net']:+.4f}  full SAC net {r['full_sac_pp_net']:+.2f}pp")
    print("  inv-vol blend:")
    for k, r in invvol.items():
        print(f"    {k}: OOS dSR net {r['oos_dsr_net']:+.4f}  full SAC net {r['full_sac_pp_net']:+.2f}pp")
    print(f"\n  BEST causal (any) {best_causal[0]}: OOS dSR net {best_causal[1]:+.4f} "
          f"(full SAC net {best_causal[2]:+.2f}pp)")
    if best_causal_g2ok:
        print(f"  BEST causal G2-ok {best_causal_g2ok[0]}: OOS dSR net {best_causal_g2ok[1]:+.4f} "
              f"vs bar +0.150")
    else:
        print("  NO causal cell passes G2 (full-window CAGR sacrifice <= 0.5pp)")
    print(f"\nIDENTITY control s_mass=0: max|net - champ| = {ident:.2e}")
    for k, d in diag.items():
        print(f"\nDIAG {k} (causal lag=1): sleeve OOS SR {d['sleeve_oos_sr']:.3f} "
              f"vol {d['sleeve_oos_vol']:.4f} corr(champ) {d['corr_sleeve_champ_oos']:+.3f} "
              f"corr(SPY) {d['corr_sleeve_spy_oos']:+.3f} active {d['frac_days_active']:.3f}")
        print(f"   windows dSR net: " + "  ".join(f"{w}:{v['dsr_net']:+.3f}" for w, v in d["windows"].items()))
        print(f"   SPY-only twin: OOS dSR net {d['spy_only_twin']['oos_dsr_net']:+.5f} "
              f"full SAC net {d['spy_only_twin']['full_sac_pp_net']:+.2f}pp")
        print(f"   scramble NEG : OOS dSR net {d['scramble_neg']['oos_dsr_net']:+.5f} "
              f"full SAC net {d['scramble_neg']['full_sac_pp_net']:+.2f}pp")

    outpath = Path(__file__).with_suffix(".json")
    outpath.write_text(json.dumps(out, indent=1))
    print(f"\nwrote {outpath}")


if __name__ == "__main__":
    main()
