"""
FRONTIER_BOUNDS_1 / part 4 - REPORT-ONLY long-short sleeve oracle (upper bound).
NOT a hunt, NOT a seal, NOT a candidate. No tradeable rule defined here.

Question it answers:
  Every prior lever kept the book LONG-ONLY over sleeve weights (reweight u>=0,
  rebalance-tilt, walk-forward refit). Those are closed. The one structural
  direction NOT yet measured is a LONG-SHORT tilt of the 12 sleeve streams --
  i.e. SHORTING a sleeve. In linear-algebra terms that is the component of the
  12-sleeve return span OUTSIDE the long-only simplex. Any pairwise "spread"
  sleeve (0.5*s_i - 0.5*s_j) is a special case of this space.

Why it is a valid UPPER bound:
  v is chosen WITH FULL-SAMPLE HINDSIGHT (sees OOS), so the resulting OOS dSR is
  the max any causal IS-fitted long-short sleeve-overlay could reach, up to the
  optimiser's convergence. A real rule is a function of IS data only, hence must
  land at or below this number. Negative result here => whole class closed.

Blend: r = (1-w)*r_champ + w*(F @ v),  ||v||_1 <= 1 (unit gross, free sign),
       w in [0,1].  G2: full-window CAGR >= champ_CAGR - 0.005.
Objective: maximise OOS SR.
F are the RAW sleeve returns (natural ~0.3-1.25% daily vol) so a unit-gross
overlay keeps realistic in-book leverage (~1% daily vol). Do NOT vol-normalise:
unit-std sleeves would make the overlay ~65x champion vol, an out-of-class
degenerate whose clipped tails manufacture spurious CAGR/SR.
"""
import importlib.util, json, sys
import numpy as np, pandas as pd
from scipy.optimize import minimize

BUILD = "campaign/scripts/rawew13v2_build.py"
CHAMP = "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
IS_END = pd.Timestamp("2017-01-01")
G2_TOL = 0.005


def load_build():
    spec = importlib.util.spec_from_file_location("B", BUILD)
    B = importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
    return B


def sr(r):
    s = np.std(r, ddof=1)
    return float(np.mean(r) / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    # signed blends can transiently probe r <= -1 during constraint exploration;
    # floor at -0.999 so log1p is finite (a real book never loses 100%/day).
    return float(np.exp(252.0 * np.mean(np.log1p(np.clip(r, -0.999, None)))) - 1.0)


def main():
    B = load_build()
    net, relw, gross, to, df = B.build()          # champion net + 12-sleeve raw frame
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    # identity: builder net must reproduce champion file
    idmax = float(np.max(np.abs(net.values - champ.reindex(net.index).values)))
    if idmax > 1e-9:
        print("IDENTITY FAIL", idmax); sys.exit(2)
    C = net.values
    F = df.fillna(0.0).values                      # 12 sleeve daily returns, aligned
    names = list(df.columns)
    oos = net.index >= pd.Timestamp("2017-01-02")
    # raw sleeve returns (natural scale); sd kept for reporting only
    sd = F.std(axis=0, ddof=1)
    c_full, c_sr_oos = cagr(C), sr(C[oos])
    k = F.shape[1]

    def blend(u, w):
        return (1.0 - w) * C + w * (F @ u)

    # Smooth softmax reparametrisation: v = softmax(z)[:k] - softmax(z)[k:] gives
    # ||v||_1 <= 1 automatically (no non-smooth |v|_1=1 equality constraint).
    # {w*v : w in [0,1], ||v||_1 <= 1} = {u : ||u||_1 <= 1}, a strict superset of
    # unit-gross vectors -> still a valid UPPER bound, and SLSQP stays smooth.
    def softmax(z):
        z = z - z.max()
        e = np.exp(z)
        return e / e.sum()

    def unpack(x):
        p = softmax(x[:2 * k])
        return p[:k] - p[k:], float(x[2 * k])

    def obj(x):
        u, w = unpack(x)
        return -sr(blend(u, w)[oos])

    def g2_fun(x):
        u, w = unpack(x)
        return cagr(blend(u, w)) - (c_full - G2_TOL)

    cons = [{"type": "ineq", "fun": g2_fun}]
    bounds = [(-10.0, 10.0)] * (2 * k) + [(0.0, 1.0)]
    rng = np.random.default_rng(20261130)
    z0 = np.zeros(2 * k)
    starts = [np.append(z0, 0.05)]
    for i in range(k):
        for sgn in (1.0, -1.0):
            zz = z0.copy(); zz[i if sgn > 0 else k + i] = 3.0
            for w in (0.05, 0.15, 0.30):
                starts.append(np.append(zz, w))
    for _ in range(16):
        zz = rng.standard_normal(2 * k) * 1.5
        starts.append(np.append(zz, rng.uniform(0.01, 0.30)))
    best = None
    for x0 in starts:
        try:
            r = minimize(obj, x0, method="SLSQP", bounds=bounds, constraints=cons,
                         options={"maxiter": 800, "ftol": 1e-12})
        except Exception:
            continue
        if not r.success:
            continue
        u, w = unpack(r.x)
        rb = blend(u, w)
        dsr = sr(rb[oos]) - c_sr_oos
        give = c_full - cagr(rb)
        if give > G2_TOL + 1e-9:
            continue
        if best is None or dsr > best["dSR"]:
            best = {"dSR": dsr, "w": w, "give_pp": give * 100, "l1": float(np.abs(u).sum()),
                    "v": {n: float(round(x, 4)) for n, x in zip(names, u) if abs(x) > 1e-3}}
    out = {"status": "REPORT_ONLY_NOT_A_HUNT", "identity_maxabs": idmax,
           "champ_sr_oos": c_sr_oos, "champ_cagr": c_full, "g1_bar": 0.15,
           "sleeve_vols": {n: float(x) for n, x in zip(names, sd)},
           "best": best}
    out["clears_g1"] = bool(best and best["dSR"] >= 0.15)
    out["verdict"] = "LS_ORACLE_CANNOT_CLEAR_G1" if not out["clears_g1"] else "LS_ORACLE_CLEARS_G1"
    if best:
        print("identity %.3e  champ_oos_sr %.6f" % (idmax, c_sr_oos))
        print("best LS dSR %+.6f  w=%.3f  cagr_giveup=%.4fpp" % (best["dSR"], best["w"], best["give_pp"]))
        print("top |v|:", dict(sorted(best["v"].items(), key=lambda kv: -abs(kv[1]))[:8]))
    print("VERDICT:", out["verdict"])
    with open("campaign/hunts/FRONTIER_BOUNDS_1/work/ls_sleeve_oracle.json", "w") as fh:
        json.dump(out, fh, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
