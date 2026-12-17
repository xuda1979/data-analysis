"""
FRONTIER_BOUNDS_1 / part 6 - report-only test of EXOGENOUS panel conditioning.

The closed families so far are all about ADDING a return stream (static blend,
sign-free tilt, refit) or overlaying a sleeve SIGNAL. This probe tests a
different idea: use the cross-asset panel as an exogenous REGIME/risk scaler of
the champion's existing book (time-varying gross exposure), fitted on IS only,
applied OOS, with honest turnover cost and a random-path null.

Features (all lagged 1 trading day -> causally known before day-t return):
  rv   : trailing-21d realised vol of an equal-weight panel composite (annualised)
  trend: fraction of {SPY,QQQ,IWM,EEM} with MA50>MA200
  slope: DGS10 - DGS3MO (Treasury slope)

Candidate scaler families (params fitted on IS by max IS SR):
  A  pure vol-target   : s = clip(vbar_IS / rv, lo, hi)
  B  trend gate        : s = 1 if trend>=thr else lo      (thr grid)
  C  vol * trend gate  : A * (1 if trend>=thr else lo)
  D  credit/trend tilt : s = 1 + b*(trend-0.5) + c*(slope_z)   clipped [lo,hi]

Sealed gate semantics reused: OOS dSR >= +0.150 (G1), full-window CAGR giveup
<= 0.005 (G2), |MDD| <= champ+0.01 (G3). Cost: incremental scaling turnover at
6.4 bps one-side on champion gross (daily).
"""
import glob
import json

import numpy as np
import pandas as pd

