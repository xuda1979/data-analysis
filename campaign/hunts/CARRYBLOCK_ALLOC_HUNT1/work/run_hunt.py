"""CARRYBLOCK_ALLOC_HUNT1 — single frozen run (implements FINDINGS_PRECOMMIT.md exactly).

Seal: campaign/hunts/CARRYBLOCK_ALLOC_HUNT1/FINDINGS_PRECOMMIT.md
      sha256 da3b337118fa18ab0cd9e203f27f52e2f40a094865e5e5560f230694b7f2ff54

Frozen: 2026-11-26, BEFORE any HRP linkage on Xd, any projection, any arm book
or any gate statistic. This script refuses to run if the seal changed (fail
closed, seal S7).

Arms (seal S0/S4.4): M = HRP on the decorrelated block (PRIMARY, only gated
candidate); V = inverse-vol twin (G7); R = ERC (report-only); D1 = equal weight
(negative control); D2 = seeded Dirichlet point (negative control); D3 = HRP on
the full complete-case D panel (leakage diagnostic, report-only); N = 200
Dirichlet(1_5) draws on the D sub-simplex (G6 null).

Carry block (brwt10, brwt7, brwt5, C5ng, C5ngsum, diescrack) is assigned
BITWISE at committed relw in every arm (PROJ_B, seal S4.5); only the 0.2718
decorrelated mass is re-allocated.

Run: .venv/bin/python campaign/hunts/CARRYBLOCK_ALLOC_HUNT1/work/run_hunt.py
"""
import hashlib
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.optimize import minimize

ROOT = "/home/david/software/data-analysis"
BUILDER = f"{ROOT}/campaign/scripts/rawew13v2_build.py"
CHAMP_CSV = f"{ROOT}/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
WGT_CSV = f"{ROOT}/campaign/results/RAWEW13v2_IS_SR_weights.csv"

SEAL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "..", "FINDINGS_PRECOMMIT.md")
SEAL_SHA256 = "da3b337118fa18ab0cd9e203f27f52e2f40a094865e5e5560f230694b7f2ff54"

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

CARRY = ("brwt10", "brwt7", "brwt5", "C5ng", "C5ngsum", "diescrack")
DECORR = ("A5r2", "a6r7", "QAxasts", "carryv2", "dualmom")
PIN_M_C = 0.7282206723345901
PIN_M_D = 0.27177932766541013

IS_END = pd.Timestamp("2017-01-01")
OOS_START = pd.Timestamp("2017-01-02")
OOS_END = pd.Timestamp("2026-08-28")
PANEL_ROWS = 1819                      # seal S4.2, fail closed
CAP_BLOCK = 2.0 / 5.0                  # 0.4, in units of block mass (S4.5)
N_DRAWS = 200
RNG_SEED_NULL = 20261126               # binding null
RNG_SEED_D2 = 20261127                 # D2 control
SECONDARY_CONC = 20.0                  # Dirichlet(20*p_committed), report-only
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


# ---------------------------------------------------------------- HRP (seal 4.4.1)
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
    return w, Z, order


# ------------------------------------------------- ERC / Spinu form (seal 4.4.3)
def erc_weights(X):
    """Spinu convex form: min 0.5 w'Sig w - (1/k) sum ln w_i, w > 0."""
    cols = list(X.columns)
    k = len(cols)
    Sig = X.cov().values
    start = np.full(k, 1.0 / k)

    def obj(w):
        return 0.5 * w @ Sig @ w - np.log(w).sum() / k

    def grad(w):
        return Sig @ w - 1.0 / (k * w)

    res = minimize(obj, start, jac=grad, method="SLSQP",
                   bounds=[(1e-12, 1.0)] * k,
                   constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1.0,
                                 "jac": lambda w: np.ones_like(w)}],
                   options={"maxiter": 800, "ftol": 1e-12})
    if not res.success:
        raise RuntimeError(f"ERC SLSQP failed: {res.message} — fail closed")
    w = np.clip(res.x, 0.0, None)
    u = w / w.sum()
    return pd.Series(u, index=cols)


