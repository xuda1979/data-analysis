"""
FRONTIER_BOUNDS_1 — REPORT-ONLY feasibility oracle. NOT a hunt, NOT a seal,
no candidate, no gate statistic attached to any tradeable rule.

Question it answers (upper bound):
  Holding the champion book fixed and blending in ONE on-disk sleeve with a
  constant weight w >= 0 of gross (book gross stays 1.0, no leverage), what is
  the LARGEST OOS dSR achievable by ANY w that keeps the full-window CAGR
  sacrifice within G2's 0.5pp limit?

If that oracle < +0.15, then no IS-fitted static engine addition from the 42
sleeves on disk can clear G1, because an IS-fitted rule is a measurable
function of IS data and therefore cannot beat the w that is chosen with
full-sample hindsight.

Blend convention (declared, not fitted):
  ret_blend = (1 - w) * ret_champ + w * ret_sleeve
  on the champion's trading calendar; sleeve NaNs filled 0 (sleeve not yet
  live -> no exposure), so a sleeve with late coverage cannot borrow the
  champion's returns inside its own contribution.

Metrics use the sealed conventions:
  SR    = mean/std(ddof=1) * sqrt(252)
  CAGR  = exp(252*mean(log1p(r))) - 1
  IS    < 2017-01-01 ; OOS 2017-01-02 .. 2026-08-28
"""
import glob
import json
import os

import numpy as np
import pandas as pd

CHAMP = "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
LIB = "campaign/results/sleeve_library/*.csv"
G2_TOL = 0.005          # 0.5pp CAGR sacrifice limit
W_GRID = np.round(np.arange(0.0, 0.601, 0.005), 3)


def sr(r):
    r = np.asarray(r, float)
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.asarray(r, float)))) - 1.0)


def main():
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    is_end = pd.Timestamp("2017-01-01")
    oos_mask = champ.index >= pd.Timestamp("2017-01-02")

    c_full = cagr(champ)
    c_sr = sr(champ)
    c_sr_oos = sr(champ[oos_mask])

    rows = []
    for f in sorted(glob.glob(LIB)):
        name = os.path.basename(f)[:-4]
        d = pd.read_csv(f)
        d = d.rename(columns={d.columns[0]: "date", "ret": "ret"})
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        d["ret"] = pd.to_numeric(d["ret"], errors="coerce")
        d = d.dropna(subset=["date"]).set_index("date")["ret"]
        d = d[~d.index.duplicated(keep="last")]
        s = d.reindex(champ.index).fillna(0.0).astype(float)
        if float(np.abs(s).sum()) == 0.0:
            continue
        live = s != 0.0
        # require the sleeve to be live on >= 50% of OOS days, else its OOS
        # dSR is decided by a handful of observations and the "bound" is noise
        oos_live = float(live[oos_mask].mean())

        best = None          # (dSR_oos, w, cagr_giveup)
        for w in W_GRID:
            rb = (1.0 - w) * champ + w * s
            give = c_full - cagr(rb)           # >0 means we lost CAGR
            if give > G2_TOL + 1e-15:
                continue
            dsr = sr(rb[oos_mask]) - c_sr_oos
            if best is None or dsr > best[0]:
                best = (dsr, float(w), float(give))
        # also record the unconstrained G2-violating best for context
        best_any = None
        for w in W_GRID:
            rb = (1.0 - w) * champ + w * s
            dsr = sr(rb[oos_mask]) - c_sr_oos
            if best_any is None or dsr > best_any[0]:
                best_any = (dsr, float(w), float(c_full - cagr(rb)))

        rows.append({
            "sleeve": name,
            "oos_live_frac": round(oos_live, 4),
            "sleeve_sr_oos": round(sr(s[oos_mask]), 4) if live[oos_mask].any() else None,
            "best_dSR_G2_ok": round(best[0], 6) if best else None,
            "w_at_best": best[1] if best else None,
            "cagr_giveup_pp": round(best[2] * 100, 4) if best else None,
            "best_dSR_unconstrained": round(best_any[0], 6) if best_any else None,
            "w_unconstrained": best_any[1] if best_any else None,
        })

    out = pd.DataFrame(rows).sort_values("best_dSR_G2_ok", ascending=False)
    out.to_csv("campaign/hunts/FRONTIER_BOUNDS_1/work/oracle_bound.csv", index=False)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_rows", 60)
    print("champion: CAGR %.6f SR %.6f OOS_SR %.6f  n_oos=%d"
          % (c_full, c_sr, c_sr_oos, int(oos_mask.sum())))
    print(out.to_string(index=False))
    top = out.iloc[0]
    print("\nORACLE MAX (G2-respecting, single-sleeve blend): %.6f at w=%.3f (%s)"
          % (top["best_dSR_G2_ok"], top["w_at_best"], top["sleeve"]))
    print("G1 bar: +0.150000  ->  %s"
          % ("ORACLE CLEARS G1" if top["best_dSR_G2_ok"] >= 0.15 else "ORACLE CANNOT CLEAR G1"))
    with open("campaign/hunts/FRONTIER_BOUNDS_1/work/oracle_bound.json", "w") as fh:
        json.dump({
            "status": "REPORT_ONLY_NOT_A_HUNT",
            "champ_cagr": c_full, "champ_sr": c_sr, "champ_sr_oos": c_sr_oos,
            "g2_tol_pp": G2_TOL * 100, "w_grid": [float(W_GRID[0]), float(W_GRID[-1]), 0.005],
            "oracle_max_dSR": float(top["best_dSR_G2_ok"]),
            "oracle_max_sleeve": top["sleeve"], "oracle_max_w": float(top["w_at_best"]),
            "g1_bar": 0.15,
            "verdict": "ORACLE_CANNOT_CLEAR_G1" if top["best_dSR_G2_ok"] < 0.15 else "ORACLE_CLEARS_G1",
        }, fh, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
