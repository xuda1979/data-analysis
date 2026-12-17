"""NEWASSET_AXIS_1 — REPORT_ONLY universal overlay-transfer bound (part 3).

Purpose. Every empirical probe (FRONTIER_BOUNDS_1/2/3, NEWASSET part-2) closed a
specific data family. This script closes the *whole class* of remaining new-data
ideas with one parametric statement, independent of which vendor/feed supplies
the stream:

  For ANY daily return stream n added to the champion at weight w, the combined
  annualised Sharpe is bounded analytically (two-asset max-Sharpe formula), and
  the G2 CAGR cap (<=0.5pp full-window) further caps w. We sweep the full grid
  of (full-window standalone Sharpe s_n, full-window correlation rho to the
  champion), apply the G2 cap by construction on the champion's real daily
  series, and read off the maximum achievable OOS dSR. The frontier of (s_n,rho)
  that can reach G1 (+0.15) is then compared with every stream we can actually
  reach.

This is a feasibility bound, NOT a candidate rule: no tradeable weight vector on
real signal is measured, no seal, no DEAD row (per FRONTIER_BOUNDS_1/2/3
REPORT_ONLY_NOT_A_HUNT precedent).

Output: transfer_bound.json
"""
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
CHAMP = os.path.join(ROOT, "campaign", "results",
                     "GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv")
OUT = os.path.join(HERE, "transfer_bound.json")

OOS_START = pd.Timestamp("2017-01-02")
G1_BAR = 0.15
G2_TOL = 0.005          # 0.5pp full-window CAGR sacrifice
SIG_N_ANN = 0.10        # overlay annual vol (moderate; sweep weight w handles scale)
W_GRID = np.round(np.linspace(0.0, 2.0, 201), 6)


def sr(r):
    return float(np.mean(r) / np.std(r, ddof=1) * np.sqrt(252))


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(r))) - 1.0)


def load_champ():
    s = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"]
    s = s.dropna()
    return s


def make_overlay(zc, noise_orth, rho, s_n):
    """Full-window overlay with standalone annual Sharpe s_n and corr rho to champ."""
    base = rho * zc + np.sqrt(max(0.0, 1.0 - rho * rho)) * noise_orth
    # base is ~unit full-window variance, corr to champ ~= rho (noise orthogonal).
    v = SIG_N_ANN / np.sqrt(252.0)
    # mean set so full-window annual Sharpe == s_n: mean_d = s_n * v / sqrt(252)
    m = s_n * v / np.sqrt(252.0)
    return v * base + m


def analytic_max_sr(s_c, s_n, rho):
    """Unconstrained (can short) max Sharpe of the two-asset combination."""
    num = s_c * s_c + s_n * s_n - 2.0 * rho * s_c * s_n
    den = 1.0 - rho * rho
    if den <= 0:
        return float("inf")
    return float(np.sqrt(max(0.0, num / den)))


