"""
FRONTIER_BOUNDS_1 / part 3 — INDEPENDENT verification of the honest-set bound.
REPORT-ONLY. Different optimiser family (dense seeded Dirichlet random search
over the sleeve simplex x w grid) so that a SLSQP local optimum cannot be
mistaken for the true upper bound.

Same conventions and same G2 constraint as multi_oracle.py, same sleeve sets.
"""
import glob
import json
import os

import numpy as np
import pandas as pd

CHAMP = "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
LIB = "campaign/results/sleeve_library/*.csv"
G2_TOL = 0.005
DISCREDITED = {"XGB1y_deploy"}
FLIPBUG_PREFIX = "L_S_"
N_DRAWS = 20000
SEED = 20261127
W_GRID = np.round(np.arange(0.0, 0.401, 0.01), 3)
CHUNK = 2000


def sr(r):
    s = np.std(r, ddof=1)
    return float(np.mean(r) / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(r))) - 1.0)


def load():
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    oos = np.asarray(champ.index >= pd.Timestamp("2017-01-02"))
    sleeves, live = {}, {}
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


def search(names, champ, oos, sleeves):
    C = champ.values
    S = np.column_stack([sleeves[n] for n in names])
    c_full = cagr(C)
    c_sr_oos = sr(C[oos])
    C_o, S_o = C[oos], S[oos]
    k = len(names)
    rng = np.random.default_rng(SEED)
    best = {"dSR": -9e9}
    done = 0
    # stratified sampling: sparse Dirichlet draws (small alpha concentrates on
    # a few sleeves) interleaved with diffuse ones, so corner optima in high
    # dimension are actually reached -- Dirichlet(1) alone almost never does.
    ALPHAS = (0.03, 0.1, 0.3, 1.0)
    while done < N_DRAWS:
        m = min(CHUNK, N_DRAWS - done)
        alpha = ALPHAS[(done // CHUNK) % len(ALPHAS)]
        U = rng.dirichlet(np.full(k, alpha), size=m)      # m x k
        Su = S @ U.T                                     # n_full x m
        Su_o = S_o @ U.T                                 # n_oos x m
        mean_u = Su_o.mean(axis=0)
        std_u = Su_o.std(axis=0, ddof=1)
        mu_c, sd_c = C_o.mean(), C_o.std(ddof=1)
        # full-window log growth per draw (needed for the G2 constraint)
        lg = np.log1p(Su)                                # n_full x m
        lg_c = np.log1p(C)
        for w in W_GRID:
            rb_mean = (1 - w) * mu_c + w * mean_u
            # variance of blend
            var = (1 - w) ** 2 * sd_c ** 2 + w ** 2 * std_u ** 2 \
                  + 2 * (1 - w) * w * ((C_o[:, None] - mu_c) * (Su_o - mean_u)).mean(axis=0) * (len(C_o) / (len(C_o) - 1))
            sd = np.sqrt(np.maximum(var, 1e-30))
            sr_b = rb_mean / sd * np.sqrt(252)
            dsr = sr_b - c_sr_oos
            # CAGR proxy via mean log growth (exact formula uses full-window mean log1p)
            g = lg_c.mean() * (1 - w) + lg.mean(axis=0) * w
            # NOTE: log-growth is NOT linear in w for the blend; recompute properly for
            # candidates that survive the SR filter only.
            idx = np.where(dsr > best["dSR"])[0]
            if idx.size:
                order = idx[np.argsort(-dsr[idx])][:20]
                for i in order:
                    rb = (1 - w) * C + w * Su[:, i]
                    give = c_full - cagr(rb)
                    if give > G2_TOL + 1e-12:
                        continue
                    d = sr(rb[oos]) - c_sr_oos
                    if d > best["dSR"]:
                        best = {"dSR": float(d), "w": float(w),
                                "give_pp": float(give * 100),
                                "u": {n: float(round(v, 4)) for n, v in zip(names, U[i]) if v > 1e-3}}
        done += m
    return best


def main():
    champ, oos, sleeves, live = load()
    honest = [n for n in sleeves if n not in DISCREDITED and not n.startswith(FLIPBUG_PREFIX)]
    strict = [n for n in honest if live[n] >= 0.90]
    out = {"status": "REPORT_ONLY_NOT_A_HUNT", "method": "dense_dirichlet_random_search",
           "n_draws": N_DRAWS, "seed": SEED, "g1_bar": 0.15, "sets": {}}
    for label, names in (("honest_36", honest), ("strict_live90", strict)):
        b = search(names, champ, oos, sleeves)
        print("[%s] k=%d best_dSR=%.6f w=%.2f giveup=%.4fpp" %
              (label, len(names), b["dSR"], b["w"], b["give_pp"]))
        print("   top u:", dict(sorted(b["u"].items(), key=lambda kv: -kv[1])[:6]))
        out["sets"][label] = {"k": len(names), "best_dSR": b["dSR"], "w": b["w"],
                              "cagr_giveup_pp": b["give_pp"], "u": b["u"],
                              "clears_g1": bool(b["dSR"] >= 0.15)}
    worst = max(v["best_dSR"] for v in out["sets"].values())
    out["max_over_sets"] = float(worst)
    out["verdict"] = "ORACLE_CANNOT_CLEAR_G1" if worst < 0.15 else "ORACLE_CLEARS_G1"
    print("\nrandom-search MAX over sets: %.6f -> %s" % (worst, out["verdict"]))
    with open("campaign/hunts/FRONTIER_BOUNDS_1/work/multi_oracle_verify.json", "w") as fh:
        json.dump(out, fh, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
