"""
FRONTIER_BOUNDS_1 / part 5 - report-only oracle over the NEW cross-asset panel
(research/data/panel/*.json: 20 ETFs from keyless Yahoo, qualified 2026-11-04).

Question: holding the champion fixed and blending in ONE panel ETF with constant
weight w>=0 of gross (no leverage), what is the largest OOS dSR achievable by ANY
w that keeps full-window CAGR sacrifice <= G2's 0.5pp? If < +0.150, no static
addition of a panel ETF can clear G1.

Sleeve daily return = adjclose pct_change (adjusted for div/split). Sleeve is
reindexed onto the champion's trading calendar (union later), NaN->0 exposure
before its inception. Same sealed metrics as oracle_bound.py.
"""
import glob
import json

import numpy as np
import pandas as pd

CHAMP = "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL = "research/data/panel/*.json"
G2_TOL = 0.005
W_GRID = np.round(np.arange(0.0, 0.601, 0.005), 3)


def sr(r):
    r = np.asarray(r, float)
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.asarray(r, float)))) - 1.0)


def load_etf(path):
    d = json.load(open(path))
    rows = d["bars"]
    dates = pd.to_datetime([r["data"]["date"] for r in rows])
    adj = np.array([r["data"].get("adjclose", np.nan) for r in rows], float)
    s = pd.Series(adj, index=dates).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s.pct_change().dropna()


def main():
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    oos = champ.index >= pd.Timestamp("2017-01-02")
    c_full, c_sr_oos = cagr(champ), sr(champ[oos])
    print("champion: full CAGR %.6f  OOS SR %.6f  n_oos=%d" % (c_full, c_sr_oos, int(oos.sum())))

    rows = []
    for f in sorted(glob.glob(PANEL)):
        if f.endswith("coverage_report.json"):
            continue
        sym = f.split("/")[-1][:-5]
        etf = load_etf(f)
        s = etf.reindex(champ.index).fillna(0.0).astype(float)
        if float(np.abs(s).sum()) == 0.0:
            continue
        live = s != 0.0
        oos_live = float(live[oos].mean())
        best = None
        for w in W_GRID:
            rb = (1.0 - w) * champ + w * s
            give = c_full - cagr(rb)
            if give > G2_TOL + 1e-15:
                continue
            dsr = sr(rb[oos]) - c_sr_oos
            if best is None or dsr > best[0]:
                best = (dsr, float(w), float(give))
        best_any = None
        for w in W_GRID:
            rb = (1.0 - w) * champ + w * s
            dsr = sr(rb[oos]) - c_sr_oos
            if best_any is None or dsr > best_any[0]:
                best_any = (dsr, float(w), float(c_full - cagr(rb)))
        rows.append({
            "etf": sym,
            "oos_live_frac": round(oos_live, 4),
            "etf_sr_oos": round(sr(s[oos]), 4) if live[oos].any() else None,
            "etf_sr_full": round(sr(s), 4),
            "best_dSR_G2_ok": round(best[0], 6) if best else None,
            "w_at_best": best[1] if best else None,
            "giveup_pp": round(best[2] * 100, 4) if best else None,
            "best_dSR_unc": round(best_any[0], 6),
        })

    out = pd.DataFrame(rows).sort_values("best_dSR_G2_ok", ascending=False)
    out.to_csv("campaign/hunts/FRONTIER_BOUNDS_1/work/panel_oracle.csv", index=False)
    pd.set_option("display.width", 200)
    print(out.to_string(index=False))
    g2 = out.dropna(subset=["best_dSR_G2_ok"])
    if len(g2):
        top = g2.iloc[0]
        print("\nPANEL ORACLE MAX (G2-respecting single-ETF blend): %.6f at w=%.3f (%s)"
              % (top["best_dSR_G2_ok"], top["w_at_best"], top["etf"]))
        print("G1 +0.150 -> %s" % ("CLEARS" if top["best_dSR_G2_ok"] >= 0.15 else "CANNOT CLEAR"))
    topu = out.iloc[0]
    print("unconstrained best: %s dSR %.4f w=%.3f give %.2fpp"
          % (topu["etf"], topu["best_dSR_unc"], topu["w_at_best"] if False else np.nan, np.nan))


if __name__ == "__main__":
    main()
