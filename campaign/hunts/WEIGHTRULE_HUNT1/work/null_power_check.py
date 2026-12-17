"""POST-HOC DESIGN-FEASIBILITY ANALYSIS of the sealed WEIGHTRULE_HUNT1 null.

NOT a gate. No candidate allocation rule is fitted, evaluated or tuned here.
This script only characterises the *statistical power* of the sealed G1/G6
construction, so a successor seal can be refused rather than repeated blind.

Disclosure: this runs AFTER the sealed measurement. It cannot change that
measurement (FINDINGS.md, DEAD_IDEAS row 81, seal 239d4f52..., run bfed19ba...).
Its only purpose is to answer, with numbers, whether the estimator axis is
measurable at all on this evidence base.

Parts
  P1 reproduce the sealed null EXACTLY (seed 20261126, 200 Dirichlet(1_11)
     draws, PROJ, OOS dSR vs champion) and assert max / count match the seal.
  P2 power of the sealed G1 gate: spread of null dSR (SD, quantiles) and the
     implied effect size needed for a static arm to clear +0.15 credibly.
  P3 persistence test: split the OOS window in halves; Spearman rank
     correlation across null draws of half-1 dSR vs half-2 dSR. If ~0, OOS dSR
     for static weight vectors is largely noise => no static arm can be
     validated on this window by that statistic.
  P4 restricted-subspace null (the carry-block-preserving design candidate):
     5 sleeves held at champion committed relw (brwt10/7/5, C5ng, C5ngsum),
     6 free sleeves sharing the residual mass, Dirichlet(1_6) draws, free-block
     water-fill to the 2/11 per-sleeve cap, held block untouched. Same
     statistics as P2/P3. Seed 20261127 (a design stream, never a gate stream).

Run: /home/david/software/data-analysis/.venv/bin/python \
     campaign/hunts/WEIGHTRULE_HUNT1/work/null_power_check.py
"""
import hashlib
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, "run_hunt.py")

CHAMP_CSV = ("/home/david/software/world-trader/campaign/results/"
             "GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv")
WGT_CSV = ("/home/david/software/world-trader/campaign/results/"
           "RAWEW13v2_IS_SR_weights.csv")

OOS_START = pd.Timestamp("2017-01-02")
SEAL_NULL_MAX = 0.5029140500812268
SEAL_NULL_N_GE = 38
SEAL_NULL_MEAN = -0.05624341146559351
SEAL_NULL_P95 = 0.2358958392844339
N_DRAWS = 200
HELD = ["brwt10", "brwt7", "brwt5", "C5ng", "C5ngsum"]
SEED_RESTRICTED = 20261127


def load_run_module():
    spec = importlib.util.spec_from_file_location("wr1_run", RUN)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wr1_run"] = mod
    spec.loader.exec_module(mod)   # module-level constants only; main() guarded
    return mod


