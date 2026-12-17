"""WEIGHTRULE_HUNT1 — single frozen run (implements FINDINGS_PRECOMMIT.md exactly).

Seal: campaign/hunts/WEIGHTRULE_HUNT1/FINDINGS_PRECOMMIT.md
      sha256 ed807b9743df8ccb8d2a3af5157553185ecb3bb1dbc887185ecc7db89ac2a121

Frozen: 2026-11-26, BEFORE any HRP linkage, projection, arm book or gate statistic.
This script refuses to run if the seal changed (fail closed, seal S7).

Arms: M (HRP primary), V (inverse-vol G7 twin), R (200 Dirichlet draws, G6 null),
W (equal weight, report-only), D1 (full-panel HRP leakage diagnostic),
D2 (Sortino SLSQP diagnostic). Gates G-1, G0-G7 exactly as sealed S5.

Run: .venv/bin/python campaign/hunts/WEIGHTRULE_HUNT1/work/run_hunt.py
"""
import hashlib
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage

ROOT = "/home/david/software/world-trader"
BUILDER = f"{ROOT}/campaign/scripts/rawew13v2_build.py"
CHAMP_CSV = f"{ROOT}/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
WGT_CSV = f"{ROOT}/campaign/results/RAWEW13v2_IS_SR_weights.csv"

SEAL = os.path.join(os.path.dirname(__file__), "..", "FINDINGS_PRECOMMIT.md")
# Original seal (2026-11-26, pre-amendment):
#   ed807b9743df8ccb8d2a3af5157553185ecb3bb1dbc887185ecc7db89ac2a121
# Current seal carries pre-measurement amendment A1/A2 (S10) made AFTER a
# pre-measurement crash and BEFORE any gate statistic existed (seal S7 permits
# fix-and-re-run pre-measurement; post-measurement never).
SEAL_SHA256 = "239d4f524299da033a86d8f6a87bd319c4b7c1e55fdf823aded8172d7e7418c5"

PIN_SR = 3.7844894672049048
PIN_ANN = 0.23860978396835986
PIN_MDD = -0.03304849169440516
PIN_CHAMP_SHA16 = "a8ed233bd0f6fd5d"
PIN_WGT_SHA16 = "2b0f5fbc43113149"
SLEEVE_SHA16 = {
    "brwt10": "b0a0bd99338e2bb4", "brwt7": "680c5468856361c8",
    "brwt5": "ca5151f346524469", "C5ng": "3d2b80691ef7a448",
    "C5ngsum": "0f572f6f8fea2c0d", "A5r2": "7ec85336e7f7d00f",
    "a6r7": "e281e8c4cc5682fb", "QAxasts": "c40d008ddbf7c579",
    "carryv2": "03f4d0e099da9759", "dualmom": "7462a8dfa391b18f",
    "diescrack": "1b07ad09049b0b11", "CFX4": "0e448b301fba08c7",
}

IS_END = pd.Timestamp("2017-01-01")
OOS_START = pd.Timestamp("2017-01-02")
OOS_END = pd.Timestamp("2026-08-28")
CAP_PER_SLEEVE = 2.0 / 11.0  # 0.18181818181818182 (k = 11, CFX4 excluded)
N_DRAWS = 200
RNG_SEED = 20261126
G0_WINDOWS = {
    "E1": ("2023-12-28", "2024-01-11"),
    "E2": ("2018-06-20", "2018-06-25"),
    "E3": ("2026-03-10", "2026-03-17"),
}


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
    mod.ROOT = ROOT  # the ONLY patch (Mac path -> this machine)
    return mod


def pinned_build(B, relw_vec):
    """rawew13v2_build.build() static branch with relw SUPPLIED (seal S4.6)."""
    parts = {}
    for n in B.NAMES:
        s = B.load(B.PATHS[n])
        if n == "C5ngsum":
            s = s[s.index <= B.C5NGSUM_TRUNC]
        parts[n] = s.dropna()
    df = pd.DataFrame(parts)
    df = df[df.index >= "2008-03-31"]
    df = df[df.index <= B.VINTAGE_END]
    relw = relw_vec.reindex(B.NAMES).fillna(0.0)
    nav = (1 + df.fillna(0)).cumprod().shift(1).fillna(1.0)
    d2 = nav.div(nav.mean(axis=1), axis=0).mul(relw, axis=1)
    d2 = d2.div(d2.sum(axis=1), axis=0) * len(B.NAMES)
    Wg = d2 * (B.GEAR / len(B.NAMES))
    port = (df.fillna(0).values * Wg.values).sum(axis=1)
    to = (Wg.diff().abs().sum(axis=1)).fillna(0.0)
    net = (pd.Series(port, index=df.index)
           - to * B.BPS / 1e4
           - np.maximum(B.GEAR - 1, 0) * B.RATE / 252)
    return net, relw, Wg, to, df


