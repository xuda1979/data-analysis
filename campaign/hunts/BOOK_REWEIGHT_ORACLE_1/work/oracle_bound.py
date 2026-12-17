"""BOOK_REWEIGHT_ORACLE_1 — report-only hindsight upper bound on IN-BOOK 12-sleeve reweight.

STATUS: REPORT_ONLY_NOT_A_HUNT. No seal, no candidate rule, no gate statistic.
Mirror of FRONTIER_BOUNDS_1 but for the one static corner it never covered: a
hindsight reallocation of the champion's OWN 12 sleeves (relw simplex), instead of
adding new library sleeves.

Question: is there ANY static in-book weight vector that lifts OOS dSR by >= +0.150
vs the champion while sacrificing <= 0.5pp full-window CAGR (G2)? The oracle sees
the full sample, so its OOS dSR is an UPPER BOUND on any causal in-book rule. If the
oracle CANNOT clear +0.150, the whole in-book static-reweight family (including the
carry sub-simplex) is measured-closed and no sealed cycle is warranted.

Dynamics are byte-identical to rawew13v2_build.build() static branch, re-expressed in
closed form: port_t = GEAR * (relw . (c_t * rho_t)) / (relw . rho_t), with
rho = nav / rowmean(nav), nav = (1+c).cumprod().shift(1). Identity-gated against the
champion CSV (<=1e-12). Costs added exactly for the net polish set.

Run: .venv/bin/python campaign/hunts/BOOK_REWEIGHT_ORACLE_1/work/oracle_bound.py
"""
import hashlib
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = "/home/david/software/data-analysis"
BUILDER = f"{ROOT}/campaign/scripts/rawew13v2_build.py"
CHAMP_CSV = f"{ROOT}/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
WGT_CSV = f"{ROOT}/campaign/results/RAWEW13v2_IS_SR_weights.csv"

PIN_SR = 3.7844894672049048
PIN_ANN = 0.23860978396835986
PIN_MDD = -0.03304849169440516
PIN_CHAMP_SHA16 = "a8ed233bd0f6fd5d"
PIN_WGT_SHA16 = "2b0f5fbc43113149"

