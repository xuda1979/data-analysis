"""REBALANCE_RULE_HUNT1 frozen measurement run (single run, sealed spec).

Implements FINDINGS_PRECOMMIT.md §4 EXACTLY (seal 2026-11-27, commit ce58d96).
In-book rebalance-tilt family: the champion's NAV-drift mixer is a power tilt
        w_i(t) ∝ relw_i · x_{i,t}^p ,   x_{i,t} = nav_i / mean_j nav_j  (>0)
p = 1.00 is the champion exactly; p = 0 is constant-mix; p < 0 is anti-drift.

No hyperparameter may change post-seal: P_GRID as sealed, IS constraint
(ann >= 20 %, MDD >= -6 %, 0 negative IS years), N seed 20261127, identity
threshold 1e-12 (fail-closed), IS < 2017-01-01, window 2008-03-31..2026-08-28,
C5ngsum <= 2026-08-24, CFX4 relw 0.

Order of operations (§6): pin verification (exit 1) -> seal hash check
(exit 2) -> G-1 identity FIRST (exit 1, before any arm is built) -> arms
M1/M2/P/N/V -> gates G0-G7 -> work/arm_results.json + work/run_stdout.txt.

Run: .venv/bin/python campaign/hunts/REBALANCE_RULE_HUNT1/work/run_hunt.py
"""
import hashlib
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.environ.get("WTROOT") or "/home/david/software/data-analysis"
BUILDER = f"{ROOT}/campaign/scripts/rawew13v2_build.py"
CHAMP_CSV = f"{ROOT}/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
WGT_CSV = f"{ROOT}/campaign/results/RAWEW13v2_IS_SR_weights.csv"
OUT_JSON = f"{ROOT}/campaign/hunts/REBALANCE_RULE_HUNT1/work/arm_results.json"
OUT_STDOUT = f"{ROOT}/campaign/hunts/REBALANCE_RULE_HUNT1/work/run_stdout.txt"
SEAL_MD = f"{ROOT}/campaign/hunts/REBALANCE_RULE_HUNT1/FINDINGS_PRECOMMIT.md"
SEAL_SHA256 = ("bf99454617b604f3164fd4b0428a2606c10e9d7500a36304"
               "5fc4b77643c90070")

# ---- sealed constants (FINDINGS_PRECOMMIT §3/§4/§7; frozen at seal) ----
P_GRID = [0.00, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50, 2.00, -0.50, -1.00]
IS_ANN_MIN = 0.20            # §4.2 IS ann floor
IS_MDD_MIN = -0.06           # §4.2 IS MDD floor
N_SEED = 20261127            # §4.2 arm N seed
IDENTITY_TOL = 1e-12         # §4.3 G-1 fail-closed threshold
WIN_START = "2008-03-31"
IS_END = pd.Timestamp("2017-01-01")

# §4.3 G0 drawdown windows
DD_WINDOWS = {
    "E1": ("2023-12-28", "2024-01-11"),
    "E2": ("2018-06-20", "2018-06-25"),
    "E3": ("2026-03-10", "2026-03-17"),
}

