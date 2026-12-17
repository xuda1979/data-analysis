"""
FRONTIER_BOUNDS_1 / part 2 — REPORT-ONLY multi-sleeve feasibility oracle.
NOT a hunt, NOT a seal, NOT a candidate. No tradeable rule is defined here.

Why it is a valid UPPER bound:
  The weights are chosen WITH FULL-SAMPLE HINDSIGHT (they see OOS), so the
  resulting OOS dSR is the maximum any IS-fitted static rule could reach, up to
  the optimiser's own convergence. Any real rule is a function of IS data only
  and therefore must land at or below this number.

Three sleeve sets:
  generous : all 42 on-disk library series (includes the two discredited
             families: XGB1y frequency-flattened, L_S flip-bug cluster)
  honest   : drops XGB1y_deploy (DEAD row 13 flattening artifact) and the
             L_S_* family (CAMP_SHORT: generator flips the short leg,
             |short|~=0 -> books are not what their names say)
  strict   : honest minus anything whose OOS live fraction < 0.90

Blend: r = (1-w)*r_champ + w*sum_i u_i s_i ,  u>=0, sum u = 1, w in [0,1]
Constraint (G2): full-window CAGR >= champ_CAGR - 0.005
Objective: maximise OOS SR.
"""
import glob
import json
import os

import numpy as np
import pandas as pd
from scipy.optimize import minimize

CHAMP = "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
LIB = "campaign/results/sleeve_library/*.csv"
G2_TOL = 0.005
IS_END = pd.Timestamp("2017-01-01")


def sr(r):
    s = np.std(r, ddof=1)
    return float(np.mean(r) / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(r))) - 1.0)


DISCREDITED = {"XGB1y_deploy"}
FLIPBUG_PREFIX = "L_S_"


def load():
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    oos = champ.index >= pd.Timestamp("2017-01-02")
    sleeves = {}
    live = {}
    for f in sorted(glob.glob(LIB)):
        n = os.path.basename(f)[:-4]
        d = pd.read_csv(f)
        d = d.rename(columns={d.columns[0]: "date", "ret": "ret"})
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        d["ret"] = pd.to_numeric(d["ret"], errors="coerce")
        d = d.dropna(subset=["date"]).set_index("date")["ret"]
        d = d[~d.index.duplicated(keep="last")]
        s = d.reindex(champ.index).fillna(0.0).astype(float).values
        if np.abs(s).sum() == 0.0:
            continue
        sleeves[n] = s
        live[n] = float((s != 0.0)[oos].mean())
    return champ, oos, sleeves, live


def optimize(names, champ, oos, sleeves, n_starts=12, seed=20261126):
    C = champ.values
    S = np.column_stack([sleeves[n] for n in names])
    c_full = cagr(C)
    c_sr_oos = sr(C[oos])
    k = len(names)
    # variables: [u_0..u_{k-1}, w]
    def obj(x):
        u, w = x[:k], x[k]
        u = np.maximum(u, 0.0)
        su = u.sum()
        if su <= 1e-12:
            return 0.0
        u = u / su
        r = (1.0 - w) * C + w * (S @ u)
        return -sr(r[oos])
    cons = [
        {"type": "eq", "fun": lambda x: np.sum(x[:k]) - 1.0},
        {"type": "ineq", "fun": lambda x: cagr((1.0 - x[k]) * C + x[k] * (S @ (np.maximum(x[:k], 0.0) / max(np.sum(x[:k]), 1e-12)))) - (c_full - G2_TOL)},
    ]
    bounds = [(0.0, 1.0)] * k + [(0.0, 1.0)]
    rng = np.random.default_rng(seed)
    starts = [np.append(np.ones(k) / k, 0.05)]
    for i in range(k):
        e = np.zeros(k); e[i] = 1.0
        for w in (0.05, 0.15, 0.30):
            starts.append(np.append(e, w))
    for _ in range(n_starts):
        starts.append(np.append(rng.dirichlet(np.ones(k)), rng.uniform(0.01, 0.3)))
    best = None
    for x0 in starts:
        try:
            r = minimize(obj, x0, method="SLSQP", bounds=bounds, constraints=cons,
                         options={"maxiter": 400, "ftol": 1e-12})
        except Exception:
            continue
        if not r.success:
            continue
        x = r.x
        u = np.maximum(x[:k], 0.0); su = u.sum()
        if su <= 1e-12:
            continue
        u = u / su; w = float(x[k])
        rb = (1.0 - w) * C + w * (S @ u)
        dsr = sr(rb[oos]) - c_sr_oos
        give = c_full - cagr(rb)
        if give > G2_TOL + 1e-9:
            continue
        if best is None or dsr > best["dSR"]:
            best = {"dSR": dsr, "w": w, "give_pp": give * 100,
                    "u": {n: float(round(v, 4)) for n, v in zip(names, u) if v > 1e-3}}
    return best


def main():
    champ, oos, sleeves, live = load()
    honest = [n for n in sleeves if n not in DISCREDITED and not n.startswith(FLIPBUG_PREFIX)]
    strict = [n for n in honest if live[n] >= 0.90]
    sets = {
        "generous_all42": list(sleeves),
        "honest_36": honest,
        "strict_live90": strict,
    }
    out = {"status": "REPORT_ONLY_NOT_A_HUNT", "champ_cagr": cagr(champ.values),
           "champ_sr_oos": sr(champ.values[oos]), "g1_bar": 0.15, "sets": {}}
    for label, names in sets.items():
        b = optimize(names, champ, oos, sleeves)
        print("\n[%s] k=%d  best_dSR=%.6f  w=%.3f  cagr_giveup=%.4fpp"
              % (label, len(names), b["dSR"], b["w"], b["give_pp"]))
        print("   top u:", dict(sorted(b["u"].items(), key=lambda kv: -kv[1])[:6]))
        out["sets"][label] = {"k": len(names), "best_dSR": b["dSR"], "w": b["w"],
                              "cagr_giveup_pp": b["give_pp"], "u": b["u"],
                              "clears_g1": bool(b["dSR"] >= 0.15)}
    worst = max(v["best_dSR"] for v in out["sets"].values())
    out["max_over_sets"] = worst
    out["verdict"] = "ORACLE_CANNOT_CLEAR_G1" if worst < 0.15 else "ORACLE_CLEARS_G1"
    print("\nMAX over sets: %.6f -> %s" % (worst, out["verdict"]))
    with open("campaign/hunts/FRONTIER_BOUNDS_1/work/multi_oracle.json", "w") as fh:
        json.dump(out, fh, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
