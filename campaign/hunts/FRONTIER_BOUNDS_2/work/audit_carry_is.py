"""
FRONTIER_BOUNDS_2 — ORIENTATION AUDIT (milestone #2). No candidate weights, no gate
statistic on any tradeable rule. Just sleeve-level IS<2017 statistics of the six
carry-block sleeves, to check whether an IS-only statistic naturally points in the
SAME direction as the hindsight oracle's clearing region (C5ngsum+diescrack up;
brwt5/brwt10/C5ng down).

If IS Sharpe / IS IR ordering aligns with the clearing direction, a causal IS-fitted
rule is a live seam and G6 may discriminate (candidate vs IS-rank-shuffled placebo).
If it does not align, the clearing region is a full-sample artifact and the seam
should be closed with a DEAD row.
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


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.asarray(r, float)))) - 1.0)


def main():
    net_ref, relw_ref, gross, to, df = B.build()
    relw_ref = np.asarray(relw_ref, float)
    names = list(df.columns)
    idx = {n: i for i, n in enumerate(names)}
    carry = ["brwt10", "brwt7", "brwt5", "C5ng", "C5ngsum", "diescrack"]

    is_mask = np.asarray(df.index < pd.Timestamp("2017-01-01"))
    oos_mask = np.asarray(df.index >= pd.Timestamp("2017-01-02"))
    R = df[carry].fillna(0.0).values

    Ris = R[is_mask]
    Roos = R[oos_mask]
    C_is = np.corrcoef(Ris, rowvar=False)  # 6 x 6

    print("committed carry relw:")
    for n in carry:
        print("  %-9s %.6f" % (n, relw_ref[idx[n]]))

    print("\n%-9s %8s %8s %8s %8s %8s"
          % ("sleeve", "IS_SR", "OOS_SR", "IS_cagr", "OOS_cagr", "IS_corr_to_block"))
    # correlation to equal-weight carry block
    blk_is = Ris.mean(axis=1)
    rows = []
    for k, n in enumerate(carry):
        col = Ris[:, k]
        c_blk = float(np.corrcoef(col, blk_is)[0, 1])
        rows.append((n, sr(Ris[:, k]), sr(Roos[:, k]),
                     cagr(Ris[:, k]), cagr(Roos[:, k]), c_blk))
        print("%-9s %8.4f %8.4f %8.4f %8.4f %8.4f" % rows[-1])

    print("\nIS<2017 carry-block correlation matrix:")
    print("        " + " ".join("%8s" % n for n in carry))
    for i, n in enumerate(carry):
        print("%-9s " % n + " ".join("%8.3f" % C_is[i, j] for j in range(len(carry))))

    # eigen-structure on IS
    ev = np.linalg.eigvalsh(C_is)
    ev = ev[::-1]
    print("\nIS carry-block corr eigenvalues (desc):", np.round(ev, 4).tolist())
    print("condition number:", round(float(ev.max() / ev.min()), 3))
    print("effective bets (1/sum(v^2) of normalized ev):",
          round(float(1.0 / np.sum((ev / ev.sum()) ** 2)), 3), "of 6")

    # inverse-variance / risk-parity weights on IS carry block (long-only)
    var_is = Ris.var(axis=0, ddof=1)
    ivp = (1.0 / var_is) / (1.0 / var_is).sum()
    print("\nIS inverse-variance within-carry weights (risk parity):")
    for k, n in enumerate(carry):
        print("  %-9s %.6f  (committed %.6f)" % (n, ivp[k], relw_ref[idx[n]] / relw_ref[[idx[m] for m in carry]].sum()))

    # min-variance on IS (long-only approx via eigen-floor ridge)
    evals, evecs = np.linalg.eigh(C_is)
    lam = 0.5
    C_reg = evecs @ np.diag(np.maximum(evals, lam)) @ evecs.T
    inv = np.linalg.inv(C_reg)
    w_mv = inv @ np.ones(len(carry))
    w_mv = w_mv / w_mv.sum()
    print("\nIS ridge(diag-add 0.5 on corr) min-variance weights:")
    for k, n in enumerate(carry):
        print("  %-9s %.6f" % (n, w_mv[k]))

    print("\nORACLE CARRY6 clearing direction (best G2-ok): C5ngsum+diescrack UP, brwt5/brwt10/C5ng DOWN")
    print("committed within-carry share:",
          {n: round(float(relw_ref[idx[n]] / relw_ref[[idx[m] for m in carry]].sum()), 4) for n in carry})


if __name__ == "__main__":
    main()