# §2 run-time sha16 pins (first 16 hex of sha256)
SHA16 = {
    "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv":
        "a8ed233bd0f6fd5d",
    "campaign/results/RAWEW13v2_IS_SR_weights.csv":
        "2b0f5fbc43113149",
    "campaign/agents/chief/coord/CAMP_COST/sleeves/brwt10_2000__costfix.csv":
        "b0a0bd99338e2bb4",
    "campaign/agents/chief/coord/CAMP_COST/sleeves/brwt7__costfix.csv":
        "680c5468856361c8",
    "campaign/agents/chief/coord/CAMP_COST/sleeves/brwt5__costfix.csv":
        "ca5151f346524469",
    "campaign/agents/E1_20yspan/sleeves/E1_C5ng_weekday_prem.csv":
        "3d2b80691ef7a448",
    "campaign/agents/E1_20yspan/sleeves/E1_C5ng_summer_weekday.csv":
        "0f572f6f8fea2c0d",
    "campaign/agents/A5_vol_cond/sleeves/A5_r2_contango_rateshock__vt024.csv":
        "7ec85336e7f7d00f",
    "campaign/agents/E1_20yspan/sleeves/E1_a6r7_bond2y_trend_1990.csv":
        "e281e8c4cc5682fb",
    "campaign/agents/E1_20yspan/sleeves/E1_QAxasts_tsmom189__vt015.csv":
        "c40d008ddbf7c579",
    "campaign/agents/E1_20yspan/sleeves/E1_carryv2_GLD_2006.csv":
        "03f4d0e099da9759",
    "campaign/agents/A3_xs_quality/sleeves/QA_dualmom_band121.csv":
        "7462a8dfa391b18f",
    "campaign/agents/loop_team/HUNT_BASIS2/sleeves/diescrack_L40Z20_net.csv":
        "1b07ad09049b0b11",
    "campaign/agents/loop_team/HUNT_CARRYFX/sleeves/CFX4_DTF21_63_raw_daily.csv":
        "0e448b301fba08c7",
}