# ---------------------------------------------------- PROJ_B (seal 4.5)
def proj_b(u_raw, committed):
    """Carry-anchoring projection. Carry block assigned bitwise; D re-allocated."""
    u = pd.Series(u_raw, index=DECORR).astype(float)
    u = u.clip(lower=0.0)                                   # step 1
    s = float(u.sum())
    if not (s > 0.0):
        raise RuntimeError("PROJ_B: sum(u) <= 0 — fail closed")   # step 2
    u = u / s
    c = CAP_BLOCK                                           # step 3 water-fill
    for _ in range(200):
        over = u[u > c + 1e-12]
        if over.empty:
            break
        excess = float((over - c).sum())
        u[over.index] = c
        recv = u[u < c - 1e-12]
        if recv.empty or float(recv.sum()) <= 0.0:
            raise RuntimeError("PROJ_B: no feasible receiver — fail closed")
        u[recv.index] = recv + excess * recv / float(recv.sum())
    else:
        raise RuntimeError("PROJ_B: water-fill did not converge")
    M_D = float(committed[list(DECORR)].sum())
    w = pd.Series(0.0, index=list(committed.index))
    for n in CARRY:
        w[n] = float(committed[n])                          # step 4, bitwise
    for n in DECORR:
        w[n] = M_D * float(u[n])
    w["CFX4"] = 0.0
    # step 5 asserts (fail closed, never silently repaired)
    assert abs(float(w.sum()) - 1.0) < 1e-12, "PROJ_B: sum"
    assert float((w[list(CARRY)].values
                  - committed[list(CARRY)].values).__abs__().max()) == 0.0, \
        "PROJ_B: carry block moved (must be bitwise identical)"
    assert abs(float(w[list(DECORR)].sum()) - M_D) < 1e-12, "PROJ_B: D mass"
    assert float(u.max()) <= CAP_BLOCK + 1e-9, "PROJ_B: block cap"
    assert float(w["CFX4"]) == 0.0, "PROJ_B: CFX4"
    moved = float(0.5 * (u - pd.Series(u_raw, index=DECORR).astype(float)
                         .clip(lower=0.0)).abs().sum())
    return w, u, moved


