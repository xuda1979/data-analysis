# FINDINGS — META_LABEL_HUNT2 (tail-only episodic meta-labeling bet-sizing)

Date measured: 2026-11-26 (single frozen run; independent re-run 0 differing
JSON leaves, 308 leaves). Seal: `FINDINGS_PRECOMMIT.md` sha256
`6e808d5b9e23f218125cf7e55c87356cc705d3f401054612dd8a95191755f7b8`
(asserted inside the run, exit 2 on drift). Runner:
`work/run_hunt.py` sha256
`49efdddbad8036b9cf42736ecb955e977e6048431ffb26fcdc7b70e1d50165b0`.
Outputs: `work/arm_results.json`, `work/run_stdout.txt`. Dead row **82**.

## 1. Verdict

**NEGATIVE — VALID.** Champion unchanged (SR 3.784489 / CAGR 23.861% /
MDD −3.30%). G-1 identity 6.870e-16 GREEN (fail-closed honored, same Path B
recon as HUNT1). G6 discriminating (P OOS dSR −0.024062, N −0.768342, both
< +0.15) so the gate family is valid — this is a real measurement, not a null.

Two gates fail:
- **G1** OOS dSR(M) = **−0.019400** (bar ≥ +0.15). No OOS sizing value.
- **G7** OOS dSR(M−V) = **−0.085890** (bar ≥ +0.05). The tail edge is
  **volatility targeting**, not classifier-tail information.

| gate | result | value |
|---|---|---|
| G-1 identity | PASS | 6.870e-16 < 1e-12 |
| G0 drawdown windows | PASS | 1/3 better (E1 −0.032993 vs −0.033373; E2/E3 worse) |
| G1 OOS dSR(M) | **FAIL** | −0.019400 vs ≥ +0.150 |
| G2 CAGR sacrifice | PASS | +0.1866 pp (M 23.6744% vs champ 23.8610%) |
| G3 MDD(M) | PASS | −3.2892% vs champ −3.3048% (shallower) |
| G4 incr cost | PASS | 28.72 bp/yr |
| G5 max roll-252 incr cost | PASS | 48.41 bp |
| G6 controls | PASS | P −0.024062, N −0.768342 (both < +0.15) → VALID |
| G7 M−V | **FAIL** | −0.085890 vs ≥ +0.05 |

Arms (full-window SR / CAGR / MDD / OOS SR):
champ 3.784489 / 23.8610% / −3.3048% / 3.657593;
**M 3.749167 / 23.6744% / −3.2892% / 3.638192**;
V 3.819813 / 21.5599% / −3.0411% / 3.724083;
P 3.762598 / 23.0240% / −3.5727% / 3.633531;
N 2.893589 / 17.9086% / −3.4852% / 2.889250.

## 2. What this proves

1. **The everyday-tax fix worked.** Tail restriction dropped activity from
   HUNT1's 96.01% to **29.15%** (inside the report-only 2–60% band), made the
   body **70.85% inert** (tail rates lo 21.34% / hi 7.87%), and cut the CAGR
   tax from **−1.185pp → +0.187pp**. Carry sleeves now de-risk only in their
   own lower tail (brwt10 mean_b 0.8918, frac_lo 21.64%, frac_hi 0.0) instead
   of sitting pinned at b≈0.5. So §6's structural lesson ("target the tails,
   not the everyday mean") is confirmed as the correct *tax* remedy.
2. **But the residual edge was never the classifier.** M is the *worst* of the
   three non-null arms, and the vol-target twin V dominates it (V OOS dSR
   +0.0665 > M −0.0194 > P −0.0241). G7 was built precisely to catch this
   degeneration, and it fired. Tail de-risking is structural vol-control by
   construction (limitation §8.6 disclosed at seal); stripping the body removed
   the tax *and* the only part of the signal that was not just vol control.
3. **Meta-labeling family is now closed at both activations.** HUNT1 (continuous)
   proved the classifier's mean was diluted carry-block noise that paid a CAGR
   tax; HUNT2 (tail-only) proves the classifier's tails are vol-targeting. There
   is no activation of *this* pooled daily-sign classifier on *this* pool that
   beats V. Further variants (triple-barrier labels, per-sleeve classifiers)
   would be a new family requiring fresh pre-registration and a new reason to
   believe the information is not vol — not a re-run of this one.

## 3. Report-only observations

- IS dSR M −0.0429 (negative → no in-sample inflation; the OOS loss is not
  overfitting, it is a genuine absence of edge).
- 7 of 19 calendar years better, 12 worse under M.
- OOS calibration unchanged from HUNT1 (same classifier): monotone realized-win
  with p-decile → the classifier *ranks* fine; the failure is that the ranked
  information is vol, already harvested by V.
- V own-pass: no follow-up (v_g1 +0.066 FAIL, v_g2 2.30pp FAIL).

## 4. Law / closure

Rule change on on-disk data (#147/#148), in-book weight rule (exempt from the
row-78 first-stage stability wall), sealed before measurement, single frozen
run, re-run reproducible bitwise. NEGATIVE → DEAD_IDEAS data row 82. Promised
report-only tail-activation rates (`quant` per-sleeve q_lo/q_hi, frac_tail_lo_M /
frac_tail_hi_M) are in `arm_results.json` under `report_only.per_sleeve`.

## 5. Environment note (pre-measurement repair, seal §7)

First launch crashed before any measurement: the sealed `ROOT`
(`/home/david/software/world-trader`, a transplant path, and the builder's Mac
path `/Users/daxu/software/world-trader`) did not exist on this machine. Verified
all 14 sha16 data pins GREEN against the local `data-analysis` tree, then
restored the expected mount point as a symlink `world-trader -> data-analysis`
so the sealed runner stayed bitwise unchanged. This is a path repair, not a
spec change; no gate statistic existed before it.
