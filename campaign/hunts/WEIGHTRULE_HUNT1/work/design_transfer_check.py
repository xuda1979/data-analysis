"""POST-HOC IS->OOS TRANSFER FEASIBILITY CHECK (design precondition, NOT a gate).

Question this answers, cheaply and before any new seal is written:

  For static weight vectors in a given subspace, does the in-sample Sharpe
  difference carry information about the out-of-sample Sharpe difference?
  If it does not, then NO rule that selects on IS evidence can be validated
  out of sample in that subspace, and sealing a successor hunt there would be
  unfalsifiable by construction.

No candidate rule is fitted, selected or tuned. Every vector below is a random
feasible draw. Nothing here can change WEIGHTRULE_HUNT1's sealed measurement
(FINDINGS.md, DEAD_IDEAS row 81, seal 239d4f52..., run bfed19ba...).

Two subspaces are characterised, with the SAME random draws as
null_power_check.py (seeds 20261126 full / 20261127 restricted):
  S_full  the sealed G6 space: Dirichlet(1_11) over 11 sleeves -> PROJ.
  S_rest  carry-block-preserving: brwt10/7/5 + C5ng + C5ngsum held at champion
          committed relw (mass 0.601701); 6 free sleeves share the residual
          mass; free-block water-fill to the 2/11 per-sleeve cap.

Read-outs per subspace:
  * Spearman / Pearson rank transfer of (IS dSR, OOS dSR) across the draws.
  * Top-20-by-IS overlap with top-20-by-OOS, and the mean OOS dSR of the
    top-IS decile vs the whole space (what an IS selector could realistically
    capture if it were perfect at ranking).
  * Champion's own position (IS dSR = 0, OOS dSR = 0 by definition) for scale.

Sealed reading rule for the decision (fixed HERE, before the numbers are seen):
  TRANSFER SUFFICIENT  iff Spearman(IS,OOS) >= +0.30 in S_rest
                       and top-IS-decile mean OOS dSR > space mean
  => a successor IS-fitted rule is falsifiable; sealing it is justified.
  Otherwise TRANSFER INSUFFICIENT => close the estimator axis with the
  structural finding; do not seal a successor hunt.

Run: /home/david/software/data-analysis/.venv/bin/python \
     campaign/hunts/WEIGHTRULE_HUNT1/work/design_transfer_check.py
"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from null_power_check import (  # noqa: E402  (same directory, module-level only)
    CHAMP_CSV, WGT_CSV, HELD, N_DRAWS, SEED_RESTRICTED, load_run_module)

IS_END = pd.Timestamp("2017-01-01")
OOS_START = pd.Timestamp("2017-01-02")
SEED_FULL = 20261126
THRESH_RHO = 0.30


def main():
    R = load_run_module()
    B = R.load_builder()
    NAMES = list(B.NAMES)
    _orig, _cache = B.load, {}

    def _cached(p):
        if p not in _cache:
            _cache[p] = _orig(p)
        return _cache[p]

    B.load = _cached

    champ = pd.read_csv(CHAMP_CSV, index_col=0, parse_dates=True).iloc[:, 0]
    oldw = pd.read_csv(WGT_CSV, index_col=0).iloc[:, 0]
    oldw.index = oldw.index.astype(str)
    net_champ, _, _, _, df = R.pinned_build(B, oldw)
    j = pd.concat([champ.rename("o"), net_champ.rename("n")],
                  axis=1, join="inner").dropna()
    ident = float((j.o - j.n).abs().max())
    assert ident < 1e-12, f"G-1 identity broke: {ident}"

    have = [n for n in NAMES if df[n].notna().any() and n != "CFX4"]
    champ_is = net_champ[net_champ.index < IS_END]
    champ_oos = net_champ[net_champ.index >= OOS_START]
    s_ci, s_co = R.sr_only(champ_is), R.sr_only(champ_oos)

    def full(v):
        s = pd.Series(0.0, index=NAMES)
        s[v.index] = v.values
        return s

    def dsr_pair(v):
        net, _, _, _, _ = R.pinned_build(B, v)
        return (R.sr_only(net[net.index < IS_END]) - s_ci,
                R.sr_only(net[net.index >= OOS_START]) - s_co)

    free = [n for n in have if n not in HELD]
    held_w = oldw.reindex(HELD).fillna(0.0)
    free_mass = 1.0 - float(held_w.sum())
    cap = R.CAP_PER_SLEEVE

    def restrict(vfree):
        w = pd.Series(0.0, index=NAMES)
        w[HELD] = held_w[HELD].values
        w[free] = vfree.values
        for _ in range(200):
            over = w[free][w[free] > cap + 1e-12]
            if over.empty:
                break
            excess = float((over - cap).sum())
            w[over.index] = cap
            recv = [c for c in free if w[c] < cap - 1e-12]
            ws = float(w[recv].sum())
            w[recv] = w[recv] + excess * w[recv] / ws
        assert abs(float(w.sum()) - 1.0) < 1e-12
        assert float((w[HELD] - held_w[HELD]).abs().max()) < 1e-15
        return w

    def measure(vectors, label):
        is_d, oos_d = [], []
        for v in vectors:
            a, b = dsr_pair(v)
            is_d.append(a)
            oos_d.append(b)
        is_d, oos_d = np.array(is_d), np.array(oos_d)
        rho, p = spearmanr(is_d, oos_d)
        pear = float(np.corrcoef(is_d, oos_d)[0, 1])
        k = 20
        top_is = set(np.argsort(is_d)[-k:])
        top_oos = set(np.argsort(oos_d)[-k:])
        overlap = len(top_is & top_oos)
        decile = np.argsort(is_d)[-k:]
        out = {
            "label": label, "n": int(len(is_d)),
            "is_dsr_sd": float(is_d.std(ddof=1)),
            "oos_dsr_sd": float(oos_d.std(ddof=1)),
            "spearman_rho": float(rho), "spearman_p": float(p),
            "pearson_r": pear,
            "top20_overlap": int(overlap), "top20_k": k,
            "top_is_decile_mean_oos": float(oos_d[decile].mean()),
            "space_mean_oos": float(oos_d.mean()),
            "top_is_decile_lift": float(oos_d[decile].mean() - oos_d.mean()),
            "is_dsr_range": [float(is_d.min()), float(is_d.max())],
            "oos_dsr_range": [float(oos_d.min()), float(oos_d.max())],
        }
        print(f"[{label}] n={out['n']}  IS dSR sd {out['is_dsr_sd']:.4f} "
              f"[{out['is_dsr_range'][0]:+.3f},{out['is_dsr_range'][1]:+.3f}]  "
              f"OOS dSR sd {out['oos_dsr_sd']:.4f}")
        print(f"          IS->OOS transfer: Spearman {rho:+.4f} (p={p:.4f}), "
              f"Pearson {pear:+.4f}; top-20 overlap {overlap}/{k}")
        print(f"          top-IS-decile mean OOS dSR {out['top_is_decile_mean_oos']:+.4f} "
              f"vs space mean {out['space_mean_oos']:+.4f} "
              f"(lift {out['top_is_decile_lift']:+.4f})")
        return out

    rng = np.random.default_rng(SEED_FULL)
    vec_full = [R.proj(B, full(pd.Series(d, index=have)))
                for d in rng.dirichlet(np.ones(len(have)), size=N_DRAWS)]
    rng2 = np.random.default_rng(SEED_RESTRICTED)
    vec_rest = [restrict(pd.Series(d * free_mass, index=free))
                for d in rng2.dirichlet(np.ones(len(free)), size=N_DRAWS)]

    print(f"[G-1] identity {ident:.3e} GREEN; champion IS SR {s_ci:.6f} "
          f"OOS SR {s_co:.6f}")
    print("")
    s_full = measure(vec_full, "S_full (sealed G6 space, 11 free sleeves)")
    print("")
    s_rest = measure(vec_rest, "S_rest (carry block held, 6 free sleeves)")

    ok = (s_rest["spearman_rho"] >= THRESH_RHO
          and s_rest["top_is_decile_lift"] > 0)
    verdict = "TRANSFER_SUFFICIENT" if ok else "TRANSFER_INSUFFICIENT"
    print("")
    print(f"[decision] S_rest Spearman {s_rest['spearman_rho']:+.4f} "
          f"(thr +{THRESH_RHO}), top-IS-decile lift "
          f"{s_rest['top_is_decile_lift']:+.4f} -> {verdict}")

    res = {
        "note": "post-hoc design precondition; NOT a gate; "
                "WEIGHTRULE_HUNT1 measurement unchanged",
        "g_identity": ident, "s_champ_is": s_ci, "s_champ_oos": s_co,
        "thresh_rho": THRESH_RHO,
        "script_sha256": hashlib.sha256(
            open(os.path.abspath(__file__), "rb").read()).hexdigest(),
        "S_full": s_full, "S_rest": s_rest, "verdict": verdict,
    }
    with open(os.path.join(HERE, "design_transfer_check.json"), "w") as f:
        json.dump(res, f, indent=2)
    print(f"[out] design_transfer_check.json; script sha256 "
          f"{res['script_sha256']}")


if __name__ == "__main__":
    main()