def main():
    out_lines = []

    def say(s):
        print(s)
        out_lines.append(s)

    # ---------- seal integrity (fail closed) ----------
    got = sha256_file(os.path.abspath(SEAL))
    if got != SEAL_SHA256:
        say(f"SEAL MISMATCH: {got} != {SEAL_SHA256} — REFUSING TO RUN "
            "(fail closed)")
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
    committed = oldw.reindex(NAMES).fillna(0.0).astype(float)

    M_C = float(committed[list(CARRY)].sum())
    M_D = float(committed[list(DECORR)].sum())
    say(f"[block] M_C={M_C:.17f} M_D={M_D:.17f} brwt-only="
        f"{float(committed[list(B.BRWT_BLOCK)].sum()):.17f}")
    if abs(M_C - PIN_M_C) > 1e-15 or abs(M_D - PIN_M_D) > 1e-15:
        say("[block] DEVIATION from sealed block masses — run INVALID")
        sys.exit(3)

    # ---------- G-1 identity FIRST (fail closed) ----------
    net_champ, relw_c, Wg_c, to_c, df = pinned_build(B, committed)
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

    # ---------- frozen fitting panel (seal S4.2) ----------
    isr = df[df.index < IS_END]
    Xd = isr[list(DECORR)].dropna()
    say(f"[panel] Xd rows={len(Xd)} {Xd.index[0].date()}..{Xd.index[-1].date()} "
        f"n/p={len(Xd)/len(DECORR):.0f}")
    if len(Xd) != PANEL_ROWS:
        say(f"[panel] DEVIATION from sealed {PANEL_ROWS} rows — run INVALID "
            "(fail closed)")
        sys.exit(5)

    # ---------- panel characterization (report-only, seal S4.3) ----------
    Corr = Xd.corr()
    iu = np.triu_indices(len(DECORR), 1)
    off = Corr.values[iu]
    Sig_ann = Xd.cov() * 252
    ev = np.linalg.eigvalsh(Sig_ann.values)
    vols = {n: float(Xd[n].std(ddof=1) * np.sqrt(252)) for n in DECORR}
    cond = float(ev[-1] / ev[0])
    say(f"[char]  mean off-diag |corr| {np.abs(off).mean():.17f}; "
        f"cond {cond:.15f}")
    say("[char]  corr A5r2/dualmom "
        f"{Corr.loc['A5r2','dualmom']:.6f} A5r2/a6r7 {Corr.loc['A5r2','a6r7']:.6f}"
        f" a6r7/dualmom {Corr.loc['a6r7','dualmom']:.6f}")
    say("[char]  ann vols " + " ".join(f"{n}={vols[n]:.6f}" for n in DECORR))

    # ---------- arms ----------
    def make_book(v):
        net, relw, Wg, to, _ = pinned_build(B, v)
        s, a, m = sr_ann_mdd(net)
        return {"net": net, "relw": relw, "to": to, "sr": s, "ann": a, "mdd": m,
                "oos_sr": sr_only(net[net.index >= OOS_START]),
                "is_sr": sr_only(net[net.index < IS_END])}

    champ_book = {"net": net_champ, "to": to_c, "sr": s_c, "ann": a_c,
                  "mdd": m_c,
                  "oos_sr": sr_only(net_champ[net_champ.index >= OOS_START]),
                  "is_sr": sr_only(net_champ[net_champ.index < IS_END])}

    # M — HRP on Xd (primary, only gated candidate)
    wM_raw, Z, order = hrp_weights(Xd)
    wM, uM, moved_M = proj_b(wM_raw, committed)
    say("[HRP]   linkage leaves order: "
        + " ".join(list(Xd.columns)[int(i)] for i in order))
    say(f"[HRP]   unprojected sum {float(wM_raw.sum()):.15f}; "
        f"cap moved {moved_M:.6f} (half-L1 on D)")

    # V — inverse-vol twin (G7)
    wV_raw = (1.0 / Xd.std(ddof=1))
    wV_raw = wV_raw / wV_raw.sum()
    wV, uV, moved_V = proj_b(wV_raw, committed)

    # R — ERC (report-only)
    wR_raw = erc_weights(Xd)
    wR, uR, moved_R = proj_b(wR_raw, committed)

    # D1 — equal weight (negative control)
    wD1_raw = pd.Series(1.0 / len(DECORR), index=list(DECORR))
    wD1, uD1, moved_D1 = proj_b(wD1_raw, committed)

    # D2 — one seeded random point (negative control)
    d2_draw = np.random.default_rng(RNG_SEED_D2).dirichlet(
        np.ones(len(DECORR)), size=1)[0]
    wD2_raw = pd.Series(d2_draw, index=list(DECORR))
    wD2, uD2, moved_D2 = proj_b(wD2_raw, committed)

    # D3 — HRP on the FULL complete-case D panel (leakage diagnostic)
    Xf = df[list(DECORR)].dropna()
    wD3_raw, _, orderD3 = hrp_weights(Xf)
    wD3, uD3, moved_D3 = proj_b(wD3_raw, committed)
    say(f"[D3]    full D panel rows={len(Xf)} "
        f"{Xf.index[0].date()}..{Xf.index[-1].date()} leaves "
        + " ".join(list(Xf.columns)[int(i)] for i in orderD3))

    bookM = make_book(wM)
    bookV = make_book(wV)
    bookR = make_book(wR)
    bookD1 = make_book(wD1)
    bookD2 = make_book(wD2)
    bookD3 = make_book(wD3)

    say("[weights] M (projected): " + " ".join(
        f"{n}={wM[n]:.9f}" for n in NAMES))
    say("[weights] M u_raw(D)   : " + " ".join(
        f"{n}={float(wM_raw[n]):.9f}" for n in DECORR))
    say("[weights] M u(D)       : " + " ".join(
        f"{n}={float(uM[n]):.9f}" for n in DECORR))

    # ---------- structural invariants I1-I3 (seal S4.8) ----------
    inv = {}
    for tag, w in (("M", wM), ("V", wV), ("R", wR), ("D1", wD1),
                   ("D2", wD2), ("D3", wD3)):
        carry_sum = float(w[list(CARRY)].sum())
        carry_dev = float((w[list(CARRY)].values
                           - committed[list(CARRY)].values).__abs__().max())
        inv[tag] = {"I1_carry_sum": carry_sum,
                    "I1_carry_bitwise_dev": carry_dev,
                    "I2_cfx4": float(w["CFX4"]),
                    "I3_sum": float(w.sum())}
    inv["champ_committed"] = {"I1_carry_sum": M_C,
                              "I1_carry_bitwise_dev": 0.0,
                              "I2_cfx4": float(committed["CFX4"]),
                              "I3_sum": float(committed.sum())}
    inv_ok = all(abs(v["I1_carry_sum"] - M_C) <= 1e-15
                 and v["I1_carry_bitwise_dev"] == 0.0
                 and v["I2_cfx4"] == 0.0
                 and abs(v["I3_sum"] - 1.0) < 1e-12 for v in inv.values())
    say(f"[I1-I3] carry mass {M_C:.17f} held bitwise in all arms: {inv_ok}")
    if not inv_ok:
        say("[I1-I3] BREACH — run INVALID (fail closed)")
        sys.exit(7)

    # ---------- binding G6 null (seal S4.4.7) ----------
    rng = np.random.default_rng(RNG_SEED_NULL)
    draws = rng.dirichlet(np.ones(len(DECORR)), size=N_DRAWS)
    null_dsr = []
    null_carry_dev = 0.0
    for d in draws:
        wN, _, _ = proj_b(pd.Series(d, index=list(DECORR)), committed)
        null_carry_dev = max(null_carry_dev,
                             float((wN[list(CARRY)].values
                                    - committed[list(CARRY)].values)
                                   .__abs__().max()))
        nb = make_book(wN)
        null_dsr.append(nb["oos_sr"] - champ_book["oos_sr"])
    null_dsr = np.array(null_dsr)
    say(f"[null]  {N_DRAWS} binding draws: max OOS dSR {null_dsr.max():.6f}; "
        f"mean {null_dsr.mean():.6f}; carry bitwise dev {null_carry_dev}")

    # secondary report-only null (Dirichlet(20*p_committed)) — never binding
    p_comm = committed[list(DECORR)].values / M_D
    rng2 = np.random.default_rng(RNG_SEED_NULL)
    draws2 = rng2.dirichlet(SECONDARY_CONC * p_comm, size=N_DRAWS)
    null2_dsr = []
    for d in draws2:
        wN, _, _ = proj_b(pd.Series(d, index=list(DECORR)), committed)
        null2_dsr.append(make_book(wN)["oos_sr"] - champ_book["oos_sr"])
    null2_dsr = np.array(null2_dsr)

    # ---------- gates (seal S5) ----------
    gates = {}
    g0_detail = {}
    for tag, (t0, t1) in G0_WINDOWS.items():
        cm = float((1 + bookM["net"].loc[t0:t1]).prod() - 1)
        cc = float((1 + champ_book["net"].loc[t0:t1]).prod() - 1)
        g0_detail[tag] = {"M": cm, "champ": cc, "better": bool(cm > cc)}
    n_better = sum(v["better"] for v in g0_detail.values())
    gates["G0"] = {"pass": bool(n_better >= 1), "n_better": n_better,
                   "detail": g0_detail}

    d_sr_oos = bookM["oos_sr"] - champ_book["oos_sr"]
    gates["G1"] = {"pass": bool(d_sr_oos >= 0.15), "value": d_sr_oos,
                   "threshold": 0.15}

    sacrifice = champ_book["ann"] - bookM["ann"]
    gates["G2"] = {"pass": bool(sacrifice <= 0.005), "value": sacrifice,
                   "threshold": 0.005}

    gates["G3"] = {"pass": bool(abs(bookM["mdd"]) <= abs(champ_book["mdd"]) + 0.01),
                   "value": bookM["mdd"], "champ": champ_book["mdd"],
                   "threshold": abs(champ_book["mdd"]) + 0.01}

    inc_cost = (bookM["to"].mean() - champ_book["to"].mean()) * 252 * B.BPS / 1e4
    gates["G4"] = {"pass": bool(inc_cost <= 0.005), "value": inc_cost,
                   "threshold": 0.005}

    inc_daily = (bookM["to"] - champ_book["to"]) * B.BPS / 1e4
    roll = inc_daily.rolling(252).sum()
    gates["G5"] = {"pass": bool(float(roll.max()) <= 0.0075),
                   "value": float(roll.max()), "threshold": 0.0075}

    gates["G6"] = {"pass": bool(float(null_dsr.max()) < 0.15),
                   "max": float(null_dsr.max()), "mean": float(null_dsr.mean()),
                   "p95": float(np.quantile(null_dsr, 0.95)),
                   "n_ge_thresh": int((null_dsr >= 0.15).sum()),
                   "threshold": 0.15,
                   "secondary_report_only": {
                       "max": float(null2_dsr.max()),
                       "mean": float(null2_dsr.mean()),
                       "p95": float(np.quantile(null2_dsr, 0.95))}}

    d_sr_V = bookM["oos_sr"] - bookV["oos_sr"]
    gates["G7"] = {"pass": bool(d_sr_V >= 0.05), "value": d_sr_V,
                   "threshold": 0.05}

    # degenerate rule (seal S5, block-local)
    dev_eq = float((pd.Series(uM, index=list(DECORR))
                    - 1.0 / len(DECORR)).abs().max())
    degenerate = bool(dev_eq < 0.02)

    # ---------- report-only extras ----------
    null_rank = int((null_dsr >= d_sr_oos).sum())
    roll_sr_M = bookM["net"].rolling(252).apply(
        lambda x: x.mean() / x.std(ddof=1) * np.sqrt(252), raw=True)
    per_year = {int(y): float((1 + g).prod() - 1)
                for y, g in bookM["net"].groupby(bookM["net"].index.year)}
    champ_per_year = {int(y): float((1 + g).prod() - 1)
                      for y, g in champ_book["net"].groupby(champ_book["net"].index.year)}
    brwt_share_M = float(wM[list(B.BRWT_BLOCK)].sum())
    brwt_share_c = float(committed[list(B.BRWT_BLOCK)].sum())

    # carry-block realized share over time (book of M)
    navM = (1 + df.fillna(0)).cumprod().shift(1).fillna(1.0)
    d2M = navM.div(navM.mean(axis=1), axis=0).mul(wM, axis=1)
    d2M = d2M.div(d2M.sum(axis=1), axis=0) * len(B.NAMES)
    carry_share_ts = d2M[list(CARRY)].sum(axis=1) / d2M.sum(axis=1)
    carry_share_stats = {"min": float(carry_share_ts.min()),
                         "max": float(carry_share_ts.max()),
                         "mean": float(carry_share_ts.mean())}

    say("")
    say("GATE TABLE (sealed thresholds, fail-closed)")
    for g in ("G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"):
        say(f"  {g}: {'PASS' if gates[g]['pass'] else 'FAIL'}  {gates[g]}")
    say(f"  DEGENERATE: {degenerate}  max|u_M - 1/5| = {dev_eq:.6f}")
    say("")
    for tag, b in (("champ", champ_book), ("M", bookM), ("V", bookV),
                   ("R", bookR), ("D1", bookD1), ("D2", bookD2),
                   ("D3", bookD3)):
        say(f"  {tag:5s} full SR {b['sr']:.6f} ann {b['ann']:.6f} "
            f"mdd {b['mdd']:.6f} | IS SR {b['is_sr']:.6f} "
            f"OOS SR {b['oos_sr']:.6f}")
    say(f"  report-only: M rolling-252 SR min {float(roll_sr_M.min()):.4f}; "
        f"null rank of M's OOS dSR {null_rank}/{N_DRAWS}; "
        f"brwt share M {brwt_share_M:.6f} vs champ {brwt_share_c:.6f}; "
        f"carry realized share {carry_share_stats}")

    # ---------- decision (seal S5) ----------
    gate_order = ("G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7")
    all_pass = all(gates[g]["pass"] for g in gate_order)
    if not gates["G2"]["pass"]:
        verdict = "INVALID_ANCHOR_LEAK"
    elif not gates["G6"]["pass"]:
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
        "block": {"M_C": M_C, "M_D": M_D,
                  "brwt_only": float(committed[list(B.BRWT_BLOCK)].sum())},
        "panel": {"n_rows": len(Xd), "start": str(Xd.index[0].date()),
                  "end": str(Xd.index[-1].date()), "n_assets": len(DECORR),
                  "cols": list(DECORR),
                  "mean_offdiag_abs_corr": float(np.abs(off).mean()),
                  "cov_cond_ann": cond, "ann_vols": vols},
        "weights": {
            "M_projected": {n: float(wM[n]) for n in NAMES},
            "M_u_raw": {n: float(wM_raw[n]) for n in DECORR},
            "M_u": {n: float(uM[n]) for n in DECORR},
            "V_u_raw": {n: float(wV_raw[n]) for n in DECORR},
            "R_u_raw": {n: float(wR_raw[n]) for n in DECORR},
            "D1_u_raw": {n: float(wD1_raw[n]) for n in DECORR},
            "D2_u_raw": {n: float(wD2_raw[n]) for n in DECORR},
            "D3_u_raw": {n: float(wD3_raw[n]) for n in DECORR},
            "proj_mass_moved": {"M": moved_M, "V": moved_V, "R": moved_R,
                                "D1": moved_D1, "D2": moved_D2, "D3": moved_D3},
        },
        "invariants": inv,
        "books": {tag: {"full_sr": b["sr"], "full_ann": b["ann"],
                        "full_mdd": b["mdd"], "is_sr": b["is_sr"],
                        "oos_sr": b["oos_sr"]}
                  for tag, b in (("champ", champ_book), ("M", bookM),
                                 ("V", bookV), ("R", bookR), ("D1", bookD1),
                                 ("D2", bookD2), ("D3", bookD3))},
        "gates": gates,
        "degenerate": degenerate,
        "degenerate_dev_from_ew": dev_eq,
        "null_rank_of_M": null_rank,
        "null_binding_oos_dsr_dist": {
            "max": float(null_dsr.max()), "mean": float(null_dsr.mean()),
            "p05": float(np.quantile(null_dsr, 0.05)),
            "p95": float(np.quantile(null_dsr, 0.95))},
        "null_secondary_oos_dsr_dist": {
            "max": float(null2_dsr.max()), "mean": float(null2_dsr.mean()),
            "p05": float(np.quantile(null2_dsr, 0.05)),
            "p95": float(np.quantile(null2_dsr, 0.95))},
        "null_carry_bitwise_dev_max": null_carry_dev,
        "per_year_M": per_year,
        "per_year_champ": champ_per_year,
        "brwt_share": {"M": brwt_share_M, "champ": brwt_share_c},
        "carry_realized_share_M": carry_share_stats,
        "turnover": {"M_mean": float(bookM["to"].mean()),
                     "champ_mean": float(champ_book["to"].mean())},
        "verdict": verdict,
    }
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "arm_results.json"), "w") as f:
        json.dump(res, f, indent=2)
    with open(os.path.join(here, "panel_check.json"), "w") as f:
        json.dump({"panel": res["panel"], "block": res["block"],
                   "champ_csv_sha16": champ_sha, "weights_csv_sha16": wgt_sha,
                   "sleeve_sha16": pre}, f, indent=2)
    with open(os.path.join(here, "run_stdout.txt"), "w") as f:
        f.write("\n".join(out_lines) + "\n")


if __name__ == "__main__":
    main()