def sha256_16(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def verify_pins():
    """§2: pins 'verified at run time'. Fail-closed before anything loads."""
    bad = []
    for rel, pin in SHA16.items():
        got = sha256_16(f"{ROOT}/{rel}")
        if got != pin:
            bad.append(f"{rel}: got {got} pin {pin}")
    return bad


def load_builder():
    os.environ.setdefault("WTROOT", ROOT)
    spec = importlib.util.spec_from_file_location("rawew13v2_build", BUILDER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rawew13v2_build"] = mod
    spec.loader.exec_module(mod)
    mod.ROOT = ROOT  # the ONLY patch (canonical builder root -> this machine)
    return mod


def build_frame(B):
    """§3: 12 sleeves via canonical builder PATHS; C5ngsum truncated
    <= 2026-08-24 (ITER61 sealed vintage); dropna per sleeve; window."""
    parts = {}
    for n in B.NAMES:
        s = B.load(B.PATHS[n])
        if n == "C5ngsum":
            s = s[s.index <= B.C5NGSUM_TRUNC]
        parts[n] = s.dropna()
    df = pd.DataFrame(parts)
    df = df[df.index >= WIN_START]
    df = df[df.index <= B.VINTAGE_END]
    return df[B.NAMES]


def drift_x(df):
    """§1: T+1-causal relative NAV, x_i = nav_i / mean_j nav_j (>0 always)."""
    nav = (1 + df.fillna(0)).cumprod().shift(1).fillna(1.0)
    return nav.div(nav.mean(axis=1), axis=0)


def book_from_mult(B, df, relw, mult):
    """§3 book mechanics: d2 = mult * relw, row-normalise to sum K,
    Wg = d2*(gear/K), port, to (FULL |dW|), net (cost only; gear=1 =>
    margin term 0). `mult` is the drift term (x for champion, x**p for tilt)."""
    d2 = mult.mul(relw, axis=1)
    d2 = d2.div(d2.sum(axis=1), axis=0) * len(B.NAMES)
    Wg = d2 * (B.GEAR / len(B.NAMES))
    port = (df.fillna(0).values * Wg.values).sum(axis=1)
    to = (Wg.diff().abs().sum(axis=1)).fillna(0.0)
    net = (pd.Series(port, index=df.index)
           - to * B.BPS / 1e4
           - np.maximum(B.GEAR - 1, 0) * B.RATE / 252)
    return net, Wg, to


def sr_ann_mdd(r):
    """KW-sealed metric conventions (KW_TERMPREMIA_HUNT1 precommit S3)."""
    sr = r.mean() / r.std(ddof=1) * np.sqrt(252)
    ann = np.exp(252 * np.log1p(r).mean()) - 1
    nav = (1 + r).cumprod()
    mdd = (nav / nav.cummax() - 1).min()
    return float(sr), float(ann), float(mdd)


def neg_years(r):
    """§4.2: count of calendar years with (1+r).prod()-1 < 0."""
    yr = (1.0 + r).groupby(r.index.year).prod() - 1.0
    return int((yr < 0).sum())


def arm_stats(net, to, is_mask, oos_mask):
    fsr, fann, fmdd = sr_ann_mdd(net)
    osr, oann, omdd = sr_ann_mdd(net[oos_mask])
    isr, iann, imdd = sr_ann_mdd(net[is_mask])
    return {"full": {"sr": fsr, "ann": fann, "mdd": fmdd},
            "oos": {"sr": osr, "ann": oann, "mdd": omdd},
            "is": {"sr": isr, "ann": iann, "mdd": imdd},
            "is_neg_years": neg_years(net[is_mask]),
            "to_bp_yr": float(to.mean() * 252 * 6.4)}


def main():
    # ---- §2 run-time pin verification (fail-closed before anything loads) --
    bad = verify_pins()
    if bad:
        for m in bad:
            print("PIN MISMATCH:", m)
        print("VERDICT: RED — run-time pin verification failed; nothing "
              "measured.")
        sys.exit(1)
    print(f"pins: {len(SHA16)}/{len(SHA16)} GREEN (run-time sha16 verification)")

    # ---- §6 seal immutability: assert the pre-registration sha256 ----
    seal_sha = hashlib.sha256(open(SEAL_MD, "rb").read()).hexdigest()
    print(f"seal sha256 = {seal_sha}")
    if seal_sha != SEAL_SHA256:
        print("SEAL DRIFT: FINDINGS_PRECOMMIT.md does not match the sealed "
              "hash; refusing to measure (exit 2).")
        sys.exit(2)
    print("seal sha256 MATCH — measuring against the sealed spec")

    self_sha = sha256_16(__file__)
    print(f"run_hunt.py sha256[:16] = {self_sha} (recorded at execution, §7)")

    B = load_builder()
    champ = pd.read_csv(CHAMP_CSV, index_col=0, parse_dates=True).iloc[:, 0]
    oldw = pd.read_csv(WGT_CSV, index_col=0).iloc[:, 0]
    oldw.index = oldw.index.astype(str)

    df = build_frame(B)
    relw = oldw.reindex(B.NAMES).fillna(0.0)
    x = drift_x(df)

    # ---- §4.3 G-1 identity FIRST (p=1 book vs champion CSV; fail-closed) --
    net_id, Wg_id, to_id = book_from_mult(B, df, relw, x)
    jj = pd.concat([champ.rename("old"), net_id.rename("new")],
                   axis=1, join="inner").dropna()
    g1_diff = float((jj["old"] - jj["new"]).abs().max())
    print(f"G-1 identity: max|p=1 book - champion CSV| = {g1_diff:.3e} "
          f"(threshold {IDENTITY_TOL:.0e}) -> "
          f"{'GREEN' if g1_diff < IDENTITY_TOL else 'RED'}")
    if g1_diff >= IDENTITY_TOL:
        print("VERDICT: INVALID — G-1 identity failed before any arm was "
              "built; no measurement recorded (fail-closed, §4.3).")
        sys.exit(1)

    grid = df.index
    is_mask = np.asarray(grid < IS_END)
    oos_mask = ~is_mask
    print(f"grid: {len(grid)} rows {grid[0].date()}..{grid[-1].date()} | "
          f"IS {int(is_mask.sum())} | OOS {int(oos_mask.sum())}")
    print(f"live sleeves: {int((relw > 0).sum())}/{len(B.NAMES)} "
          "(CFX4 relw pinned 0)")

    champ_stats = arm_stats(net_id, to_id, is_mask, oos_mask)
    print(f"champion : full SR {champ_stats['full']['sr']:.6f} "
          f"CAGR {champ_stats['full']['ann']*100:.4f}% "
          f"MDD {champ_stats['full']['mdd']*100:.4f}% | "
          f"IS SR {champ_stats['is']['sr']:.6f} "
          f"ann {champ_stats['is']['ann']*100:.4f}% "
          f"MDD {champ_stats['is']['mdd']*100:.4f}% "
          f"negyr {champ_stats['is_neg_years']}")

    # ---- §4.1 full P_GRID table (report-only) ----
    p_stats, p_net, p_to, p_Wg, p_mult = {}, {}, {}, {}, {}
    for p in P_GRID:
        mult = x if p == 1.0 else x.pow(p)
        net, Wg, to = book_from_mult(B, df, relw, mult)
        p_mult[p] = mult
        p_net[p] = net
        p_to[p] = to
        p_Wg[p] = Wg
        st = arm_stats(net, to, is_mask, oos_mask)
        st["is_feasible"] = bool(
            st["is"]["ann"] >= IS_ANN_MIN
            and st["is"]["mdd"] >= IS_MDD_MIN
            and st["is_neg_years"] == 0)
        p_stats[p] = st

    # ---- §4.2 M1 / M2 selection (pre-committed, IS-only => leak-free) ----
    def select(exclude=()):
        best = None
        for p in P_GRID:
            if p in exclude or not p_stats[p]["is_feasible"]:
                continue
            if best is None or p_stats[p]["is"]["sr"] > p_stats[best]["is"]["sr"]:
                best = p
        return best

    p_M1 = select()
    p_M2 = select(exclude=(1.00,))
    print(f"M1 selected p = {p_M1} (max IS SR s.t. IS ann>={IS_ANN_MIN*100:.0f}%,"
          f" IS MDD>={IS_MDD_MIN*100:.0f}%, 0 neg yrs)")
    print(f"M2 selected p = {p_M2} (same rule, p != 1.00)")

    # ---- §4.2 controls P (time-reversed drift) and N (iid cross shuffle) --
    def build_P(p):
        if p is None:
            return None
        xp = x.pow(p) if p != 1.0 else x
        return pd.DataFrame(xp.to_numpy()[::-1], index=xp.index,
                            columns=xp.columns)

    def build_N(p, rng):
        if p is None:
            return None
        xp = x.pow(p) if p != 1.0 else x
        arr = xp.to_numpy()
        idx = np.argsort(rng.random(arr.shape), axis=1)  # uniform per-row perm
        out = np.take_along_axis(arr, idx, axis=1)
        return pd.DataFrame(out, index=xp.index, columns=xp.columns)

    rng = np.random.default_rng(N_SEED)
    mult_P = build_P(p_M1)
    mult_N = build_N(p_M1, rng)
    mult_V = x.pow(0.0)  # §4.2 V = constant-mix p=0.00 book

    net_V, Wg_V, to_V = book_from_mult(B, df, relw, mult_V)
    stats_V = arm_stats(net_V, to_V, is_mask, oos_mask)
    if p_M1 is not None:
        net_P, Wg_P, to_P = book_from_mult(B, df, relw, mult_P)
        net_N, Wg_N, to_N = book_from_mult(B, df, relw, mult_N)
        stats_P = arm_stats(net_P, to_P, is_mask, oos_mask)
        stats_N = arm_stats(net_N, to_N, is_mask, oos_mask)
    else:
        net_P = net_N = to_P = to_N = None
        stats_P = stats_N = None
    print(f"arms built: M1 (p={p_M1}), M2 (p={p_M2}), P (time-reversed @p_M1), "
          f"N (iid cross-shuffle seed {N_SEED} @p_M1), V (constant-mix p=0)")

    # ---- §4.3 gates (evaluated for a given treatment book) ----
    def evaluate(net_T, to_T, tag):
        if net_T is None:
            return {"gate_pass": None, "note": "no eligible p (IS-infeasible)"}
        st = arm_stats(net_T, to_T, is_mask, oos_mask)
        oos_dsr_T = st["oos"]["sr"] - champ_stats["oos"]["sr"]
        oos_dsr_P = (stats_P["oos"]["sr"] - champ_stats["oos"]["sr"]
                     if stats_P else float("nan"))
        oos_dsr_N = (stats_N["oos"]["sr"] - champ_stats["oos"]["sr"]
                     if stats_N else float("nan"))
        oos_dsr_V = stats_V["oos"]["sr"] - champ_stats["oos"]["sr"]
        g0 = {"windows": {}, "n_better": 0}
        for k, (a, bnd) in DD_WINDOWS.items():
            wm = (grid >= pd.Timestamp(a)) & (grid <= pd.Timestamp(bnd))
            tc = float(net_T[wm].sum())
            cc = float(net_id[wm].sum())
            g0["windows"][k] = {"start": a, "end": bnd, "T_cum": tc,
                                "champ_cum": cc, "T_better": bool(tc > cc)}
            g0["n_better"] += int(tc > cc)
        g0["pass"] = g0["n_better"] >= 1
        g1 = {"oos_dSR_T": float(oos_dsr_T),
              "pass": bool(oos_dsr_T >= 0.15)}
        g2_val = champ_stats["full"]["ann"] - st["full"]["ann"]
        g2 = {"cagr_sacrifice_pp": float(g2_val * 100.0),
              "pass": bool(g2_val <= 0.005)}
        g3 = {"mdd_T": st["full"]["mdd"],
              "pass": bool(st["full"]["mdd"]
                           >= champ_stats["full"]["mdd"] - 0.01)}
        g4_val = float((to_T.mean() - to_id.mean()) * 252 * 6.4)
        g4 = {"incr_cost_bp_yr": g4_val, "pass": bool(g4_val <= 50.0)}
        g5_val = float(((to_T - to_id) * 6.4)
                       .rolling(252, min_periods=1).sum().max())
        g5 = {"max_roll252_incr_cost_bp": g5_val, "pass": bool(g5_val <= 75.0)}
        g6 = {"oos_dSR_P": float(oos_dsr_P), "oos_dSR_N": float(oos_dsr_N),
              "pass": bool(oos_dsr_P < 0.15 and oos_dsr_N < 0.15)}
        g7_val = float(oos_dsr_T - oos_dsr_V)
        g7 = {"oos_dSR_T_minus_V": g7_val, "pass": bool(g7_val >= 0.05)}
        gates = {"G0": g0, "G1": g1, "G2": g2, "G3": g3,
                 "G4": g4, "G5": g5, "G6": g6, "G7": g7}
        gpass = {k: v["pass"] for k, v in gates.items()}
        return {"stats": st, "oos_dSR": float(oos_dsr_T), "gates": gates,
                "gates_pass": gpass, "pass_all": bool(all(gpass.values()))}

    res_M1 = evaluate(p_net[p_M1] if p_M1 is not None else None,
                      p_to[p_M1] if p_M1 is not None else None, "M1")
    res_M2 = evaluate(p_net[p_M2] if p_M2 is not None else None,
                      p_to[p_M2] if p_M2 is not None else None, "M2")

    # ---- §5 report-only ----  overall family dominance (p != champion)
    dom = [p for p in P_GRID
           if p_stats[p]["oos"]["sr"] - champ_stats["oos"]["sr"] >= 0.15
           and (champ_stats["full"]["ann"] - p_stats[p]["full"]["ann"]) <= 0.005]

    # activity (report-only): live sleeve-days |W_tilt/W_champ - 1| > 0.01
    live_cols = [n for n in B.NAMES if float(relw[n]) > 0.0]
    if p_M1 is not None:
        ratio = (p_Wg[p_M1][live_cols] / Wg_id[live_cols].replace(0, np.nan))
        activity = float((ratio.sub(1.0).abs() > 0.01).to_numpy().mean())
        per_sleeve_share = {n: {"mean_w_M1": float(p_Wg[p_M1][n].mean()),
                                "mean_w_champ": float(Wg_id[n].mean())}
                            for n in B.NAMES}
    else:
        activity = float("nan")
        per_sleeve_share = {}

    def yearly(net):
        return {int(k): float(v) for k, v in
                ((1.0 + net).groupby(net.index.year).prod() - 1.0).items()}

    yearly_champ = yearly(net_id)
    yearly_M1 = yearly(p_net[p_M1]) if p_M1 is not None else {}

    # ---- §4.3 sealed decision rule (headline M1) ----
    if p_M1 is None:
        verdict = ("INVALID — no p qualifies the IS constraints; no primary "
                   "treatment defined (fail-closed); recorded, no promotion")
    elif res_M1["gates_pass"]["G6"] is False:
        verdict = ("INVALID (P or N passes G1 -> gates not discriminating); "
                   "recorded NEGATIVE, no promotion")
    elif res_M1["pass_all"]:
        verdict = ("POSITIVE candidate -> promotion memo (adoption is its own "
                   "operator round)")
    else:
        verdict = "NEGATIVE -> campaign/results/DEAD_IDEAS.csv (next row)"

    # ---- §7 outputs ----
    results = {
        "hunt": "REBALANCE_RULE_HUNT1",
        "run_hunt_sha256_16": self_sha,
        "seal_sha256": seal_sha,
        "pins": f"{len(SHA16)}/{len(SHA16)} verified at run time",
        "champion": champ_stats,
        "p_grid": [{"p": p, "stats": p_stats[p]} for p in P_GRID],
        "M1_p": p_M1, "M2_p": p_M2,
        "M1": res_M1, "M2": res_M2,
        "arms_stats": {"P": stats_P, "N": stats_N, "V": stats_V},
        "oos_dsr_by_p": {str(p): float(p_stats[p]["oos"]["sr"]
                                      - champ_stats["oos"]["sr"])
                         for p in P_GRID},
        "family_dominance_p": dom,
        "verdict": verdict,
        "report_only": {
            "activity_band": {"frac_live_sleeve_days_w_off_1": activity,
                              "band": [0.02, 0.60]},
            "per_sleeve_weight_share": per_sleeve_share,
            "yearly_champ": yearly_champ,
            "yearly_M1": yearly_M1,
        },
        "implementation_notes": [
            "G0 'cum' = sum of daily net returns in window; strict >; pass "
            "requires >= 1 of 3 windows strictly better.",
            "G5 rolling-252 uses min_periods=1 (conservative toward tripping).",
            "M1/M2 selection uses IS-only stats (leak-free); p=1.00 is an "
            "exact identity and is eligible for M1.",
            "N(iid) = per-day uniform random permutation of the 12 x^p values "
            "across sleeves (same multiset, wrong sleeve<->momentum mapping), "
            "seed 20261127, per-row argsort of RNG draws.",
            "P(placebo) = full grid-series reversal of x^p per sleeve.",
            "V = constant-mix p=0.00 book (zero-information tilt).",
            "G6 uses P and N at the M1-selected p (as sealed §4.2).",
            "to_bp_yr hardcodes 6.4 = B.BPS (champion convention).",
            "no timestamp in this JSON by design (deterministic).",
        ],
    }
    with open(OUT_JSON, "w") as fh:
        json.dump(results, fh, indent=2)

    # ---- printed report (run_stdout.txt via tee) ----
    print()
    print("=" * 72)
    print("REBALANCE_RULE_HUNT1 — frozen single run (FINDINGS_PRECOMMIT "
          "sealed 2026-11-27)")
    print("=" * 72)
    print("P_GRID (full / OOS / IS):")
    print(f"  {'p':>6} {'fullSR':>9} {'ann%':>8} {'MDD%':>8} "
          f"{'OOS_SR':>9} {'dOOS':>8} {'to':>7} {'feas':>5}")
    for p in P_GRID:
        s = p_stats[p]
        d = s["oos"]["sr"] - champ_stats["oos"]["sr"]
        print(f"  {p:>6.2f} {s['full']['sr']:>9.6f} "
              f"{s['full']['ann']*100:>8.4f} {s['full']['mdd']*100:>8.4f} "
              f"{s['oos']['sr']:>9.6f} {d:>+8.6f} {s['to_bp_yr']:>7.3f} "
              f"{str(s['is_feasible']):>5}")
    print(f"{'champ':>7} {champ_stats['full']['sr']:>9.6f} "
          f"{champ_stats['full']['ann']*100:>8.4f} "
          f"{champ_stats['full']['mdd']*100:>8.4f} "
          f"{champ_stats['oos']['sr']:>9.6f} {0.0:>+8.6f} "
          f"{champ_stats['to_bp_yr']:>7.3f} {'-':>5}")
    print(f"family dominance (OOS dSR>=+0.15 & G2 pass): {dom}")
    for tag, res in (("M1", res_M1), ("M2", res_M2)):
        print("-" * 72)
        if res.get("gates_pass") is None:
            print(f"{tag}: {res['note']}")
            continue
        s = res["stats"]
        print(f"{tag} (p={results[tag+'_p']}): SR {s['full']['sr']:.6f} "
              f"CAGR {s['full']['ann']*100:.4f}% "
              f"MDD {s['full']['mdd']*100:.4f}% "
              f"to {s['to_bp_yr']:.4f} bp/yr | "
              f"OOS SR {s['oos']['sr']:.6f} (dSR {res['oos_dSR']:+.6f})")
        gp = res["gates_pass"]
        g = res["gates"]
        print(f"  G0 n_better={g['G0']['n_better']}/3 -> "
              f"{'PASS' if gp['G0'] else 'FAIL'}")
        print(f"  G1 OOS dSR={g['G1']['oos_dSR_T']:+.6f} (>=+0.15) -> "
              f"{'PASS' if gp['G1'] else 'FAIL'}")
        print(f"  G2 CAGR sacrifice={g['G2']['cagr_sacrifice_pp']:+.4f}pp "
              f"(<=0.5) -> {'PASS' if gp['G2'] else 'FAIL'}")
        print(f"  G3 MDD={g['G3']['mdd_T']*100:.4f}% -> "
              f"{'PASS' if gp['G3'] else 'FAIL'}")
        print(f"  G4 incr cost={g['G4']['incr_cost_bp_yr']:.4f}bp/yr -> "
              f"{'PASS' if gp['G4'] else 'FAIL'}")
        print(f"  G5 max roll252={g['G5']['max_roll252_incr_cost_bp']:.4f}bp "
              f"-> {'PASS' if gp['G5'] else 'FAIL'}")
        print(f"  G6 P={g['G6']['oos_dSR_P']:+.6f} N={g['G6']['oos_dSR_N']:+.6f}"
              f" (both<+0.15) -> {'PASS' if gp['G6'] else 'FAIL'}")
        print(f"  G7 dSR(T-V)={g['G7']['oos_dSR_T_minus_V']:+.6f} (>=+0.05) -> "
              f"{'PASS' if gp['G7'] else 'FAIL'}")
        print(f"  ALL GATES: {'PASS' if res['pass_all'] else 'FAIL'}")
    print(f"V constant-mix: OOS SR {stats_V['oos']['sr']:.6f} "
          f"(dSR {stats_V['oos']['sr']-champ_stats['oos']['sr']:+.6f}) | "
          f"CAGR {stats_V['full']['ann']*100:.4f}%")
    print(f"activity (report-only): {activity*100:.2f}% (band [2%,60%])")
    print("-" * 72)
    print(f"VERDICT: {verdict}")


if __name__ == "__main__":
    main()
