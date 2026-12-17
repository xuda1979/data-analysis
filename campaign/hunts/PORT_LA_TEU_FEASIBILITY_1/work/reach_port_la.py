#!/usr/bin/env python3
"""PORT_LA_TEU_FEASIBILITY_1 / reach_port_la — REPORT_ONLY_NOT_A_HUNT.

Reachability ceiling for the Port of LA monthly container-throughput primaries
(TEU_TOTAL, TEU_LOADED_IMPORTS, TEU_LOADED_EXPORTS). The feasibility screen
(screen.py) already CLOSED all three (no primary passes S1..S5: all fail S3 with
an IS->OOS sign flip). This script answers the decisive follow-up: even if SOME
causal TEU tilt of the champion were fitted, can it plausibly clear the sealed
bar (OOS dSR >= +0.150)? HINDSIGHT/ORACLE upper bound only (FRONTIER_BOUNDS
rung-2 status): no DEAD row, no seal, no costed sleeve, no gate. If the ceiling
is far below +0.150, the axis is closed cheaply.

Alignment: panel dates are ALREADY shifted (month-end -> ~mid following month)
at build time; ffill only, no re-shift. Monthly values ffilled onto daily returns.

Tilts scanned (strictly causal, weight at t uses TEU through t-1), for each
transform t in {lvl, d1}:
  A. linear  : w = 1 + k*z_{t-1}, z = winsorised, EXPANDING-standardised
  B. sign    : w = 1 + k*sign(transform_{t-1})
  C. tercile : w = 1 + k*causal_tercile_dummy(transform_{t-1})
w clipped to [0.5,1.5]. k selections: ORACLE (argmax OOS dSR net) and IS-FIT
(argmax IS dSR then honest OOS). Cost on |dW| at 6.4bp one-side.

CONCENTRATION AUDIT: for the ORACLE tilt we also report OOS dSR net EXCLUDING
2020 to separate a persistent throughput edge from a single-2020-episode
artifact (the failure class of GPRD, NG COT and CDD_POP_CONUS).

Run: .venv/bin/python campaign/hunts/PORT_LA_TEU_FEASIBILITY_1/work/reach_port_la.py
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHAMP = ROOT / "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL = ROOT / "tools/quant/data/port_la_teu/panel.csv"
OOS_START = pd.Timestamp("2017-01-02")
IS_END = pd.Timestamp("2017-01-01")
COST = 6.4e-4
BAR = 0.150
PRIMARY = ["TEU_TOTAL", "TEU_LOADED_IMPORTS", "TEU_LOADED_EXPORTS"]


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
    panel = pd.read_csv(PANEL)
    panel["date"] = pd.to_datetime(panel["date"])
    piv = panel.pivot(index="date", columns="series", values="value").sort_index()
    series = {}
    for nm in PRIMARY:
        s = piv[nm].dropna().sort_index()
        s = s[~s.index.duplicated(keep="last")]
        series[nm] = s.reindex(champ.index, method="ffill")
    return champ, series


def expanding_z(x, idx):
    s = pd.Series(x, index=idx)
    mu = s.expanding(min_periods=252).mean().shift(1)
    sd = s.expanding(min_periods=252).std().shift(1)
    return ((s - mu) / sd).values


def causal_tercile(x, idx):
    a = pd.Series(x, index=idx)
    q1 = a.expanding(min_periods=252).quantile(1 / 3).shift(1).values
    q2 = a.expanding(min_periods=252).quantile(2 / 3).shift(1).values
    with np.errstate(invalid="ignore"):
        t = np.where(x > q2, 1.0, np.where(x < q1, -1.0, 0.0))
    t[np.isnan(q1) | np.isnan(q2)] = np.nan
    return t


def main():
    champ, series = load()
    idx = champ.index
    CH = champ.values.astype(float)
    IS = idx < IS_END
    OOS = idx >= OOS_START
    y2020 = (idx >= pd.Timestamp("2020-01-01")) & (idx < pd.Timestamp("2021-01-01"))
    OOS_x20 = OOS & ~y2020
    base_oos = sr(CH[OOS]); base_oos_x20 = sr(CH[OOS_x20])
    base_full = sr(CH); base_cagr = cagr(CH)

    out = {"report_only": True, "bar_oos_dsr": BAR,
           "release_lag_note": "panel already availability-dated at build; no re-shift; ffill only",
           "champion": {"full_sr": base_full, "oos_sr": base_oos,
                        "oos_sr_x20": base_oos_x20,
                        "cagr": base_cagr, "mdd": mdd(CH)},
           "tilts": {}}

    def tilt(signal, k):
        w = np.clip(1.0 + k * signal, 0.5, 1.5)
        w = np.where(np.isfinite(w), w, 1.0)
        gross = CH * w
        dw = np.r_[0.0, np.abs(np.diff(w))]
        net = gross - dw * COST
        return gross, net, w

    def scan(key, signal):
        rows = []
        for k in np.round(np.arange(0.05, 2.01, 0.05), 3):
            g, net, w = tilt(signal, k)
            rows.append({"k": float(k),
                         "is_dsr": sr(g[IS]) - sr(CH[IS]),
                         "oox_dsr": sr(g[OOS]) - base_oos,
                         "oox_dsr_net": sr(net[OOS]) - base_oos,
                         "oox_dsr_net_x20": sr(net[OOS_x20]) - base_oos_x20,
                         "full_sac_pp_net": (base_cagr - cagr(net)) * 100,
                         "mdd_net": mdd(net),
                         "avg_extra_cost_bp": float(np.mean(np.abs(np.diff(w))) * COST * 1e4),
                         "avg_w": float(np.nanmean(w))})
        oracle = max(rows, key=lambda r: r["oox_dsr_net"])
        isfit = max(rows, key=lambda r: r["is_dsr"])
        out["tilts"][key] = {"oracle_ceiling": oracle, "is_fitted": isfit, "n_k": len(rows)}
        print(f"    [{key}] ORACLE OOS dSR net {oracle['oox_dsr_net']:+.4f} @k "
              f"{oracle['k']:.2f} | ex2020 {oracle['oox_dsr_net_x20']:+.4f} "
              f"(SAC {oracle['full_sac_pp_net']:+.2f}pp) | "
              f"IS-FIT IS dSR {isfit['is_dsr']:+.4f} @k {isfit['k']:.2f} -> "
              f"OOS net {isfit['oox_dsr_net']:+.4f} ex2020 {isfit['oox_dsr_net_x20']:+.4f}")
        return oracle, isfit

    print(f"champion: full SR {base_full:.4f}  OOS {base_oos:.4f}  "
          f"OOS_x20 {base_oos_x20:.4f}  bar OOS dSR +{BAR}")
    print("== reachability: causal TEU tilts of the champion (weight clipped [0.5,1.5]) ==")
    ceilings = {}; ceilings_x20 = {}; isfits = {}
    for nm in PRIMARY:
        raw = series[nm].values.astype(float)
        transforms = {
            "lvl": raw,
            "d1": np.r_[np.nan, np.diff(raw)],
        }
        for tname, x in transforms.items():
            if np.isfinite(x).sum() < 300:
                continue
            xw = x.copy()
            fin = np.isfinite(xw)
            if fin.sum() > 30:
                lo, hi = np.nanpercentile(xw, [1, 99])
                xw = np.clip(xw, lo, hi)
            xlag = np.r_[np.nan, xw[:-1]]
            zlag = np.r_[np.nan, expanding_z(xw, idx)[:-1]]
            terclag = np.r_[np.nan, causal_tercile(xw, idx)[:-1]]
            print(f"\n  axis {nm} [{tname}]")
            for label, sig in (("linear_z", zlag), ("sign", np.sign(xlag)),
                               ("tercile", terclag)):
                key = f"{nm}:{tname}:{label}"
                o, i = scan(key, sig)
                ceilings[key] = o["oox_dsr_net"]
                ceilings_x20[key] = o["oox_dsr_net_x20"]
                isfits[key] = i["oox_dsr_net"]

    best_ceiling = max(ceilings.values()); best_isfit = max(isfits.values())
    best_key = max(ceilings, key=ceilings.get)
    best_ceiling_x20 = ceilings_x20[best_key]
    out["best_oracle_ceiling_oos_dsr_net"] = best_ceiling
    out["best_oracle_ceiling_oos_dsr_net_x20"] = best_ceiling_x20
    out["best_oracle_ceiling_key"] = best_key
    out["best_isfit_oos_dsr_net"] = best_isfit
    out["verdict"] = ("CLOSE: oracle ceiling %.4f (ex2020 %.4f) < bar %.3f"
                      % (best_ceiling, best_ceiling_x20, BAR)
                      if best_ceiling < BAR else
                      "SEAL-WORTHY: ceiling %.4f >= bar" % best_ceiling)
    print(f"\n== BEST oracle ceiling OOS dSR net {best_ceiling:+.4f} "
          f"(ex2020 {best_ceiling_x20:+.4f}) ({best_key})  "
          f"best IS-fit {best_isfit:+.4f}  vs bar +{BAR} ==")
    print(f"== VERDICT == {out['verdict']}")

    outpath = Path(__file__).with_suffix(".json")
    outpath.write_text(json.dumps(out, indent=1, default=float))
    print(f"\nwrote {outpath}")


if __name__ == "__main__":
    main()
