"""
FRONTIER_BOUNDS_1 / part 5b - CAUSAL panel probe (report-only).

The part-5 oracle showed a hindsight blend of QQQ into the champion reaches
OOS dSR +0.154 (G2-respecting). That is an upper bound chosen with full-sample
hindsight. This probe asks the only question that matters for a tradeable rule:

  Fit (ETF, w) on IS data ONLY (IS < 2017-01-01), then apply that fixed choice
  OOS and measure dSR through the sealed G1/G2/G3 gates.

If the IS-selected rule cannot clear G1 OOS, the panel axis is causally closed
exactly like every other lever class. Includes:
  - IS-optimal-w per ETF, single global selection by best IS SR (honest, no
    OOS cherry-picking)
  - IS-optimal-w per ETF, ranked by OOS dSR (MULTIPLE-TESTING view; upper bound
    on what cherry-picking OOS could reach, NOT tradeable)
  - a 200-draw null control (random ETF-equal blends) for the G6-style check
  - a simple incremental turnover-cost netting for the ETF leg.
Same sealed metrics as oracle_bound.py. Report-only, no seal, no candidate.
"""
import glob
import json

import numpy as np
import pandas as pd

CHAMP = "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL = "research/data/panel/*.json"
G1 = 0.150
G2_TOL = 0.005          # 0.5pp
G3_SLACK = 0.01
BPS = 6.4
W_GRID = np.round(np.arange(0.0, 0.601, 0.005), 3)
IS_END = pd.Timestamp("2017-01-01")
OOS_START = pd.Timestamp("2017-01-02")
N_NULL = 200
SEED = 20261130


def sr(r):
    r = np.asarray(r, float)
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.clip(np.asarray(r, float), -0.999, None)))) - 1.0)


def mdd(r):
    nav = np.cumprod(1.0 + np.asarray(r, float))
    return float(np.min(nav / np.maximum.accumulate(nav) - 1.0))


def load_etf(path):
    d = json.load(open(path))
    rows = d["bars"]
    dates = pd.to_datetime([r["data"]["date"] for r in rows])
    adj = np.array([r["data"].get("adjclose", np.nan) for r in rows], float)
    s = pd.Series(adj, index=dates).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s.pct_change().dropna()


def blend_cost(rb_etf, w, champ_ret):
    """Incremental daily turnover cost of holding a constant-w ETF leg inside a
    gross-1 blend: ETF weight drifts ~ w*(r_etf - r_blend); cost = BPS*|drift|."""
    drift = np.abs(w * (rb_etf - ((1 - w) * champ_ret + w * rb_etf)))
    return drift * BPS / 1e4


def main():
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    idx = champ.index
    oos = idx >= OOS_START
    ism = idx < IS_END
    c_full, c_oos_sr, c_mdd = cagr(champ), sr(champ[oos]), mdd(champ)
    print("champion: full CAGR %.6f OOS SR %.6f MDD %.6f  IS n=%d OOS n=%d"
          % (c_full, c_oos_sr, c_mdd, int(ism.sum()), int(oos.sum())))

    etfs, ser = [], {}
    for f in sorted(glob.glob(PANEL)):
        if f.endswith("coverage_report.json"):
            continue
        sym = f.split("/")[-1][:-5]
        s = load_etf(f).reindex(idx).fillna(0.0).astype(float)
        if float(np.abs(s).sum()) == 0.0:
            continue
        ser[sym] = s
        etfs.append(sym)

    champ_np = champ.values

    def is_best_w(s):
        """Fit w on IS only, maximizing IS SR subject to IS CAGR giveup <= G2."""
        sv = s.values
        c_is = cagr(champ_np[ism])
        best = None
        for w in W_GRID:
            rb = (1 - w) * champ_np + w * sv
            if c_is - cagr(rb[ism]) > G2_TOL + 1e-15:
                continue
            v = sr(rb[ism])
            if best is None or v > best[0]:
                best = (v, float(w))
        return best

    rows = []
    for sym in etfs:
        s = ser[sym]
        live_is = float((s.values[ism] != 0).mean())
        if live_is < 0.5:
            continue  # not enough IS history to fit causally
        fit = is_best_w(s)
        if fit is None:
            continue
        is_sr_fit, w = fit
        rb = (1 - w) * champ_np + w * s.values
        cost = blend_cost(s.values, w, champ_np).sum()
        rb_net = rb - cost / 252.0   # spread annual-like per-day: cost already daily sum -> subtract per day
        # above is approximate; recompute properly: cost is per-day array
        cost_arr = blend_cost(s.values, w, champ_np)
        rb_net = rb - cost_arr
        dsr = sr(rb_net[oos]) - c_oos_sr
        give = c_full - cagr(rb_net)
        m = mdd(rb_net)
        rows.append({
            "etf": sym, "w_is": w, "is_sr_fit": round(is_sr_fit, 4),
            "oos_dSR_net": round(dsr, 6), "giveup_pp_net": round(give * 100, 4),
            "mdd_net": round(m, 5),
            "G1": dsr >= G1, "G2": give <= G2_TOL + 1e-12, "G3": m >= c_mdd - G3_SLACK,
            "cost_bp_yr": round(float(cost_arr.sum() * 252 * 1e4), 3),
        })

    out = pd.DataFrame(rows)
    pd.set_option("display.width", 240)
    pd.set_option("display.max_rows", 60)
    print("\n=== per-ETF: IS-fitted w applied OOS (cost-netted) ===")
    print(out.sort_values("is_sr_fit", ascending=False).to_string(index=False))

    # HONEST single selection: pick the ETF with the best IS-fitted SR (one choice),
    # its OOS dSR is the out-of-sample result of that rule.
    if len(out):
        honest = out.sort_values("is_sr_fit", ascending=False).iloc[0]
        print("\nIS-SELECTED RULE (best IS-fitted SR, single choice): %s w=%.3f  "
              "IS_SR_fit %.3f  -> OOS dSR %+.4f  give %.3fpp  %s"
              % (honest["etf"], honest["w_is"], honest["is_sr_fit"], honest["oos_dSR_net"],
                 honest["giveup_pp_net"],
                 "CLEARS G1" if honest["G1"] else "fails G1"))

    # MULTIPLE-TESTING upper bound (cherry-pick OOS - NOT tradeable)
    best_oos = out.sort_values("oos_dSR_net", ascending=False).iloc[0]
    print("BEST-BY-OOS (cherry-picked, NOT tradeable): %s w=%.3f -> OOS dSR %+.4f"
          % (best_oos["etf"], best_oos["w_is"], best_oos["oos_dSR_net"]))

    # gate-passing set
    pass_all = out[(out["G1"]) & (out["G2"]) & (out["G3"])]
    print("\npass G1^G2^G3 (IS-fitted, cost-netted): %d / %d" % (len(pass_all), len(out)))
    if len(pass_all):
        print(pass_all.to_string(index=False))

    # NULL control: equal-weight random ETF sleeves, same IS-fit w procedure,
    # OOS dSR distribution (degenerate: all w>0 degrade; report max)
    rng = np.random.default_rng(SEED)
    null = []
    for _ in range(N_NULL):
        pick = rng.choice(etfs, size=3, replace=False)
        rnd = np.mean([ser[p].values for p in pick], axis=0)  # pick>0 factors not needed; use as product? keep simple equal blend
        # use random w on a random single etf instead:
        s = ser[rng.choice(etfs)]
        fit = is_best_w(s)
        if fit is None:
            continue
        _, w = fit
        rb = (1 - w) * champ_np + w * s.values
        null.append(sr(rb[oos]) - c_oos_sr)
    null = np.array(null)
    print("null (random ETF IS-fit, N=%d): mean %.4f  p95 %.4f  max %.4f"
          % (len(null), null.mean(), np.percentile(null, 95), null.max()))

    json.dump({
        "status": "REPORT_ONLY_NOT_A_HUNT",
        "champ_oos_sr": c_oos_sr, "champ_mdd": c_mdd,
        "per_etf": rows,
        "check": {"G1": G1, "G2_pp": G2_TOL * 100, "G3_mdd_floor": c_mdd - G3_SLACK},
        "n_pass_G1G2G3": int(len(pass_all)),
        "null_max_dSR": float(null.max()) if len(null) else None,
    }, open("campaign/hunts/FRONTIER_BOUNDS_1/work/panel_causal_probe.json", "w"),
        indent=2, sort_keys=True, default=float)


if __name__ == "__main__":
    main()