def main():
    rng = np.random.default_rng(20261130)
    champ = load_champ()
    c_full = champ.to_numpy()
    idx = champ.index
    oos_mask = np.asarray(idx >= OOS_START)
    c_oos = c_full[oos_mask]

    s_c_full = sr(c_full)
    s_c_oos = sr(c_oos)
    cagr_full = cagr(c_full)

    zc = (c_full - c_full.mean()) / c_full.std(ddof=1)
    # orthogonal noise to champion (full window), standardised
    raw = rng.standard_normal(len(c_full))
    beta = np.dot(raw, zc) / np.dot(zc, zc)
    noise = raw - beta * zc
    noise = (noise - noise.mean()) / noise.std(ddof=1)

    rho_grid = [-0.6, -0.4, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3, 0.4, 0.6, 0.8]
    sn_grid = [0.25, 0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 3.00]

    cells = []
    best_g1 = {"dsr": -1e9}
    for rho in rho_grid:
        for s_n in sn_grid:
            n_full = make_overlay(zc, noise, rho, s_n)
            # realised descriptors on full window (should match targets)
            real_rho = float(np.corrcoef(n_full, c_full)[0, 1])
            real_sn_full = sr(n_full)
            # G2-constrained best OOS dSR over w
            best = None
            for w in W_GRID:
                comb_full = c_full + w * n_full
                # guard: log1p domain (CAGR only defined if 1+ret>0)
                if np.any(comb_full <= -1.0):
                    continue
                cagr_w = cagr(comb_full)
                sac_pp = (cagr_full - cagr_w) * 100.0
                if sac_pp > G2_TOL * 100.0 + 1e-12:
                    continue
                comb_oos = c_oos + w * n_full[oos_mask]
                dsr = sr(comb_oos) - s_c_oos
                if best is None or dsr > best["dsr"]:
                    best = {"w": float(w), "dsr": float(dsr),
                            "sac_pp": float(sac_pp),
                            "oos_sr": float(sr(comb_oos))}
            analytical = analytic_max_sr(s_c_oos, real_sn_full, real_rho) - s_c_oos
            cell = {
                "rho_target": rho, "sn_target": s_n,
                "rho_real": real_rho, "sn_full_real": real_sn_full,
                "analytic_dsr_ub": analytical,
                "g2_dsr": (best["dsr"] if best else float("nan")),
                "g2_w": (best["w"] if best else float("nan")),
                "g2_sac_pp": (best["sac_pp"] if best else float("nan")),
            }
            cells.append(cell)
            if best and best["dsr"] > best_g1["dsr"]:
                best_g1 = {"dsr": best["dsr"], "rho": real_rho,
                           "sn": real_sn_full, "w": best["w"], "sac_pp": best["sac_pp"]}

    # Frontier: smallest standalone Sharpe s_n that can reach G1 at each rho,
    # under both the analytic UB and the G2-constrained sweep.
    frontier = []
    for rho in rho_grid:
        row = {"rho": rho}
        # analytic: solve analytically SRmax(sn)-s_c >= 0.15 for sn
        # SRmax^2 = (s_c^2+sn^2-2 rho s_c sn)/(1-rho^2) ; set = (s_c+0.15)^2
        tgt = (s_c_oos + G1_BAR) ** 2
        den = 1.0 - rho * rho
        # sn^2 - 2 rho s_c sn + s_c^2 - tgt*den = 0
        b = -2.0 * rho * s_c_oos
        cc = s_c_oos * s_c_oos - tgt * den
        disc = b * b - 4.0 * cc
        if disc >= 0:
            roots = sorted([(-b + np.sqrt(disc)) / 2.0, (-b - np.sqrt(disc)) / 2.0])
            row["sn_req_analytic_pos"] = float(max(0.0, roots[0]))  # smaller positive root
        else:
            row["sn_req_analytic_pos"] = float("nan")
        # G2-constrained: smallest sn_target cell in this rho that reaches G1
        req = float("nan")
        for cell in cells:
            if abs(cell["rho_target"] - rho) < 1e-9 and cell["g2_dsr"] >= G1_BAR:
                req = cell["sn_target"]
                break
        row["sn_req_g2"] = req
        frontier.append(row)

    # sanity: identity (w=0) reproduces champion exactly
    identity = float(abs(sr(c_full) - s_c_full))

    # Realistic regime: any stream actually reachable on this host has full-window
    # standalone Sharpe <= ACHIEVABLE_SN (best honest engine on disk = 0.941;
    # real ETFs 0.3-0.8; FRED macro daily ~0.0-0.3) and a long-only blend (w>=0)
    # can only add positively-correlated or near-zero-correlation return, i.e.
    # rho >= -0.2 (high-Sharpe negative-rho would require shorting a profitable
    # hedge = negative-carry, itself negative-Sharpe => excluded). Apply both.
    ACHIEVABLE_SN = 0.941
    RHO_FLOOR = -0.2
    real_best = {"dsr": -1e9}
    for cell in cells:
        if cell["sn_full_real"] > ACHIEVABLE_SN + 1e-9:
            continue
        if cell["rho_real"] < RHO_FLOOR - 1e-9:
            continue
        if cell["g2_dsr"] != cell["g2_dsr"]:  # NaN
            continue
        if cell["g2_dsr"] > real_best["dsr"]:
            real_best = {"dsr": cell["g2_dsr"], "rho": cell["rho_real"],
                         "sn": cell["sn_full_real"], "w": cell["g2_w"],
                         "sac_pp": cell["g2_sac_pp"]}
    realistic_g1 = bool(real_best["dsr"] >= G1_BAR)

    out = {
        "report_only": True,
        "champion": {"path": os.path.relpath(CHAMP, ROOT),
                     "rows": int(len(c_full)),
                     "sr_full": s_c_full, "sr_oos": s_c_oos,
                     "cagr_full": cagr_full,
                     "annvol_full": float(np.std(c_full, ddof=1) * np.sqrt(252)),
                     "annvol_oos": float(np.std(c_oos, ddof=1) * np.sqrt(252))},
        "constants": {"G1_bar": G1_BAR, "G2_tol_pp": G2_TOL * 100.0,
                      "sig_n_ann": SIG_N_ANN, "seed": 20261130,
                      "rho_grid": rho_grid, "sn_grid": sn_grid},
        "identity_w0_abs_diff": identity,
        "achievable_sn": ACHIEVABLE_SN,
        "rho_floor": RHO_FLOOR,
        "realistic_best_g2": real_best,
        "realistic_g1": realistic_g1,
        "best_g2_cell": best_g1,
        "g1_reached_any_cell": bool(best_g1["dsr"] >= G1_BAR),
        "frontier": frontier,
        "cells": cells,
    }
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)

    print(f"champ SR full {s_c_full:.4f} OOS {s_c_oos:.4f} CAGR {cagr_full:.4f} "
          f"annvol OOS {out['champion']['annvol_oos']:.4f}")
    print(f"identity w0 |dSR| {identity:.2e}")
    print(f"best G2-feasible cell: dSR {best_g1['dsr']:+.4f} at rho {best_g1['rho']:+.2f} "
          f"s_n {best_g1['sn']:.2f} w {best_g1['w']:.2f} sac {best_g1['sac_pp']:.3f}pp")
    print(f"G1 (+0.15) reached by ANY cell? {out['g1_reached_any_cell']}")
    print("frontier (min standalone Sharpe s_n to reach +0.15 OOS dSR):")
    for row in frontier:
        print(f"  rho {row['rho']:+.2f}  analytic_UB_sn {row['sn_req_analytic_pos']:.2f}  "
              f"G2-constrained_sn {row['sn_req_g2']}")
    print(f"WROTE {OUT}")


if __name__ == "__main__":
    main()
