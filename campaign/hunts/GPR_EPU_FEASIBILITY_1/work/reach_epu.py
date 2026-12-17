#!/usr/bin/env python3
"""GPR_EPU_FEASIBILITY_1 / reach_epu — REPORT_ONLY_NOT_A_HUNT.

Reachability ceiling for the one surviving screen axis (EPU_DAILY d1).

The feasibility screen (screen.py) tests *whether information exists*.
This script answers the decisive follow-up: even if the dEPU_{t-1}->r_t link
is genuine, can ANY simple causal dEPU tilt of the champion plausibly clear the
sealed bar (OOS dSR >= +0.150)? This is a HINDSIGHT/ORACLE reachability bound
only — exactly the status FRONTIER_BOUNDS_1/2/3 rung-2 "IS-fit then measure OOS
honestly" had. It is NOT a promotion candidate: no DEAD row, no seal, no costed
sleeve, no gate. If the ceiling is far below +0.150, the axis is closed cheaply
without spending a sealed cycle.

Tilts scanned (all strictly causal, weight at t uses dEPU through t-1):
  A. linear   : w_t = 1 + k * z_{t-1},  z = winsorised dEPU standardised on
                an EXPANDING window (no lookahead in the z-score)
  B. sign     : w_t = 1 + k * sign(dEPU_{t-1})
  C. tercile  : w_t = 1 + k * causal_tercile_dummy(dEPU_{t-1})  (+k high, -k low)
For each, w_t is clipped to [0.5, 1.5]. Two k selections are reported:
  ORACLE  : argmax OOS dSR (pure hindsight ceiling — upper bound, not achievable)
  IS-FIT  : argmax IS dSR, then OOS measured honestly (achievable estimate)
Cost: applied on |dW| of the tilt sleeve at 6.4bp one-side (the champion's own
turnover is already net in CH; this adds only the overlay's extra turnover).

Run: .venv/bin/python campaign/hunts/GPR_EPU_FEASIBILITY_1/work/reach_epu.py
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHAMP = ROOT / "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
EPU = ROOT / "tools/quant/data/gpr_epu/epu_panel.csv"
OOS_START = pd.Timestamp("2017-01-02")
IS_END = pd.Timestamp("2017-01-01")
COST = 6.4e-4
BAR = 0.150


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


def load():
    df = pd.read_csv(CHAMP, index_col=0)
    df.index = pd.to_datetime(df.index)
    champ = (df["ret"] if "ret" in df else df.iloc[:, 0]).astype(float).sort_index()
    e = pd.read_csv(EPU).pivot(index="date", columns="series", values="value")
    e.index = pd.to_datetime(e.index)
    s = e["EPU_DAILY"].sort_index()
    s = s[~s.index.duplicated(keep="last")].reindex(champ.index, method="ffill").ffill().bfill()
    return champ, s


def main():
    champ, epu = load()
    idx = champ.index
    CH = champ.values.astype(float)
    dE = np.r_[np.nan, np.diff(epu.values.astype(float))]
    lo, hi = np.nanpercentile(dE, [1, 99])
    dE = np.clip(dE, lo, hi)
    xlag = np.r_[np.nan, dE[:-1]]  # causal dEPU at t-1
    IS = idx < IS_END
    OOS = idx >= OOS_START

    base_oos = sr(CH[OOS]); base_full = sr(CH); base_cagr = cagr(CH)

    # expanding z-score (causal)
    s_dE = pd.Series(dE, index=idx)
    mu = s_dE.expanding(min_periods=252).mean().shift(1)
    sd = s_dE.expanding(min_periods=252).std().shift(1)
    z = ((s_dE - mu) / sd).values
    zlag = np.r_[np.nan, z[:-1]]

    # causal tercile dummy from expanding quantiles through t-1
    a = pd.Series(dE, index=idx)
    q1 = a.expanding(min_periods=252).quantile(1 / 3).shift(1).values
    q2 = a.expanding(min_periods=252).quantile(2 / 3).shift(1).values
    terc = np.where(dE > q2, 1.0, np.where(dE < q1, -1.0, 0.0))
    terclag = np.r_[np.nan, terc[:-1]]
    terclag[np.isnan(q1) | np.isnan(q2)] = np.nan

    def tilt(signal, k):
        w = np.clip(1.0 + k * signal, 0.5, 1.5)
        w = np.where(np.isfinite(w), w, 1.0)
        gross = CH * w
        dw = np.r_[0.0, np.abs(np.diff(w))]
        net = gross - dw * COST
        return gross, net, w

    out = {"report_only": True, "bar_oos_dsr": BAR,
           "champion": {"full_sr": base_full, "oos_sr": base_oos,
                        "cagr": base_cagr, "mdd": mdd(CH)},
           "tilts": {}}

    def scan(name, signal):
        rows = []
        for k in np.round(np.arange(0.05, 2.01, 0.05), 3):
            g, net, w = tilt(signal, k)
            rows.append({"k": float(k),
                         "is_dsr": sr(g[IS]) - sr(CH[IS]),
                         "oox_dsr": sr(g[OOS]) - base_oos,
                         "oox_dsr_net": sr(net[OOS]) - base_oos,
                         "full_sac_pp_net": (base_cagr - cagr(net)) * 100,
                         "mdd_net": mdd(net),
                         "avg_extra_cost_bp": float(np.mean(np.abs(np.diff(w))) * COST * 1e4),
                         "avg_w": float(np.nanmean(w))})
        oracle = max(rows, key=lambda r: r["oox_dsr_net"])
        isfit = max(rows, key=lambda r: r["is_dsr"])
        dies = [r for r in rows if r["is_dsr"] <= 0.02]  # near k=0 neighbourhood ref
        out["tilts"][name] = {"oracle_ceiling": oracle, "is_fitted": isfit,
                              "n_k": len(rows)}
        print(f"\n  [{name}]")
        print(f"    ORACLE ceiling (hindsight k): OOS dSR net {oracle['oox_dsr_net']:+.4f} "
              f"@k {oracle['k']:.2f}  (full SAC net {oracle['full_sac_pp_net']:+.2f}pp)")
        print(f"    IS-FIT (honest): IS dSR {isfit['is_dsr']:+.4f} @k {isfit['k']:.2f} -> "
              f"OOS dSR net {isfit['oox_dsr_net']:+.4f}  "
              f"(full SAC net {isfit['full_sac_pp_net']:+.2f}pp)")
        return oracle, isfit

    print(f"champion: full SR {base_full:.4f}  OOS {base_oos:.4f}  bar OOS dSR +{BAR}")
    print("== reachability: causal dEPU tilts of the champion (weight clipped [0.5,1.5]) ==")
    o_lin, i_lin = scan("linear_z", zlag)
    o_sgn, i_sgn = scan("sign", xlag)
    o_ter, i_ter = scan("tercile", terclag)

    ceilings = {"linear_z": o_lin["oox_dsr_net"], "sign": o_sgn["oox_dsr_net"],
                "tercile": o_ter["oox_dsr_net"]}
    isfits = {"linear_z": i_lin["oox_dsr_net"], "sign": i_sgn["oox_dsr_net"],
              "tercile": i_ter["oox_dsr_net"]}
    best_ceiling = max(ceilings.values())
    best_isfit = max(isfits.values())
    out["best_oracle_ceiling_oos_dsr_net"] = best_ceiling
    out["best_isfit_oos_dsr_net"] = best_isfit
    # closure decision: close cheaply if even the hindsight ceiling < bar
    out["verdict"] = ("CLOSE: oracle ceiling %.4f < bar %.3f" % (best_ceiling, BAR)
                      if best_ceiling < BAR else
                      "SEAL-WORTHY: ceiling %.4f >= bar" % best_ceiling)
    print(f"\n== BEST oracle ceiling OOS dSR net {best_ceiling:+.4f}  "
          f"best IS-fit {best_isfit:+.4f}  vs bar +{BAR} ==")
    print(f"== VERDICT == {out['verdict']}")

    outpath = Path(__file__).with_suffix(".json")
    outpath.write_text(json.dumps(out, indent=1, default=float))
    print(f"\nwrote {outpath}")


if __name__ == "__main__":
    main()
