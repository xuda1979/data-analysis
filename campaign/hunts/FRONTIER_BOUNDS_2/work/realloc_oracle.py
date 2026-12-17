"""
FRONTIER_BOUNDS_2 — REPORT-ONLY feasibility oracle on STATIC RE-ALLOCATION.
NOT a hunt, NOT a seal, no candidate, no gate statistic on any tradeable rule.

Question (upper bound):
  Holding the champion's construction fixed (12-sleeve pool, T+1-causal NAV-drift
  weighting, gear 1.0, FULL |dW| @ 6.4bp) but replacing the ONE static input the
  construction still has -- the IS-fitted relw vector -- with an ARBITRARY long-only
  relw on the simplex chosen with FULL-SAMPLE HINDSIGHT, what is the largest OOS
  dSR achievable subject to G2 (full-window CAGR sacrifice <= 0.5pp)?

Why this is the right bound now:
  Every surviving static weight-rule family is a *function of the IS panel* that
  outputs a relw vector. A causal IS-fitted rule therefore CANNOT beat the relw that
  is chosen with full-sample hindsight. So if the hindsight oracle over the relw
  simplex cannot clear G1 (+0.15), then NO static re-allocation rule can -- this
  subsumes HRP (WEIGHTRULE), carry-block-anchored (CARRYBLOCK), within-carry
  re-allocation (milestone #2), and a covariance-hygiene ridge/lambda-scaled relw.

Three arm-sets searched (all long-only, sum relw = 1, gross = gear = 1):
  FULL11  : free relw over the 11 sleeves the champion can hold (CFX4 pinned 0,
            discredited feed). This is the largest static-realloc space.
  CARRY6  : within-carry only -- the six carry-block sleeves re-distributed on a
            sub-simplex at the committed carry mass (non-carry held at committed
            relw). This is exactly the "within-carry-block" seam of milestone #2.
  D5      : non-carry only -- CARRYBLOCK's D block {A5r2,a6r7,QAxasts,carryv2,
            dualmom} re-distributed at its committed mass (carry held committed).
            Included to reproduce CARRYBLOCK's +0.010 SR conclusion via the oracle.

Construction identity (must reproduce champion byte-for-byte at committed relw):
  navnorm   = nav / rowmean(nav)            [nav = cumprod(1+r).shift(1) T+1-causal]
  Wg[t,i]   = gear * navnorm[t,i]*relw[i] / (navnorm[t] . relw)
  port[t]   = sum_i Wg[t,i]*r[t,i]
  net[t]    = port[t] - |dWg[t]|_1 * 6.4e-4            (gear 1 => no margin)

Metrics (sealed conventions): SR = mean/std(ddof=1)*sqrt(252); CAGR = exp(252*mean(log1p))-1
  IS < 2017-01-01 ; OOS 2017-01-02 .. 2026-08-28
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.environ.get("WTROOT") or "/home/david/software/data-analysis"
sys.path.insert(0, os.path.join(ROOT, "campaign", "scripts"))
import rawew13v2_build as B  # noqa: E402

CHAMP = os.path.join(ROOT, "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv")
OUT = os.path.join(ROOT, "campaign/hunts/FRONTIER_BOUNDS_2/work")
G2_TOL = 0.005
BPS = 6.4
SEED = 20261130
N_DRAW = 40000


def sr(r):
    r = np.asarray(r, float)
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.asarray(r, float)))) - 1.0)


def build_arrays():
    net_ref, relw_ref, gross, to, df = B.build()
    r = df.fillna(0.0).values.astype(np.float64)          # T x N sleeves
    nav = (1 + df.fillna(0)).cumprod().shift(1).fillna(1.0)
    navnorm = nav.div(nav.mean(axis=1), axis=0).values.astype(np.float64)
    dates = df.index
    return net_ref, relw_ref, r, navnorm, dates, list(df.columns)


def net_for_relw(relw, r, navnorm, gear=1.0):
    """Vectorised net return for a batch of relw vectors. Fully vectorised over the
    batch (no Python loop), using the long-only identity:

      s[t,j]      = navnorm[t,:] . relw[j,:]                 (T x M)
      port[t,j]   = gear/s[t,j] * (A @ relw.T)[t,j],  A = r*navnorm
      Wg[t,j,i]   = gear * navnorm[t,i]*relw[j,i]/s[t,j]
      to[t,j]     = gear * sum_i relw[j,i]*|Q[t,j,i]-Q[t-1,j,i]|, Q=navnorm[:,None,:]/s[:,:,None]

    relw: (N,) or (M,N). Returns net: (T,) or (T,M).
    """
    relw = np.atleast_2d(np.asarray(relw, float))          # M x N
    T, N = r.shape
    gear = float(gear)
    A = r * navnorm                                         # T x N
    s = navnorm @ relw.T                                   # T x M
    s = np.where(np.abs(s) < 1e-300, 1e-300, s)
    port = gear * (A @ relw.T) / s                         # T x M
    Q = navnorm[:, None, :] / s[:, :, None]                # T x M x N
    dQ = np.abs(np.diff(Q, axis=0))                        # (T-1) x M x N
    turn = gear * np.einsum("tmi,mi->tm", dQ, relw)        # (T-1) x M
    to = np.vstack([np.zeros((1, relw.shape[0])), turn])   # T x M
    nets = port - to * BPS / 1e4                           # T x M
    if nets.shape[1] == 1:
        return nets[:, 0]
    return nets


def main():
    net_ref, relw_ref, r, navnorm, dates, names = build_arrays()
    N = len(names)
    relw_ref = np.asarray(relw_ref, float)

    # ---- identity check: reconstruct champion net from committed relw ----
    net_chk = net_for_relw(relw_ref, r, navnorm)
    net_chk_s = pd.Series(net_chk, index=dates)
    champ_file = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    ident_file = float(np.max(np.abs(net_chk_s.values - champ_file.values)))
    ident_build = float(np.max(np.abs(net_chk_s.values - np.asarray(net_ref, float))))

    is_mask = dates < pd.Timestamp("2017-01-01")
    oos_mask = dates >= pd.Timestamp("2017-01-02")
    c_full = cagr(net_chk_s.values)
    c_sr = sr(net_chk_s.values)
    c_sr_oos = sr(net_chk_s[oos_mask].values)

    idx = {n: i for i, n in enumerate(names)}
    carry = [idx[n] for n in ("brwt10", "brwt7", "brwt5", "C5ng", "C5ngsum", "diescrack")]
    dblock = [idx[n] for n in ("A5r2", "a6r7", "QAxasts", "carryv2", "dualmom")]
    cfx4 = idx.get("CFX4")
    free11 = [i for i in range(N) if i != cfx4]
    carry_mass = float(relw_ref[carry].sum())
    d_mass = float(relw_ref[dblock].sum())

    rng = np.random.default_rng(SEED)

    def search(free_idx, fixed_relw, mass):
        """Random Dirichlet on the free sub-simplex scaled to `mass`; rest fixed.

        Also reports the ROBUSTNESS of the G2-ok region: how many draws clear +0.15,
        and the 90/99/99.9th percentile of OOS dSR among G2-ok draws. A broad clearing
        region is a robust seam; a lone point is an extrema-search artifact.
        """
        k = len(free_idx)
        best = None       # (dSR, cagr_giveup, relw_vec)
        best_any = None
        ok_dsr = []       # OOS dSR of G2-ok draws
        chunk = 500
        done = 0
        while done < N_DRAW:
            m = min(chunk, N_DRAW - done)
            draws = rng.dirichlet(np.ones(k), size=m) * mass      # m x k, sums=mass
            R = np.tile(np.asarray(fixed_relw, float), (m, 1))
            R[:, free_idx] = draws
            nets = net_for_relw(R, r, navnorm)                     # T x m
            for j in range(m):
                nt = nets[:, j]
                give = c_full - cagr(nt)
                dsr = sr(nt[oos_mask]) - c_sr_oos
                if best_any is None or dsr > best_any[0]:
                    best_any = (dsr, c_full - cagr(nt), R[j].copy())
                if give <= G2_TOL + 1e-15:
                    ok_dsr.append(dsr)
                    if best is None or dsr > best[0]:
                        best = (dsr, c_full - cagr(nt), R[j].copy())
            done += m
        ok_dsr = np.asarray(ok_dsr, float)
        diag = {
            "n_g2_ok": int(ok_dsr.size),
            "n_g2_ok_clearing_bar": int((ok_dsr >= 0.15).sum()),
            "frac_g2_ok_clearing_bar": round(float((ok_dsr >= 0.15).mean()), 6) if ok_dsr.size else None,
            "pct90_ok": round(float(np.percentile(ok_dsr, 90)), 6) if ok_dsr.size else None,
            "pct99_ok": round(float(np.percentile(ok_dsr, 99)), 6) if ok_dsr.size else None,
            "pct999_ok": round(float(np.percentile(ok_dsr, 99.9)), 6) if ok_dsr.size else None,
        }
        return best, best_any, diag

    results = {}
    arms = {
        "FULL11": (free11, None, None),
        "CARRY6": (carry, relw_ref, carry_mass),
        "D5": (dblock, relw_ref, d_mass),
    }
    for arm, (free_idx, fixed, mass) in arms.items():
        if fixed is None:
            fixed_relw = np.zeros(N)
            mass = 1.0
        else:
            fixed_relw = np.asarray(fixed, float).copy()
            fixed_relw[free_idx] = 0.0            # those get overwritten by draws
        best, best_any, diag = search(free_idx, fixed_relw, mass)
        results[arm] = {
            "k_free": len(free_idx),
            "best_dSR_G2_ok": round(best[0], 6) if best else None,
            "cagr_giveup_pp": round(best[1] * 100, 4) if best else None,
            "relw_at_best": {names[i]: round(float(best[2][i]), 6)
                             for i in range(N) if abs(best[2][i]) > 1e-9} if best else None,
            "best_dSR_unconstrained": round(best_any[0], 6),
            "relw_unconstrained": {names[i]: round(float(best_any[2][i]), 6)
                                   for i in range(N) if abs(best_any[2][i]) > 1e-9},
            "robustness": diag,
        }

    out = {
        "status": "REPORT_ONLY_NOT_A_HUNT",
        "identity_max_abs_diff_vs_champion_file": ident_file,
        "identity_max_abs_diff_vs_build_net": ident_build,
        "champ_cagr": c_full, "champ_sr": c_sr, "champ_sr_oos": c_sr_oos,
        "committed_relw": {names[i]: round(float(relw_ref[i]), 6) for i in range(N)},
        "carry_mass": round(carry_mass, 6), "d_mass": round(d_mass, 6),
        "g2_tol_pp": G2_TOL * 100, "g1_bar": 0.15,
        "n_draws_per_arm": N_DRAW, "seed": SEED,
        "arms": results,
        "verdict": None,
    }
    max_g2 = max((v["best_dSR_G2_ok"] for v in results.values()
                  if v["best_dSR_G2_ok"] is not None), default=None)
    out["max_dSR_G2_ok_over_arms"] = round(max_g2, 6) if max_g2 is not None else None
    out["verdict"] = ("ORACLE_CANNOT_CLEAR_G1" if (max_g2 is None or max_g2 < 0.15)
                      else "ORACLE_CLEARS_G1")

    with open(os.path.join(OUT, "realloc_oracle.json"), "w") as fh:
        json.dump(out, fh, indent=2, sort_keys=True)

    pd.set_option("display.width", 240)
    print("identity vs champion file: %.3e   vs build net: %.3e"
          % (ident_file, ident_build))
    print("champion: CAGR %.6f SR %.6f OOS_SR %.6f  carry_mass %.6f d_mass %.6f"
          % (c_full, c_sr, c_sr_oos, carry_mass, d_mass))
    for arm, v in results.items():
        print("\n[%s] k_free=%d  best_dSR(G2ok)=%s  giveup=%s pp  unconstrained=%s"
              % (arm, v["k_free"], v["best_dSR_G2_ok"], v["cagr_giveup_pp"],
                 v["best_dSR_unconstrained"]))
        print("   relw@best:", v["relw_at_best"])
    print("\nVERDICT: %s  (max G2-ok dSR over arms = %s vs +0.150)"
          % (out["verdict"], out["max_dSR_G2_ok_over_arms"]))


if __name__ == "__main__":
    main()