OOS_START = pd.Timestamp("2017-01-02")
OOS_END = pd.Timestamp("2026-08-28")
G1_BAR = 0.15
G2_TOL = 0.005
W_MAX = 2.0
BPS = 6.4
N_CHUNK = 2000
N_DRAWS = 60000
ALPHAS = [0.03, 0.1, 0.3, 1.0, 3.0]
SEED = 20261130
N_POLISH = 16


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_builder():
    spec = importlib.util.spec_from_file_location("rawew13v2_build", BUILDER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rawew13v2_build"] = mod
    spec.loader.exec_module(mod)
    mod.ROOT = ROOT
    return mod


def build_df(B):
    parts = {}
    for n in B.NAMES:
        s = B.load(B.PATHS[n])
        if n == "C5ngsum":
            s = s[s.index <= B.C5NGSUM_TRUNC]
        parts[n] = s.dropna()
    df = pd.DataFrame(parts)
    df = df[df.index >= "2008-03-31"]
    df = df[df.index <= B.VINTAGE_END]
    return df


def net_from_relw(B, df, relw):
    """Exact builder static branch (with costs) for a supplied relw vector."""
    relw = pd.Series(relw, index=B.NAMES).astype(float)
    nav = (1 + df.fillna(0)).cumprod().shift(1).fillna(1.0)
    d2 = nav.div(nav.mean(axis=1), axis=0).mul(relw, axis=1)
    d2 = d2.div(d2.sum(axis=1), axis=0) * len(B.NAMES)
    Wg = d2 * (B.GEAR / len(B.NAMES))
    port = (df.fillna(0).values * Wg.values).sum(axis=1)
    to = (Wg.diff().abs().sum(axis=1)).fillna(0.0)
    net = (pd.Series(port, index=df.index)
           - to * B.BPS / 1e4
           - np.maximum(B.GEAR - 1, 0) * B.RATE / 252)
    return net


def sr(r):
    r = np.asarray(r, float)
    return float(r.mean() / r.std(ddof=1) * np.sqrt(252))


def ann(r):
    r = np.asarray(r, float)
    return float(np.exp(252 * np.mean(np.log1p(r))) - 1)


def mdd(r):
    r = np.asarray(r, float)
    nav = np.cumprod(1 + r)
    return float((nav / np.maximum.accumulate(nav) - 1).min())


def gross_port_batch(C, R, W):
    """port[k,t] = GEAR * (W_k . (C_t*R_t)) / (W_k . R_t). C,R are (T,N). W is (K,N)."""
    num = W @ (C * R).T          # (K,T)
    den = W @ R.T                # (K,T)
    return num / den             # GEAR folded out; multiply later


def main():
    B = load_builder()
    df = build_df(B)
    idx = df.index
    oos_mask = (idx >= OOS_START) & (idx <= OOS_END)
    champ = pd.read_csv(CHAMP_CSV, index_col=0).iloc[:, 0]
    champ.index = pd.to_datetime(champ.index)
    wgt = pd.read_csv(WGT_CSV, index_col=0).iloc[:, 0]

    say = print
    say(f"[sha] champ16 {sha256_file(CHAMP_CSV)[:16]} wgt16 {sha256_file(WGT_CSV)[:16]}")

    # ---- identity gate
    net_c = net_from_relw(B, df, wgt.reindex(B.NAMES).fillna(0.0).values)
    j = net_c.index.intersection(champ.index)
    ident = float((net_c.reindex(j) - champ.reindex(j)).abs().max())
    say(f"[G-1] identity vs champ CSV max|d| = {ident:.3e} (must <=1e-12)")
    if ident > 1e-12:
        say("IDENTITY FAIL — refusing"); sys.exit(4)

    champ_v = champ.reindex(idx).values  # align champ on df calendar
    champ_oos_sr = sr(champ_v[oos_mask])
    champ_ann = ann(champ_v)
    champ_full_sr = sr(champ_v)
    say(f"[champ] full SR {champ_full_sr:.6f} ann {champ_ann:.6f} OOS SR {champ_oos_sr:.6f}")

    # ---- closed-form data
    C = df.fillna(0).values.astype(float)                       # (T,N) sleeve returns
    nav = (1 + pd.DataFrame(C, index=idx)).cumprod().shift(1).fillna(1.0).values
    R = nav / nav.mean(axis=1, keepdims=True)                   # (T,N)
    n_assets = len(B.NAMES)
    cap = W_MAX / n_assets
    om = np.asarray(oos_mask)

    def eval_W(W):
        p = gross_port_batch(C, R, W) * B.GEAR                  # (K,T), gross
        anns = np.exp(252 * np.mean(np.log1p(p), axis=1)) - 1
        po = p[:, om]
        m = po.mean(axis=1); s = po.std(axis=1, ddof=1)
        sr_oos = m / s * np.sqrt(252)
        return p, anns, sr_oos

    # ---- seeded dense Dirichlet random search (gross upper bound)
    rng = np.random.default_rng(SEED)
    best = (-1e9, None)
    best_feas = (-1e9, None)
    n_done = 0
    while n_done < N_DRAWS:
        k = min(N_CHUNK, N_DRAWS - n_done)
        alpha = ALPHAS[(n_done // N_CHUNK) % len(ALPHAS)]
        W = rng.dirichlet(np.full(n_assets, alpha), size=k)
        p, anns, sr_oos = eval_W(W)
        d = sr_oos - champ_oos_sr
        feas = anns >= (champ_ann - G2_TOL)
        # best regardless
        bi = int(np.argmax(d))
        if d[bi] > best[0]:
            best = (float(d[bi]), W[bi].copy())
        # best feasible on G2
        if feas.any():
            dm = np.where(feas, d, -1e9)
            fi = int(np.argmax(dm))
            if d[fi] > best_feas[0]:
                best_feas = (float(d[fi]), W[fi].copy(), float(anns[fi]))
        n_done += k
    say(f"[search] {N_DRAWS} draws; best GROSS in-book dSR (feasible) {best_feas[0]:.6f} "
        f"(ann {best_feas[2]:.6f}); best regardless {best[0]:.6f}")

    # ---- collect a diverse pool of strong feasible candidates for net polish
    rng2 = np.random.default_rng(SEED + 1)
    cand = [best_feas[1], wgt.reindex(B.NAMES).fillna(0.0).values,
            np.full(n_assets, 1.0 / n_assets)]
    K2 = 20000
    pool = []
    for _ in range(K2 // N_CHUNK):
        W = rng2.dirichlet(np.full(n_assets, 0.2), size=N_CHUNK)
        p, anns, sr_oos = eval_W(W)
        d = sr_oos - champ_oos_sr
        feas = anns >= (champ_ann - G2_TOL)
        dm = np.where(feas, d, -1e9)
        top = np.argsort(dm)[-40:]
        for t in top:
            if dm[t] > 0:
                pool.append((float(dm[t]), W[t].copy()))
    pool.sort(key=lambda z: -z[0])
    for _, w in pool[:N_POLISH]:
        cand.append(w)

    # ---- net polish (exact costs) with SLSQP
    from scipy.optimize import minimize

    def net_obj(w):
        w = np.clip(w, 0, None)
        s = w.sum()
        if s <= 0:
            return 0.0, w
        w = w / s
        net = net_from_relw(B, df, w)
        d = sr(net.values[om]) - champ_oos_sr
        return d, w

    def objective(w):
        d, _ = net_obj(w)
        return -d

    def g2_con(w):
        _, ww = net_obj(w)
        net = net_from_relw(B, df, ww)
        return ann(net.values) - (champ_ann - G2_TOL)  # >=0 feasible (ann >= floor)

    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0},
            {"type": "ineq", "fun": g2_con}]
    cfx4_i = B.NAMES.index("CFX4")
    bnds = [(0.0, cap)] * n_assets
    bnds[cfx4_i] = (0.0, 0.0)  # CFX4 pinned 0: champion invariant
    best_net = (-1e9, None)
    for w0 in cand:
        w0 = np.array(w0, dtype=float, copy=True); w0[cfx4_i] = 0.0
        if w0.sum() <= 0:
            continue
        w0 = w0 / w0.sum()
        r = minimize(objective, w0, method="SLSQP", bounds=bnds, constraints=cons,
                     options={"maxiter": 400, "ftol": 1e-10})
        if r.success:
            d, ww = net_obj(r.x)
            if g2_con(r.x) >= -1e-6 and d > best_net[0]:
                best_net = (float(d), ww.copy())
    say(f"[polish] best NET in-book OOS dSR {best_net[0]:.6f}")

    # metrics for the best net vector
    res = {}
    if best_net[1] is not None:
        wch = best_net[1]
        net = net_from_relw(B, df, wch)
        res = {
            "best_net_oos_dSR": best_net[0],
            "best_net_full_sr": sr(net.values),
            "best_net_ann": ann(net.values),
            "best_net_mdd": mdd(net.values),
            "best_net_oos_sr": sr(net.values[om]),
            "g2_giveup_pp": (champ_ann - ann(net.values)) * 100,
            "weights": {n: float(w) for n, w in zip(B.NAMES, wch)},
        }
        say(f"[best-net] full SR {res['best_net_full_sr']:.6f} ann {res['best_net_ann']:.6f} "
            f"MDD {res['best_net_mdd']:.6f} OOS SR {res['best_net_oos_sr']:.6f}")
        say("[best-net] weights " + " ".join(f"{n}={w:.4f}" for n, w in res["weights"].items()))

    verdict = ("IN_BOOK_ORACLE_CLEARS_G1" if best_net[0] >= G1_BAR
               else "IN_BOOK_ORACLE_CANNOT_CLEAR_G1")
    out = {
        "status": "REPORT_ONLY_NOT_A_HUNT",
        "verdict": verdict,
        "g1_bar": G1_BAR, "g2_tol_pp": G2_TOL * 100,
        "identity_maxabs": ident,
        "champ_full_sr": champ_full_sr, "champ_ann": champ_ann,
        "champ_oos_sr": champ_oos_sr,
        "best_gross_feas_dSR": best_feas[0],
        "best_gross_any_dSR": best[0],
        "best_net": res,
        "n_draws": N_DRAWS, "seed": SEED,
        "script_sha256": sha256_file(os.path.abspath(__file__)),
        "champ_csv_sha256": sha256_file(CHAMP_CSV),
    }
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "oracle_bound.json"), "w") as f:
        json.dump(out, f, indent=2)
    say(f"VERDICT: {verdict}")


if __name__ == "__main__":
    main()