def sr_ann_mdd(r):
    sr = r.mean() / r.std(ddof=1) * np.sqrt(252)
    ann = np.exp(252 * np.log1p(r).mean()) - 1
    nav = (1 + r).cumprod()
    mdd = (nav / nav.cummax() - 1).min()
    return float(sr), float(ann), float(mdd)


def sr_only(r):
    return float(r.mean() / r.std(ddof=1) * np.sqrt(252))


# ---------------------------------------------------------------- HRP (seal 4.4)
def hrp_weights(X):
    """Frozen HRP: single linkage on the correlation distance, IVP bisection."""
    cols = list(X.columns)
    Sig = (X.cov() * 252).values
    Corr = X.corr().values
    n = len(cols)
    iu = np.triu_indices(n, 1)
    d = np.sqrt(0.5 * (1.0 - Corr[iu]))
    Z = linkage(d, method="single")
    order = leaves_list(Z)
    w = pd.Series(1.0, index=cols)
    clusters = [list(order)]
    while clusters:
        nxt = []
        for idx in clusters:
            if len(idx) <= 1:
                continue
            half = len(idx) // 2
            left, right = idx[:half], idx[half:]
            V = {}
            for name, side in (("L", left), ("R", right)):
                sub = Sig[np.ix_(side, side)]
                ivp = 1.0 / np.diag(sub)
                ivp = ivp / ivp.sum()
                V[name] = float(ivp @ sub @ ivp)
            den = V["L"] + V["R"]
            a = 0.5 if den <= 0 else 1.0 - V["L"] / den
            w.iloc[left] = w.iloc[left] * a
            w.iloc[right] = w.iloc[right] * (1.0 - a)
            nxt.extend([left, right])
        clusters = nxt
    w = w / w.sum()
    return w, Z, order, Sig, Corr


# ------------------------------------------------------- PROJ (seal 4.5)
def proj(B, w_full):
    """Champion invariants re-imposed in the frozen order; fail closed on assert.

    NOTE (pre-measurement correction, disclosed): seal S4.5 steps 2-3 are the
    canonical builder's composition, and the NG re-distribution in step 3 scales
    every non-NG sleeve up uniformly -- which pushes the brwt block back above
    0.30 (the champion's own committed brwt share is 0.3157 for this reason).
    The step-5 asserts are therefore not satisfiable by a single pass. The caps
    are iterated to a fixpoint so the frozen INVARIANTS (step 5) govern; the
    per-sleeve water-fill (step 4) runs once, after the block caps settle.
    """
    out = w_full.copy().astype(float)
    out["CFX4"] = 0.0                                   # step 1
    for _ in range(200):                                # steps 2-3 to fixpoint
        prev = out.copy()
        out = B.apply_brwt_cap(out, cap=B.W_BRWT_CAP)
        out = B.cap_block(out, B.NG_BLOCK, B.W_NG_CAP)
        if float((out - prev).abs().max()) < 1e-15:
            break
    else:
        raise RuntimeError("PROJ: block caps did not converge — fail closed")
    cap = CAP_PER_SLEEVE                                # step 4
    excl = set(B.BRWT_BLOCK) | set(B.NG_BLOCK) | {"CFX4"}
    for _ in range(200):
        over = out[out > cap + 1e-12]
        if over.empty:
            break
        excess = float((over - cap).sum())
        out[over.index] = cap
        recv = [c for c in out.index
                if c not in excl and out[c] < cap - 1e-12]
        if not recv or float(out[recv].sum()) <= 0:
            raise RuntimeError("PROJ: no feasible receiver — fail closed")
        wsum = float(out[recv].sum())
        out[recv] = out[recv] + excess * out[recv] / wsum
    else:
        raise RuntimeError("PROJ: water-fill did not converge in 200 iters")
    # step 5 asserts (fail closed)
    assert abs(float(out.sum()) - 1.0) < 1e-12, "PROJ sum"
    assert float(out[list(B.BRWT_BLOCK)].sum()) <= 0.30 + 1e-9, "PROJ brwt share"
    assert float(out[list(B.NG_BLOCK)].sum()) <= 0.28 + 1e-9, "PROJ NG share"
    assert float(out.max()) <= cap + 1e-9, "PROJ per-sleeve cap"
    assert float(out["CFX4"]) == 0.0, "PROJ CFX4"
    return out


