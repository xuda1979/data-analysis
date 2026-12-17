"""
FRONTIER_BOUNDS_2 — REACHABILITY AUDIT (milestone #2, pure statistics).
NOT a hunt, NOT a seal, NO candidate weights, NO G2/G6 gate statistic.

Question: the hindsight oracle shows a BROAD G2-ok region in the carry block clears
G1 (+0.15). But a CAUSAL rule must pick relw from IS inform(Audit only). So: does
cross-sectional sleeve skill PERSIST from IS<2017 to OOS>=2017? If IS->OOS rank
persistence is ~0, no IS-fitted rule can land in the oracle region and the seam is
closed (the oracle region is reachability-inaccessible). If persistence is strong,
an IS-fitted re-weight is a live seam.

Two parallel skill scores per sleeve: SR and IR-vs-equal-weight-block.
Reported: Spearman rank IC of IS score vs OOS SR, both across all 11 sleeves and
within the 6 carry sleeves. Small n (6) is acknowledged; full-11 is the stronger test.

This is the statistical gate that decides seal-vs-close BEFORE any FINDINGS_PRE-
COMMIT is written.
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.environ.get("WTROOT") or "/home/david/software/data-analysis"
sys.path.insert(0, os.path.join(ROOT, "campaign", "scripts"))
import rawew13v2_build as B  # noqa: E402


def sr(r):
    r = np.asarray(r, float)
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else np.nan


def spearman(a, b):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    ra = pd.Series(a).rank().values
    rb = pd.Series(b).rank().values
    ra = ra - ra.mean()
    rb = rb - rb.mean()
    denom = np.sqrt((ra ** 2).sum() * (rb ** 2).sum())
    return float((ra * rb).sum() / denom) if denom > 0 else np.nan


def main():
    net_ref, relw_ref, gross, to, df = B.build()
    names = list(df.columns)
    # sleeves the champion can actually hold (CFX4 pinned 0)
    allx = [n for n in names if n != "CFX4"]
    carry = ["brwt10", "brwt7", "brwt5", "C5ng", "C5ngsum", "diescrack"]

    is_mask = np.asarray(df.index < pd.Timestamp("2017-01-01"))
    oos_mask = np.asarray(df.index >= pd.Timestamp("2017-01-02"))

    R = df[allx].fillna(0.0)
    Ris = R[is_mask]
    Roos = R[oos_mask]

    print("=== IS->OOS skill persistence (equal-wt block benchmark) ===\n")
    blk_is = Ris.mean(axis=1)
    blk_oos = Roos.mean(axis=1)

    rows = []
    for n in allx:
        is_sr = sr(Ris[n].values)
        oos_sr = sr(Roos[n].values)
        # IR vs equal-weight block = mean(active)/std(active)*sqrt(252)
        act_is = (Ris[n] - blk_is).values
        act_oos = (Roos[n] - blk_oos).values
        ir_is = float(act_is.mean() / act_is.std(ddof=1) * np.sqrt(252))
        ir_oos = float(act_oos.mean() / act_oos.std(ddof=1) * np.sqrt(252))
        rows.append((n, is_sr, oos_sr, ir_is, ir_oos))

    print("%-9s %8s %8s %8s %8s" % ("sleeve", "IS_SR", "OOS_SR", "IS_IR", "OOS_IR"))
    for n, a, b, c, d in rows:
        mark = "  <carry" if n in carry else ""
        print("%-9s %8.4f %8.4f %8.4f %8.4f%s" % (n, a, b, c, d, mark))

    is_sr = [r[1] for r in rows]
    oos_sr = [r[2] for r in rows]
    is_ir = [r[3] for r in rows]
    oos_ir = [r[4] for r in rows]

    print("\n--- ALL 11 sleeves (n=%d) ---" % len(allx))
    print("Spearman(IS_SR, OOS_SR)  = %.4f" % spearman(is_sr, oos_sr))
    print("Spearman(IS_IR, OOS_IR)  = %.4f" % spearman(is_ir, oos_ir))
    print("Spearman(IS_IR, OOS_SR)  = %.4f" % spearman(is_ir, oos_sr))
    print("Pearson (IS_SR, OOS_SR)  = %.4f" % float(np.corrcoef(is_sr, oos_sr)[0, 1]))
    print("Pearson (IS_IR, OOS_IR)  = %.4f" % float(np.corrcoef(is_ir, oos_ir)[0, 1]))

    cmask = [i for i, n in enumerate(allx) if n in carry]
    csr_is = [is_sr[i] for i in cmask]
    csr_oos = [oos_sr[i] for i in cmask]
    cir_is = [is_ir[i] for i in cmask]
    cir_oos = [oos_ir[i] for i in cmask]
    print("\n--- CARRY 6 sleeves (n=6) ---")
    print("Spearman(IS_SR, OOS_SR)  = %.4f" % spearman(csr_is, csr_oos))
    print("Spearman(IS_IR, OOS_IR)  = %.4f" % spearman(cir_is, cir_oos))

    # where does an IS-IR / IS-SR ranked rule land? (rank-based, direction only —
    # this is the descriptor of reachability, not a tuned candidate)
    def dir_match(is_score, oos_score):
        """fraction of pairs where IS and OOS orderings agree"""
        n = len(is_score)
        agree = tot = 0
        for i in range(n):
            for j in range(i + 1, n):
                tot += 1
                if (is_score[i] - is_score[j]) * (oos_score[i] - oos_score[j]) > 0:
                    agree += 1
        return agree / tot if tot else np.nan

    print("\n--- pairwise ordering agreement (carry 6) ---")
    print("IS_SR vs OOS_SR : %.4f" % dir_match(csr_is, csr_oos))
    print("IS_IR vs OOS_IR : %.4f" % dir_match(cir_is, cir_oos))
    print("(0.50 = coin flip = no persistence)")

    print("\nReachability read: oracle CARRY6 clearing wants C5ngsum+diescrack UP.")
    print("  IS_IR C5ngsum = %.3f  IS_IR diescrack = %.3f (need BOTH high in IS to be reachable)"
          % (is_ir[allx.index("C5ngsum")], is_ir[allx.index("diescrack")]))


if __name__ == "__main__":
    main()