def main():
    R = load_run_module()
    B = R.load_builder()
    NAMES = list(B.NAMES)

    # Cache sleeve-file reads only. pinned_build's arithmetic is untouched, and
    # P1 asserts the sealed null is reproduced bit-exactly through the cache.
    _orig_load, _cache = B.load, {}

    def _cached_load(path):
        if path not in _cache:
            _cache[path] = _orig_load(path)
        return _cache[path]

    B.load = _cached_load

    champ = pd.read_csv(CHAMP_CSV, index_col=0, parse_dates=True).iloc[:, 0]
    oldw = pd.read_csv(WGT_CSV, index_col=0).iloc[:, 0]
    oldw.index = oldw.index.astype(str)

    net_champ, relw_c, _, _, df = R.pinned_build(B, oldw)
    j = pd.concat([champ.rename("o"), net_champ.rename("n")],
                  axis=1, join="inner").dropna()
    ident = float((j.o - j.n).abs().max())
    assert ident < 1e-12, f"G-1 identity broke: {ident}"

    have = [n for n in NAMES if df[n].notna().any() and n != "CFX4"]
    champ_oos = net_champ[net_champ.index >= OOS_START]
    s_champ_oos = R.sr_only(champ_oos)

    def full(v):
        s = pd.Series(0.0, index=NAMES)
        s[v.index] = v.values
        return s

    def book(v):
        net, relw, _, _, _ = R.pinned_build(B, v)
        return net

    oos_pos = champ_oos.index
    h = len(oos_pos) // 2
    h1_idx, h2_idx = oos_pos[:h], oos_pos[h:]

    def half_dsr(net):
        n = net.reindex(oos_pos)
        return (R.sr_only(n.loc[h1_idx]) - R.sr_only(champ_oos.loc[h1_idx]),
                R.sr_only(n.loc[h2_idx]) - R.sr_only(champ_oos.loc[h2_idx]))

    # ---------------- P1: reproduce the sealed null exactly ----------------
    rng = np.random.default_rng(R.RNG_SEED)
    draws = rng.dirichlet(np.ones(len(have)), size=N_DRAWS)
    d_full, h1_full, h2_full = [], [], []
    for d in draws:
        net = book(R.proj(B, full(pd.Series(d, index=have))))
        s = R.sr_only(net[net.index >= OOS_START])
        d_full.append(s - s_champ_oos)
        a, b = half_dsr(net)
        h1_full.append(a)
        h2_full.append(b)
    d_full = np.array(d_full)
    got_max, got_n = float(d_full.max()), int((d_full >= 0.15).sum())
    print(f"[P1] sealed-null reproduction: max {got_max:.16f} (seal "
          f"{SEAL_NULL_MAX:.16f}) n_ge {got_n} (seal {SEAL_NULL_N_GE})")
    assert abs(got_max - SEAL_NULL_MAX) < 1e-12, "sealed null max not reproduced"
    assert got_n == SEAL_NULL_N_GE, "sealed null count not reproduced"
    assert abs(float(d_full.mean()) - SEAL_NULL_MEAN) < 1e-12
    assert abs(float(np.quantile(d_full, 0.95)) - SEAL_NULL_P95) < 1e-12
    print("[P1] GREEN: the sealed G6 null is reproduced bit-exactly from "
          "seed 20261126 + PROJ")

    def power_block(d, h1, h2, label):
        sd = float(d.std(ddof=1))
        rho, p = spearmanr(np.asarray(h1), np.asarray(h2))
        out = {
            "label": label, "n": len(d),
            "max": float(d.max()), "min": float(d.min()),
            "mean": float(d.mean()), "sd": sd,
            "p05": float(np.quantile(d, 0.05)),
            "p50": float(np.quantile(d, 0.50)),
            "p95": float(np.quantile(d, 0.95)),
            "n_ge_0.15": int((d >= 0.15).sum()),
            "frac_ge_0.15": float((d >= 0.15).mean()),
            "z_of_0.15": float(0.15 / sd),
            "half1_sd": float(np.std(h1, ddof=1)),
            "half2_sd": float(np.std(h2, ddof=1)),
            "half_spearman_rho": float(rho),
            "half_spearman_p": float(p),
            "half1_vs_half2_corr_pearson": float(np.corrcoef(h1, h2)[0, 1]),
        }
        return out

    p2 = power_block(d_full, h1_full, h2_full, "full-simplex (sealed G6 space)")

    print("")
    print(f"[P2] sealed G1 gate power (full-simplex null, n={p2['n']}):")
    print(f"     null dSR sd {p2['sd']:.6f}  [-{abs(p2['min']):.4f}, "
          f"+{p2['max']:.4f}]  p95 {p2['p95']:.4f}")
    print(f"     +0.15 sits at z = {p2['z_of_0.15']:.3f} of the null spread; "
          f"{p2['n_ge_0.15']}/{p2['n']} ({p2['frac_ge_0.15']:.1%}) of random "
          f"feasible vectors already clear it")
    print(f"     OOS-half persistence: half1 sd {p2['half1_sd']:.4f}, "
          f"half2 sd {p2['half2_sd']:.4f}, "
          f"Spearman rho {p2['half_spearman_rho']:+.4f} "
          f"(p={p2['half_spearman_p']:.3f}), Pearson "
          f"{p2['half1_vs_half2_corr_pearson']:+.4f}")

    # ---------------- P4: restricted (carry-preserving) null ----------------
    free = [n for n in have if n not in HELD]
    held_w = oldw.reindex(HELD).fillna(0.0)
    held_mass = float(held_w.sum())
    free_mass = 1.0 - held_mass
    cap = R.CAP_PER_SLEEVE

    def restrict(v_free):
        w = pd.Series(0.0, index=NAMES)
        w[HELD] = held_w[HELD].values
        w[free] = v_free.values
        # free-block water-fill to the 2/11 cap, mass preserved exactly
        for _ in range(200):
            over = w[free][w[free] > cap + 1e-12]
            if over.empty:
                break
            excess = float((over - cap).sum())
            w[over.index] = cap
            recv = [c for c in free if w[c] < cap - 1e-12]
            if not recv:
                raise RuntimeError("restricted water-fill infeasible")
            ws = float(w[recv].sum())
            w[recv] = w[recv] + excess * w[recv] / ws
        assert abs(float(w.sum()) - 1.0) < 1e-12
        assert float((w[HELD] - held_w[HELD]).abs().max()) < 1e-15, "held moved"
        assert float(w[free].max()) <= cap + 1e-9
        assert float(w["CFX4"]) == 0.0
        return w

    rng2 = np.random.default_rng(SEED_RESTRICTED)
    dr2 = rng2.dirichlet(np.ones(len(free)), size=N_DRAWS)
    d_res, h1_res, h2_res, capped = [], [], [], 0
    for d in dr2:
        vf = pd.Series(d * free_mass, index=free)
        capped += int(bool((vf > cap + 1e-12).any()))
        net = book(restrict(vf))
        s = R.sr_only(net[net.index >= OOS_START])
        d_res.append(s - s_champ_oos)
        a, b = half_dsr(net)
        h1_res.append(a)
        h2_res.append(b)
    d_res = np.array(d_res)
    p4 = power_block(d_res, h1_res, h2_res,
                     "restricted: 5 sleeves held at committed relw")
    p4.update({"held": HELD, "held_mass": held_mass, "free": free,
               "free_mass": free_mass, "n_draws_cap_binding": capped,
               "seed": SEED_RESTRICTED})

    print("")
    print(f"[P4] restricted (carry-block-preserving) null, n={p4['n']}, "
          f"held mass {held_mass:.6f} on {len(HELD)} sleeves, free mass "
          f"{free_mass:.6f} on {len(free)} sleeves, cap-binding draws "
          f"{capped}/{N_DRAWS}:")
    print(f"     null dSR sd {p4['sd']:.6f}  [-{abs(p4['min']):.4f}, "
          f"+{p4['max']:.4f}]  p95 {p4['p95']:.4f}  "
          f"n_ge_0.15 {p4['n_ge_0.15']}/{p4['n']}")
    print(f"     +0.15 sits at z = {p4['z_of_0.15']:.3f}; OOS-half Spearman "
          f"rho {p4['half_spearman_rho']:+.4f} "
          f"(p={p4['half_spearman_p']:.3f})")
    print(f"     variance ratio restricted/full sd "
          f"{p4['sd'] / p2['sd']:.3f}")

    res = {
        "note": "post-hoc design-feasibility analysis; NOT a gate; the sealed "
                "WEIGHTRULE_HUNT1 measurement is unchanged",
        "g_identity": ident,
        "script_sha256": hashlib.sha256(
            open(os.path.abspath(__file__), "rb").read()).hexdigest(),
        "s_champ_oos": s_champ_oos,
        "n_oos_rows": int(len(oos_pos)),
        "P1_reproduction": {"max": got_max, "n_ge": got_n,
                            "matches_seal": True},
        "P2_full_null": p2,
        "P4_restricted_null": p4,
    }
    with open(os.path.join(HERE, "null_power_check.json"), "w") as f:
        json.dump(res, f, indent=2)
    print("")
    print(f"[out] null_power_check.json written; script sha256 "
          f"{res['script_sha256']}")


if __name__ == "__main__":
    main()