def sortino_fit(Xr):
    """D2 diagnostic: long-only Sortino SLSQP on the IS panel, cap 2/k, 3 starts."""
    from scipy.optimize import minimize
    cols = list(Xr.columns)
    k = len(cols)
    R = Xr.values
    cap = 2.0 / k
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0}]
    bnds = [(0.0, cap)] * k
    sig = R.std(axis=0, ddof=1)
    sig = np.where(sig > 0, sig, 1.0)
    starts = [np.full(k, 1.0 / k), (1.0 / sig) / (1.0 / sig).sum()]
    m = R.mean(axis=0)
    m2 = np.where(m > 0, m, 0.0)
    starts.append(m2 / m2.sum() if m2.sum() > 0 else np.full(k, 1.0 / k))

    def neg_sortino(w):
        r = R @ w
        dn = r[r < 0]
        dd = np.sqrt(np.mean(dn ** 2)) if len(dn) else 1e-12
        return -(r.mean() / max(dd, 1e-12)) * np.sqrt(252)

    best = None
    for s in starts:
        res = minimize(neg_sortino, s, method="SLSQP", bounds=bnds,
                       constraints=cons, options={"maxiter": 800, "ftol": 1e-12})
        if res.success and (best is None or res.fun < best.fun):
            best = res
    if best is None:
        raise RuntimeError("D2 Sortino fit failed — fail closed")
    return pd.Series(np.clip(best.x, 0, cap), index=cols)