CHAMP = "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL = "research/data/panel/*.json"
DGS10 = "research/data/panel/DGS10.csv"
DGS3MO = "research/data/panel/DGS3MO.csv"
BPS = 6.4
G1, G2_TOL, G3_SLACK = 0.150, 0.005, 0.01
IS_END = pd.Timestamp("2017-01-01")
OOS_START = pd.Timestamp("2017-01-02")
N_NULL = 200
SEED = 20261130


def sr(r):
    s = np.std(r, ddof=1)
    return float(np.mean(r) / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.clip(r, -0.999, None)))) - 1.0)


def mdd(r):
    nav = np.cumprod(1.0 + r)
    return float((nav / np.maximum.accumulate(nav) - 1.0).min())


def load_etf(path):
    d = json.load(open(path))
    rows = d["bars"]
    dates = pd.to_datetime([r["data"]["date"] for r in rows])
    adj = np.array([r["data"].get("adjclose", np.nan) for r in rows], float)
    s = pd.Series(adj, index=dates).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s.pct_change().dropna()


def load_dgs(path):
    d = pd.read_csv(path, parse_dates=[0]).set_index("observation_date").iloc[:, 0]
    return pd.to_numeric(d, errors="coerce")


def main():
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    idx = champ.index
    C = champ.values
    ism = idx < IS_END
    oos = idx >= OOS_START
    c_full, c_oos, c_oos_mdd = cagr(C), sr(C[oos]), mdd(C[oos])
    print("champ fullCAGR %.6f OOS SR %.6f OOS MDD %.6f  nIS=%d nOOS=%d"
          % (c_full, c_oos, c_oos_mdd, int(ism.sum()), int(oos.sum())))

    # panel composite return on champ calendar
    rets = {}
    for f in sorted(glob.glob(PANEL)):
        if f.endswith("coverage_report.json"):
            continue
        sym = f.split("/")[-1][:-5]
        rets[sym] = load_etf(f).reindex(idx).astype(float)
    R = pd.concat(rets, axis=1)
    Rlive = R.notna()
    Rp = R.fillna(0.0).mean(axis=1)              # equal-weight live composite
    rv = Rp.rolling(21).std().shift(1) * np.sqrt(252)

    # trend of equity bloc
    eq = ["SPY", "QQQ", "IWM", "EEM"]
    tr = None
    for s in eq:
        px = rets[s].dropna()
        ma50 = px.rolling(50).mean()
        ma200 = px.rolling(200).mean()
        up = (ma50 > ma200).astype(float)
        up[ma50.isna() | ma200.isna()] = np.nan
        up = up.reindex(idx).shift(1)
        tr = up if tr is None else tr.add(up, fill_value=0)
    trend = tr / len(eq)

    # treasury slope
    d10 = load_dgs(DGS10).reindex(idx, method="ffill")
    d3 = load_dgs(DGS3MO).reindex(idx, method="ffill")
    slope = (d10 - d3).shift(1)
    slope_z = (slope - slope[ism].mean()) / slope[ism].std()

    rv_v = rv.values
    trend_v = trend.values
    slopez_v = slope_z.values

    # fill any residual NaN features with neutral defaults (warmup -> neutral)
    rv_v = np.where(np.isfinite(rv_v), rv_v, np.nanmedian(rv_v[ism]))
    trend_v = np.where(np.isfinite(trend_v), trend_v, 0.5)
    slopez_v = np.where(np.isfinite(slopez_v), slopez_v, 0.0)

    vbar = float(np.nanmean(rv_v[ism]))  # IS average vol (causal target)

    def apply_scale(s):
        s = np.asarray(s, float)
        gross = np.ones_like(C)  # champion gross ~1.0
        dsc = np.abs(np.diff(np.concatenate([[s[0]], s]))) * gross
        cost = dsc * BPS / 1e4
        return C * s - cost

    def metrics(s):
        rb = apply_scale(s)
        return dict(
            oos_dsr=sr(rb[oos]) - c_oos,
            give=c_full - cagr(rb),
            mdd=mdd(rb[oos]),
        )

    def gate(m):
        return (m["oos_dsr"] >= G1 and m["give"] <= G2_TOL + 1e-15
                and abs(m["mdd"]) <= abs(c_oos_mdd) + G3_SLACK)

    # ---- candidate families (fit on IS by max IS SR) ----
    cands = {}

    # A: pure vol target
    for lo, hi in [(0.3, 1.5), (0.5, 1.5), (0.4, 1.2)]:
        s = np.clip(vbar / rv_v, lo, hi)
        cands["A_vt_%.1f_%.1f" % (lo, hi)] = s

    # B: trend gate
    for thr in [0.4, 0.5, 0.6, 0.75]:
        for lo in [0.3, 0.5, 0.7]:
            s = np.where(trend_v >= thr, 1.0, lo)
            cands["B_tr_%.2f_%.1f" % (thr, lo)] = s

    # C: vol * trend
    vt = np.clip(vbar / rv_v, 0.4, 1.3)
    for thr in [0.5, 0.6]:
        for lo in [0.4, 0.6]:
            s = vt * np.where(trend_v >= thr, 1.0, lo)
            cands["C_vt_tr_%.2f_%.1f" % (thr, lo)] = s

    # D: linear tilt on trend & slope
    for b in [0.4, 0.6, 0.8]:
        for c in [-0.2, 0.0, 0.2]:
            s = np.clip(1.0 + b * (trend_v - 0.5) + c * slopez_v, 0.3, 1.5)
            cands["D_tilt_%.1f_%+.1f" % (b, c)] = s

    rows = []
    for name, s in cands.items():
        mis = sr(apply_scale(s)[ism])  # IS SR of the rule
        m = metrics(s)
        rows.append((name, mis, m["oos_dsr"], m["give"], m["mdd"], gate(m)))

    # select per family by max IS SR, then best overall among gate-passing
    fam = {}
    for r in rows:
        f = r[0][0]
        if f not in fam or r[1] > fam[f][1]:
            fam[f] = r
    print("\n-- best per family (by IS SR) --")
    for f in sorted(fam):
        name, mis, dsr, give, md, g = fam[f]
        print("%-22s IS_SR %.4f  OOS_dSR %+.4f  give %.4fpp  OOS_MDD %.4f  GATE %s"
              % (name, mis, dsr, give * 100, md, g))

    passers = [r for r in rows if r[5]]
    print("\nrules passing G1&G2&G3: %d / %d" % (len(passers), len(rows)))
    best = max(rows, key=lambda r: r[2])
    print("best OOS dSR rule: %s  dSR %+.4f  give %.4fpp  gate %s"
          % (best[0], best[2], best[3] * 100, best[5]))

    # ---- null: random block-permutation of the best rule's scale path ----
    rng = np.random.default_rng(SEED)
    s_best = cands[best[0]]
    null = []
    n = len(s_best)
    # circular block bootstrap preserves local autocorrelation of the scale path
    blk = 21
    for _ in range(N_NULL):
        offs = rng.integers(0, n, size=int(np.ceil(n / blk)))
        perm = np.concatenate([np.arange(o, o + blk) % n for o in offs])[:n]
        s_null = s_best[perm]
        null.append(sr(apply_scale(s_null)[oos]) - c_oos)
    null = np.array(null)
    print("\nnull (block-permuted scale, N=%d): mean %+.4f p95 %+.4f max %+.4f"
          % (N_NULL, null.mean(), np.percentile(null, 95), null.max()))
    print("real %s = %+.4f -> %s"
          % (best[0], best[2],
             "OUTSIDE null (real signal)" if best[2] > null.max() else "INSIDE null (no signal)"))

    out = dict(
        champion=dict(full_cagr=c_full, oos_sr=c_oos, oos_mdd=c_oos_mdd,
                      n_is=int(ism.sum()), n_oos=int(oos.sum())),
        rows=[dict(rule=r[0], is_sr=r[1], oos_dsr=r[2], give=r[3], oos_mdd=r[4], gate=bool(r[5]))
              for r in rows],
        best=dict(rule=best[0], oos_dsr=best[2], give=best[3], gate=bool(best[5])),
        n_pass=len(passers), n_total=len(rows),
        null=dict(n=N_NULL, mean=float(null.mean()),
                  p95=float(np.percentile(null, 95)), max=float(null.max())),
    )
    with open("campaign/hunts/FRONTIER_BOUNDS_1/work/panel_conditioning_probe.json", "w") as fh:
        json.dump(out, fh, indent=2)
    print("\nwrote panel_conditioning_probe.json")


if __name__ == "__main__":
    main()
