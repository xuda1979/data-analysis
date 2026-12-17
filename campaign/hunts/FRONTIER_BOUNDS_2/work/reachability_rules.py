"""
FRONTIER_BOUNDS_2 — REACHABILITY CHECK (milestone #2). REPORT-ONLY bound artifact.
NOT a hunt, NOT a seal, NO promotion. Measures whether any simple CAUSAL IS<2017-
fitted static re-allocation rule actually lands in the oracle's clearing region.

The oracle showed a broad G2-ok region clears +0.15 (CARRY6 best +0.302, FULL11
+0.451). Rank-persistence audit showed the region upweights IS-worst sleeves
(C5ngsum, diescrack). This script converts that INFERENCE into a MEASUREMENT: build
the descriptor rules a causal analyst would actually fit on IS data and read their
OOS dSR via the identical champion construction.

Rules (all long-only, gross=gear=1, CFX4 pinned 0):
  Within-carry arm (carry mass fixed, non-carry committed):
    carry_SRprop : within-carry weight ∝ positive-part IS_SR
    carry_invvar : within-carry weight ∝ 1/var (IS)
    carry_minvar : within-carry weight ∝ ridge min-variance (diag-add 0.5 on corr)
  Full-11 arm (free over 11 sleeves):
    full_IRprop  : weight ∝ positive-part IS_IR-vs-equalwt-block
    full_SRprop  : weight ∝ positive-part IS_SR
  Each also tested shrunk 50% toward committed relw (λ=0.5).

Verdict logic: if max OOS dSR among causal rules < +0.15 => region UNREACHABLE
(seam closed, report-only DEAD row). If any >= +0.15 => region reachable; a FORMAL
sealed hunt is required before any promotion/gate claim (not done here).
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.environ.get("WTROOT") or "/home/david/software/data-analysis"
sys.path.insert(0, os.path.join(ROOT, "campaign", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "campaign/hunts/FRONTIER_BOUNDS_2/work"))
import rawew13v2_build as B  # noqa: E402
import realloc_oracle as O    # noqa: E402


def main():
    net_ref, relw_ref, r, navnorm, dates, names = O.build_arrays()
    relw_ref = np.asarray(relw_ref, float)
    N = len(names)
    idx = {n: i for i, n in enumerate(names)}
    carry = [idx[n] for n in ("brwt10", "brwt7", "brwt5", "C5ng", "C5ngsum", "diescrack")]
    cfx4 = idx.get("CFX4")
    allx = [i for i in range(N) if i != cfx4]

    is_mask = np.asarray(dates < pd.Timestamp("2017-01-01"))
    oos_mask = np.asarray(dates >= pd.Timestamp("2017-01-02"))

    net_chk = O.net_for_relw(relw_ref, r, navnorm)
    c_full = O.cagr(net_chk)
    c_sr_oos = O.sr(net_chk[oos_mask])
    carry_mass = float(relw_ref[carry].sum())

    Ris = r[is_mask]

    def is_sr(i):
        col = Ris[:, i]
        s = col.std(ddof=1)
        return float(col.mean() / s * np.sqrt(252)) if s > 1e-14 else 0.0

    def is_var(i):
        return float(Ris[:, i].var(ddof=1))

    sr_is = {i: is_sr(i) for i in allx}
    var_is = {i: is_var(i) for i in allx}

    # IS_IR vs equal-weight block
    blk_is = Ris[:, allx].mean(axis=1)
    ir_is = {}
    for i in allx:
        act = Ris[:, i] - blk_is
        ir_is[i] = float(act.mean() / act.std(ddof=1) * np.sqrt(252))

    # within-carry min-variance (ridge diag 0.5 on correlation)
    Rc = Ris[:, carry]
    C = np.corrcoef(Rc, rowvar=False)
    evals, evecs = np.linalg.eigh(C)
    C_reg = evecs @ np.diag(np.maximum(evals, 0.5)) @ evecs.T
    inv = np.linalg.inv(C_reg)
    w_mv = inv @ np.ones(len(carry))
    w_mv = w_mv / w_mv.sum()

    def build_carry_relw(sub_w):
        w = relw_ref.copy()
        for k, i in enumerate(carry):
            w[i] = sub_w[k] * carry_mass
        return w

    def build_full_relw(sub_w11):
        w = np.zeros(N)
        for i, val in zip(allx, sub_w11):
            w[i] = val
        return w

    def measure(relw):
        nt = O.net_for_relw(relw, r, navnorm)
        give = c_full - O.cagr(nt)
        dsr = O.sr(nt[oos_mask]) - c_sr_oos
        return dsr, give

    rules = {}

    # ---- within-carry descriptors ----
    pos_sr = np.array([max(sr_is[i], 0.0) for i in carry])
    if pos_sr.sum() <= 0:
        pos_sr = np.ones(len(carry))
    w_srprop = pos_sr / pos_sr.sum()
    iv = np.array([1.0 / var_is[i] for i in carry])
    w_invvar = iv / iv.sum()
    rules["carry_SRprop"] = build_carry_relw(w_srprop)
    rules["carry_invvar"] = build_carry_relw(w_invvar)
    rules["carry_minvar"] = build_carry_relw(w_mv)

    # ---- full-11 descriptors ----
    pos_ir = np.array([max(ir_is[i], 0.0) for i in allx])
    if pos_ir.sum() <= 0:
        pos_ir = np.ones(len(allx))
    w_IRprop = pos_ir / pos_ir.sum()
    pos_sr11 = np.array([max(sr_is[i], 0.0) for i in allx])
    w_SRprop11 = pos_sr11 / pos_sr11.sum()
    rules["full_IRprop"] = build_full_relw(w_IRprop)
    rules["full_SRprop"] = build_full_relw(w_SRprop11)

    # ---- 50% shrunk toward committed ----
    for name in list(rules):
        shr = 0.5 * relw_ref + 0.5 * rules[name]
        rules[name + "_shrink50"] = shr

    print("committed relw:", {names[i]: round(float(relw_ref[i]), 4) for i in allx})
    print("\nchampion: CAGR %.6f  OOS_SR %.6f  carry_mass %.4f\n" % (c_full, c_sr_oos, carry_mass))
    print("%-22s %10s %10s %10s" % ("rule", "OOS_dSR", "giveup_pp", "G2_ok(G1)"))
    best = None
    for name, relw in rules.items():
        dsr, give = measure(relw)
        g2 = give <= O.G2_TOL + 1e-15
        flag = ""
        if g2 and dsr >= 0.15:
            flag = "  <== CLEARS G1"
        print("%-22s %10.4f %10.4f %10s%s"
              % (name, dsr, give * 100, "yes" if g2 else "no", flag))
        if g2 and (best is None or dsr > best[1]):
            best = (name, dsr, give)

    print("\nbest G2-ok causal rule:", best)
    reachable = best is not None and best[1] >= 0.15
    print("VERDICT:", "REGION_REACHABLE_BY_CAUSAL_RULE -> seal a formal hunt"
          if reachable else
          "REGION_UNREACHABLE_BY_SIMPLE_CAUSAL_RULES -> close seam (report-only DEAD row)")

    import json
    out = {
        "status": "REPORT_ONLY_REACHABILITY",
        "champ_cagr": c_full, "champ_sr_oos": c_sr_oos,
        "oracle_region_ref": {"CARRY6_best_dSR": 0.301714, "FULL11_best_dSR": 0.451062},
        "g1_bar": 0.15, "g2_tol_pp": O.G2_TOL * 100,
        "rules": {k: {"oos_dSR": round(measure(v)[0], 6),
                      "giveup_pp": round(measure(v)[1] * 100, 4)}
                  for k, v in rules.items()},
        "best_G2ok_causal_rule": best[0] if best else None,
        "best_G2ok_causal_dSR": round(best[1], 6) if best else None,
        "verdict": "REGION_REACHABLE" if reachable else "REGION_UNREACHABLE",
    }
    with open(os.path.join(O.OUT, "reachability_rules.json"), "w") as fh:
        json.dump(out, fh, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