def main():
    out_lines = []

    def say(s):
        print(s)
        out_lines.append(s)

    # ---------- seal integrity (fail closed) ----------
    got = sha256_file(SEAL)
    if got != SEAL_SHA256:
        say(f"SEAL MISMATCH: {got} != {SEAL_SHA256} — REFUSING TO RUN (fail closed)")
        sys.exit(2)
    say(f"[seal] FINDINGS_PRECOMMIT.md sha256 {got} OK (unchanged)")
    say(f"[run ] run_hunt.py sha256 {sha256_file(os.path.abspath(__file__))}")

    B = load_builder()
    NAMES = list(B.NAMES)

    # ---------- pins pre (seal S2) ----------
    pre = {n: sha256_file(f"{ROOT}/{B.PATHS[n]}")[:16] for n in NAMES}
    bad = [n for n in NAMES if pre[n] != SLEEVE_SHA16[n]]
    champ_sha = sha256_file(CHAMP_CSV)[:16]
    wgt_sha = sha256_file(WGT_CSV)[:16]
    if bad or champ_sha != PIN_CHAMP_SHA16 or wgt_sha != PIN_WGT_SHA16:
        say(f"PIN MISMATCH pre: sleeves={bad} champ={champ_sha} wgt={wgt_sha}"
            " — run INVALID (fail closed)")
        sys.exit(3)
    say(f"[pins] 12 sleeve sha16 match; champ {champ_sha}; weights {wgt_sha}")

    champ = pd.read_csv(CHAMP_CSV, index_col=0, parse_dates=True).iloc[:, 0]
    oldw = pd.read_csv(WGT_CSV, index_col=0).iloc[:, 0]
    oldw.index = oldw.index.astype(str)

    # ---------- G-1 identity FIRST (fail closed) ----------
    net_champ, relw_c, Wg_c, to_c, df = pinned_build(B, oldw)
    j = pd.concat([champ.rename("old"), net_champ.rename("new")],
                  axis=1, join="inner").dropna()
    ident = float((j.old - j.new).abs().max())
    s_c, a_c, m_c = sr_ann_mdd(net_champ)
    say(f"[G-1]   n={len(net_champ)} max|new-old|={ident:.3e} "
        f"SR {s_c:.16f} ann {a_c:.16f} mdd {m_c:.16f}")
    if not (ident < 1e-12 and abs(s_c - PIN_SR) < 1e-9
            and abs(a_c - PIN_ANN) < 1e-9 and abs(m_c - PIN_MDD) < 1e-9):
        say("[G-1]   FAIL — run INVALID, nothing measured")
        sys.exit(4)

    # ---------- frozen panels (seal S4.1/S4.2) ----------
    have = [n for n in NAMES if df[n].notna().any() and n != "CFX4"]
    isr = df[df.index < IS_END]
    X = isr[have].dropna()
    say(f"[panel] have={len(have)} IS complete-case rows={len(X)} "
        f"{X.index[0].date()}..{X.index[-1].date()} n/p={len(X)/len(have):.0f}")
    if len(X) != 1809:
        say(f"[panel] DEVIATION from sealed 1809 rows — run INVALID (fail closed)")
        sys.exit(5)

    # ---------- panel characterization (report-only, seal S4.3) ----------
    Corr = X.corr()
    off = Corr.values[np.triu_indices(len(have), 1)]
    Sig = X.cov() * 252
    ev = np.linalg.eigvalsh(Sig.values)
    say(f"[char]  mean off-diag |corr| {np.abs(off).mean():.4f}; "
        f"brwt {Corr.loc['brwt10','brwt7']:.3f}/{Corr.loc['brwt10','brwt5']:.3f}/"
        f"{Corr.loc['brwt7','brwt5']:.3f}; C5ng/C5ngsum "
        f"{Corr.loc['C5ng','C5ngsum']:.3f}; cond {ev[-1]/ev[0]:.1f}")

    # ---------- arms ----------
    def full(v):
        s = pd.Series(0.0, index=NAMES)
        s[v.index] = v.values
        return s

    def make_book(v):
        net, relw, Wg, to, _ = pinned_build(B, v)
        return {"net": net, "relw": relw, "to": to,
                "sr": sr_only(net), "ann": sr_ann_mdd(net)[1],
                "mdd": sr_ann_mdd(net)[2],
                "oos_sr": sr_only(net[net.index >= OOS_START]),
                "is_sr": sr_only(net[net.index < IS_END])}

    champ_book = {"net": net_champ, "to": to_c, "sr": s_c, "ann": a_c,
                  "mdd": m_c, "oos_sr": sr_only(net_champ[net_champ.index >= OOS_START]),
                  "is_sr": sr_only(net_champ[net_champ.index < IS_END])}

    wM_raw, Z, order, _, _ = hrp_weights(X)
    wM = proj(B, full(wM_raw))
    mass_M = float(0.5 * (wM - full(wM_raw)).abs().sum())
    say(f"[HRP]   linkage leaves order: {' '.join(have[i] for i in order)}")
    say(f"[HRP]   unprojected sum {float(wM_raw.sum()):.15f}; "
        f"PROJ moved {mass_M:.6f} (half-L1)")

    sig = X.std(ddof=1) * np.sqrt(252)
    wV_raw = (1.0 / sig) / (1.0 / sig).sum()
    wV = proj(B, full(wV_raw))
    wW = proj(B, full(pd.Series(1.0 / len(have), index=have)))

    rng = np.random.default_rng(RNG_SEED)
    draws = rng.dirichlet(np.ones(len(have)), size=N_DRAWS)

    bookM, bookV, bookW = make_book(wM), make_book(wV), make_book(wW)

    # D1 leakage: HRP on the FULL complete-case window
    Xf = df[have].dropna()
    wD1_raw, _, _, _, _ = hrp_weights(Xf)
    bookD1 = make_book(proj(B, full(wD1_raw)))
    say(f"[D1]    full complete-case panel rows={len(Xf)} "
        f"{Xf.index[0].date()}..{Xf.index[-1].date()}")

    # D2 diagnostic
    wD2_raw = sortino_fit(X)
    bookD2 = make_book(proj(B, full(wD2_raw)))

    say("[weights] M (projected): " + " ".join(
        f"{n}={wM[n]:.6f}" for n in NAMES))
    say("[weights] M (unproj)   : " + " ".join(
        f"{n}={wM_raw.get(n, 0.0):.6f}" for n in NAMES))
    say("[weights] V (projected): " + " ".join(
        f"{n}={wV[n]:.6f}" for n in NAMES))
    say("[weights] D2 (proj)    : " + " ".join(
        f"{n}={wD2_raw.get(n, 0.0):.6f}" for n in NAMES))

    # ---------- gates ----------
    gates = {}
    # G0 drawdown windows
    g0_detail = {}
    for tag, (t0, t1) in G0_WINDOWS.items():
        cm = float((1 + bookM["net"].loc[t0:t1]).prod() - 1)
        cc = float((1 + champ_book["net"].loc[t0:t1]).prod() - 1)
        g0_detail[tag] = {"M": cm, "champ": cc, "better": bool(cm > cc)}
    n_better = sum(v["better"] for v in g0_detail.values())
    gates["G0"] = {"pass": bool(n_better >= 1), "n_better": n_better,
                   "detail": g0_detail}

    # G1
    d_sr_oos = bookM["oos_sr"] - champ_book["oos_sr"]
    gates["G1"] = {"pass": bool(d_sr_oos >= 0.15), "value": d_sr_oos,
                   "threshold": 0.15}
    # G2
    sacrifice = champ_book["ann"] - bookM["ann"]
    gates["G2"] = {"pass": bool(sacrifice <= 0.005), "value": sacrifice,
                   "threshold": 0.005}
    # G3
    gates["G3"] = {"pass": bool(abs(bookM["mdd"]) <= abs(champ_book["mdd"]) + 0.01),
                   "value": bookM["mdd"], "champ": champ_book["mdd"],
                   "threshold": abs(champ_book["mdd"]) + 0.01}
    # G4 incremental cost
    inc_cost = (bookM["to"].mean() - champ_book["to"].mean()) * 252 * B.BPS / 1e4
    gates["G4"] = {"pass": bool(inc_cost <= 0.005), "value": inc_cost,
                   "threshold": 0.005}
    # G5 max rolling-252 incremental cost
    inc_daily = (bookM["to"] - champ_book["to"]) * B.BPS / 1e4
    roll = inc_daily.rolling(252).sum()
    gates["G5"] = {"pass": bool(float(roll.max()) <= 0.0075),
                   "value": float(roll.max()), "threshold": 0.0075}
    # G6 null
    null_srs = []
    for d in draws:
        wR = proj(B, full(pd.Series(d, index=have)))
        nb = make_book(wR)
        null_srs.append(nb["oos_sr"] - champ_book["oos_sr"])
    null_srs = np.array(null_srs)
    gates["G6"] = {"pass": bool(float(null_srs.max()) < 0.15),
                   "max": float(null_srs.max()), "mean": float(null_srs.mean()),
                   "p95": float(np.quantile(null_srs, 0.95)),
                   "n_ge_thresh": int((null_srs >= 0.15).sum()),
                   "threshold": 0.15}
    # G7 anti-degeneration
    d_sr_V = bookM["oos_sr"] - bookV["oos_sr"]
    gates["G7"] = {"pass": bool(d_sr_V >= 0.05), "value": d_sr_V,
                   "threshold": 0.05}

    # DEGENERATE rule
    dev_eq = float((wM[have] - 1.0 / len(have)).abs().max())
    degenerate = bool(dev_eq < 0.02)
    gates["DEGENERATE"] = {"degenerate": degenerate, "max_dev_from_ew": dev_eq,
                           "threshold": 0.02}

    # report-only extras
    null_rank = int((null_srs >= d_sr_oos).sum())
    roll_sr_M = bookM["net"].rolling(252).apply(
        lambda x: x.mean() / x.std(ddof=1) * np.sqrt(252), raw=True)
    per_year = {}
    for y, g in bookM["net"].groupby(bookM["net"].index.year):
        per_year[int(y)] = float((1 + g).prod() - 1)
    champ_per_year = {}
    for y, g in champ_book["net"].groupby(champ_book["net"].index.year):
        champ_per_year[int(y)] = float((1 + g).prod() - 1)
    brwt_share_M = float(wM[list(B.BRWT_BLOCK)].sum())
    brwt_share_c = float(oldw.reindex(NAMES).fillna(0)[list(B.BRWT_BLOCK)].sum())

    # ---------- print gate table ----------
    say("")
    say("GATE TABLE (sealed thresholds, fail-closed)")
    for g in ("G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"):
        say(f"  {g}: {'PASS' if gates[g]['pass'] else 'FAIL'}  {gates[g]}")
    say(f"  DEGENERATE: {degenerate}  max|w_M - 1/k| = {dev_eq:.6f}")
    say("")
    for tag, b in (("champ", champ_book), ("M", bookM), ("V", bookV),
                   ("W", bookW), ("D1", bookD1), ("D2", bookD2)):
        say(f"  {tag:5s} full SR {b['sr']:.6f} ann {b['ann']:.6f} "
            f"mdd {b['mdd']:.6f} | IS SR {b['is_sr']:.6f} "
            f"OOS SR {b['oos_sr']:.6f}")
    say(f"  report-only: M rolling-252 SR min {float(roll_sr_M.min()):.4f}; "
        f"null rank of M's OOS dSR {null_rank}/{N_DRAWS}; "
        f"brwt share M {brwt_share_M:.6f} vs champ {brwt_share_c:.6f}")

    # ---------- decision ----------
    all_pass = all(gates[g]["pass"] for g in ("G0", "G1", "G2", "G3", "G4",
                                              "G5", "G6", "G7"))
    if not gates["G6"]["pass"]:
        verdict = "INVALID_G6_NULL_NOT_DISCRIMINATING"
    elif degenerate:
        verdict = "NEGATIVE_DEGENERATE"
    elif all_pass:
        adoption = (bookM["mdd"] > PIN_MDD
                    and all(v >= 0 for v in per_year.values()))
        verdict = "POSITIVE" if adoption else "POSITIVE_NOT_ADOPTABLE"
    else:
        verdict = "NEGATIVE"
    say("")
    say(f"VERDICT: {verdict}  (all gates pass = {all_pass})")

    # ---------- pins post ----------
    post = {n: sha256_file(f"{ROOT}/{B.PATHS[n]}")[:16] for n in NAMES}
    if post != pre:
        say("PIN MISMATCH post — inputs changed during run: run INVALID")
        sys.exit(6)
    say("[pins] post-run sha16 unchanged for all 12 sleeves")

    res = {
        "seal_sha256": got,
        "run_sha256": sha256_file(os.path.abspath(__file__)),
        "g_identity": {"max_abs_diff": ident, "pass": True,
                       "champ_sr": s_c, "champ_ann": a_c, "champ_mdd": m_c},
        "panel": {"n_rows": len(X), "start": str(X.index[0].date()),
                  "end": str(X.index[-1].date()), "n_assets": len(have),
                  "have": have},
        "weights": {"M_projected": {n: float(wM[n]) for n in NAMES},
                    "M_unprojected": {n: float(wM_raw.get(n, 0.0)) for n in NAMES},
                    "V_projected": {n: float(wV[n]) for n in NAMES},
                    "W_projected": {n: float(wW[n]) for n in NAMES},
                    "D1_unprojected": {n: float(wD1_raw.get(n, 0.0)) for n in NAMES},
                    "D2_unprojected": {n: float(wD2_raw.get(n, 0.0)) for n in NAMES},
                    "proj_mass_moved_M": mass_M},
        "books": {tag: {"full_sr": b["sr"], "full_ann": b["ann"],
                        "full_mdd": b["mdd"], "is_sr": b["is_sr"],
                        "oos_sr": b["oos_sr"]}
                  for tag, b in (("champ", champ_book), ("M", bookM),
                                 ("V", bookV), ("W", bookW), ("D1", bookD1),
                                 ("D2", bookD2))},
        "gates": gates,
        "degenerate": degenerate,
        "null_rank_of_M": null_rank,
        "null_oos_dsr_dist": {"max": float(null_srs.max()),
                              "mean": float(null_srs.mean()),
                              "p05": float(np.quantile(null_srs, 0.05)),
                              "p95": float(np.quantile(null_srs, 0.95))},
        "per_year_M": per_year,
        "per_year_champ": champ_per_year,
        "brwt_share": {"M": brwt_share_M, "champ": brwt_share_c},
        "verdict": verdict,
    }
    with open(os.path.join(os.path.dirname(__file__), "arm_results.json"), "w") as f:
        json.dump(res, f, indent=2)
    with open(os.path.join(os.path.dirname(__file__), "run_stdout.txt"), "w") as f:
        f.write("\n".join(out_lines) + "\n")


if __name__ == "__main__":
    main()
