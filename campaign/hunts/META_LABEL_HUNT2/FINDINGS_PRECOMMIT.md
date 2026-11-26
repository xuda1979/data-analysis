# FINDINGS PRECOMMIT — META_LABEL_HUNT2 (tail-only episodic meta-labeling bet-sizing)

Date sealed: 2026-11-26. This document is committed BEFORE any bet-size is
computed on the champion grid, before any arm is built, and before any gate is
scored. All hyperparameters below are frozen at seal. No peeking, no re-tuning
after the arms run. Discovery record: `DISCOVERY.md` (same date, same seal).

## 1. Objective and law audit

META_LABEL_HUNT1 (DEAD_IDEAS row 80) tested AFML meta-labeling as a continuous
two-sided bet-size `b = clip(1 + 2.5·zema, 0.5, 1.5)` and returned a
**near-miss NEGATIVE**: the tail mechanism was measured PRESENT (G0 3/3, MDD
−3.30%→−3.09%, G7 +0.071 pass) but the *everyday* activation (96.01% of
sleeve-days, six carry-core sleeves pinned at b≈0.5, 100% at the lower bound)
paid a **−1.185pp CAGR tax** that failed G2 and capsized G1 (+0.137 < +0.15).
`FINDINGS.md` §8.9 names the lawful successor: "tail-only activation ... requires
fresh pre-registration"; §6 states the structural lesson: "Future sizing rules
must target the tails, not the everyday mean, to avoid this tax."

This hunt executes exactly that diagnosed successor as a **NEW rule change on
existing on-disk data** (campaign law #147/#148): the same frozen classifier and
the same book mechanics, but the bet multiplier is **inert in the body of the
classifier's own distribution and active only in its two tails**, with the tail
thresholds frozen from the IS distribution of the signal before any arm is
built.

- Lawful as a rule change (weight-rule family precedent: ITER15/20/21/61;
  META_LABEL_HUNT1 §1). NOT a scalar de-risk overlay → no §4.3
  environment-stability first stage (row-78 wall closes scalar overlays, not
  in-book weight rules `relw_i · b_{i,t}`).
- No prior tail-only / episodic meta-labeling row in
  `campaign/results/DEAD_IDEAS.csv` (rows 1–81 audited at discovery).
- H1 (tail-only): the classifier's information is concentrated in its
  distribution tails; restricting sizing to those tails captures the measured
  drawdown-window mechanism while avoiding the everyday CAGR tax that bound
  HUNT1.
- Champion of record is the exact `b ≡ 1` identity (unmoved by
  CARRYBLOCK_ALLOC_HUNT1 NEGATIVE+VALID).

## 2. Frozen data (sha16 pins, verified at run time)

Champion daily `campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`
**a8ed233bd0f6fd5d** (4806 rows, 2008-03-31..2026-08-28). Committed relw
`campaign/results/RAWEW13v2_IS_SR_weights.csv` **2b0f5fbc43113149**.
12 sleeve csvs pinned in §2 table below (sha16). No other data enters. All
features are computed from sleeve return series alone (free-data law).

| sleeve | path (under repo root) | sha16 |
|---|---|---|
| brwt10 | campaign/agents/chief/coord/CAMP_COST/sleeves/brwt10_2000__costfix.csv | b0a0bd99338e2bb4 |
| brwt7 | campaign/agents/chief/coord/CAMP_COST/sleeves/brwt7__costfix.csv | 680c5468856361c8 |
| brwt5 | campaign/agents/chief/coord/CAMP_COST/sleeves/brwt5__costfix.csv | ca5151f346524469 |
| C5ng | campaign/agents/E1_20yspan/sleeves/E1_C5ng_weekday_prem.csv | 3d2b80691ef7a448 |
| C5ngsum | campaign/agents/E1_20yspan/sleeves/E1_C5ng_summer_weekday.csv | 0f572f6f8fea2c0d |
| A5r2 | campaign/agents/A5_vol_cond/sleeves/A5_r2_contango_rateshock__vt024.csv | 7ec85336e7f7d00f |
| a6r7 | campaign/agents/E1_20yspan/sleeves/E1_a6r7_bond2y_trend_1990.csv | e281e8c4cc5682fb |
| QAxasts | campaign/agents/E1_20yspan/sleeves/E1_QAxasts_tsmom189__vt015.csv | c40d008ddbf7c579 |
| carryv2 | campaign/agents/E1_20yspan/sleeves/E1_carryv2_GLD_2006.csv | 03f4d0e099da9759 |
| dualmom | campaign/agents/A3_xs_quality/sleeves/QA_dualmom_band121.csv | 7462a8dfa391b18f |
| diescrack | campaign/agents/loop_team/HUNT_BASIS2/sleeves/diescrack_L40Z20_net.csv | 1b07ad09049b0b11 |
| CFX4 | campaign/agents/loop_team/HUNT_CARRYFX/sleeves/CFX4_DTF21_63_raw_daily.csv | 0e448b301fba08c7 |

All 14 pins verified GREEN pre-seal on this machine (run-time re-verification is
fail-closed, §4.5).

## 3. Pinned baseline and metric conventions

Champion PIN: SR 3.7844894672049048, CAGR 0.23860978396835986,
MDD −0.03304849169440516 (KW-sealed conventions: SR = mean/std(ddof=1)·√252;
CAGR = exp(252·mean(ln(1+r)))−1; MDD = min(NAV/cummax−1)).
Windows: IS label dates < 2017-01-01 (2286 champion rows); OOS
2017-01-02..2026-08-28 (2520 rows). Mechanics: NAV-drift T+1 causal weighting,
row-normalized to gross 1.0; cost = FULL |dW| at 6.4 bps (champion `BPS`);
margin 0 at gear 1.0. Champion turnover 4.1917 bp/yr (recon Path B).

## 4. Frozen methodology

### 4.1 Data prep
Load 12 sleeves via canonical builder PATHS (C5ngsum truncated ≤ 2026-08-24);
window 2008-03-31..2026-08-28; committed relw pinned (never refit); CFX4 relw 0
(not live → b ≡ 1 by construction; zero-relw handled explicitly, never divided).

### 4.2 Features and labels (per sleeve i, as-of s = t−1) — UNCHANGED from HUNT1
Label: `y_{i,t} = 1[r_{i,t} > 0]`. Features (rolling on sleeve's own return
series, min_periods = window): F1 `vol63` = std(r,63)·√252; F2 `sharpe126` =
mean/std(r,126)·√252; F3 `dd252` = NAV/252d-rollmax(NAV)−1; F4 `win21` =
mean(1[r>0],21); F5 `mom21` = mean(r,21). Any missing feature at s → no bet
update (b stays at prior value; b=1 before first availability). Standardization:
pooled IS mean/std per feature, frozen (pandas default ddof=1).

### 4.3 Classifier and training — UNCHANGED from HUNT1
Pooled logistic regression across the live sleeves, intercept included,
Newton-IRLS, ridge 1e-6 on the 5 feature coefficients (intercept unpenalized),
beta init 0, max 50 iterations, gradient tol 1e-10 (inf-norm). Pure numpy
(sklearn absent). Training rows: (i,t) with label date t in IS (t < 2017-01-01)
and all 5 features at s=t−1 available. One frozen classifier applied unchanged
across the full window (static-fit; no walk-forward).

### 4.4 Tail-only bet mapping and arms (THE RULE CHANGE)
`z_{i,s} = 2·p̂_{i,s} − 1`; per sleeve `zema_{i,s} = EMA(z, halflife=5 bdays)`.

**Frozen tail thresholds (computed from IS before any arm is built):** for each
live sleeve i, take the distribution of `zema_{i,s}` over IS label dates
(s = t−1, t in is_dates, non-NaN) and freeze
`q_lo_i = Q20` and `q_hi_i = Q80` (20th / 80th percentiles, pandas
`Series.quantile` linear interpolation; frozen at first computation, never
recomputed after arms).

Causal bet multiplier (shift(1); b=1 warmup/NaN; b=1 in the body):
- if `zema_{i,t−1} ≤ q_lo_i`:  `b = clip(1 + 2.5·zema_{i,t−1}, 0.5, 1.0)`  (de-risk tail, **never above 1**)
- elif `zema_{i,t−1} ≥ q_hi_i`: `b = clip(1 + 2.5·zema_{i,t−1}, 1.0, 1.5)`  (lever tail, **never below 1**)
- else: `b = 1.0`  (body inert — this is the everyday-tax avoidance)

By IS construction each sleeve is active in its lower 20% or upper 20% of
zema days; the middle 60% carries no sizing change, so the HUNT1 carry-block
pinning (96% activity, b≈0.5 everyday) cannot recur. CFX4 (relw 0) b ≡ 1.

Book mechanics: identical to champion but `relw` becomes time-varying
`relw_i · b_{i,t}` (elementwise); row-normalization, cost, margin unchanged.

Arms (single frozen run, no variants):
- **M** (treatment): tail-only b as above.
- **V** (vol-target twin): `b^V_{i,t} = clip(v̄_i / vol63_{i,t−1}, 0.5, 1.5)`,
  `v̄_i` = IS mean of F1 per live sleeve (frozen), shift(1), b=1 warmup.
  (Identical to HUNT1 so G7 isolates the classifier-tail edge from vol
  targeting, which is the most likely confound for any tail de-risking rule.)
- **P** (time-reversed control): `b^P_{i,t} = b^M_{i,T+1−t}` per live sleeve.
- **N** (iid control): b ~ U(0.5, 1.5) per live sleeve-day, seed **20261114**
  (history: KW 20261106, ICP 20261107, F13F 20261108, META_LABEL_HUNT1 20261113).

### 4.5 Identity check (run validity, fail-closed)
`b ≡ 1` book must reproduce the committed champion daily CSV to
max|new−old| < 1e-12 (recon Path B standard; provenance
`META_LABEL_HUNT1/work/recon_stdout.txt`, GREEN 6.870e-16). Abort before ANY
arm is built if RED.

## 5. Sealed gates and decision rule

| gate | test | threshold |
|---|---|---|
| G-1 | identity: max\|b≡1 book − champion CSV\| | < 1e-12 (fail-closed, before any arm) |
| G0 | drawdown-window pre-screen: M cum > champ cum in E1 2023-12-28..2024-01-11, E2 2018-06-20..2018-06-25, E3 2026-03-10..2026-03-17 | ≥ 1 of 3 strictly better |
| G1 | OOS dSR = SR_M,OOS − SR_champ,OOS | ≥ +0.15 |
| G2 | full-window CAGR sacrifice vs champion | ≤ 0.5 pp |
| G3 | full-window \|MDD_M\| | ≤ champ + 1 pp |
| G4 | incremental full-\|dW\| cost = (mean(to_M) − mean(to_champ))·252·6.4 bp | ≤ 50 bp/yr |
| G5 | max rolling-252 of incremental daily cost | ≤ 75 bp |
| G6 | controls validity: OOS dSR of P and of N | both < +0.15 |
| G7 | anti-degeneration: OOS dSR_M − OOS dSR_V | ≥ +0.05 |

Activity band (report-only): fraction of live sleeve-days with |b−1| > 0.01 in
[2%, 60%]. Report-only: IS dSR (in-sample, inflated), yearly returns, per-sleeve
mean b and bound-hit fraction, tail-activation rates (frac ≤ q_lo, ≥ q_hi),
classifier coefficients + IS accuracy/AUC, OOS calibration deciles, turnover
decomposition.

**Sealed decision rule:** G-1 AND G0–G7 all pass → POSITIVE candidate →
promotion memo; adoption is its own operator round with the additional
requirements: full-window MDD strictly shallower than −3.304849% AND zero
negative calendar years preserved (champion: 19/19). ANY gate fail → NEGATIVE
→ `campaign/results/DEAD_IDEAS.csv` data row 82. If P or N passes G1 → gates
not discriminating → run INVALID, recorded NEGATIVE, no promotion. V passing
G1–G5 on its own is recorded as a separate vol-targeting follow-up note, NOT a
promotion of the meta-labeling rule.

## 6. Falsification criteria

- M fails G1 → tail-only meta-labeling adds no OOS sizing value at this config.
- M passes G1 but fails G7 → any edge is volatility targeting, not
  classifier-tail information (degeneration) — the expected failure mode for a
  tail de-risking rule and the explicit purpose of keeping V.
- M fails G0 → no drawdown-window mechanism presence under episodic activation.
- M fails G2 → the tax survived tail-restriction (would indicate the tail
  itself is the carry block, i.e. structural).
- M passes G1 but fails G4/G5 → value consumed by churn.
- P or N passes G1 → gate family non-discriminating; result void.
- Rule inert (activity < 2%) → NEGATIVE, recorded with the inertness diagnostic.

## 7. Budget and registry

Single frozen run `work/run_hunt.py` (sha256 recorded at execution; asserts the
sha256 of this seal with exit 2 on drift), outputs `work/arm_results.json`,
`work/run_stdout.txt`. Pre-measurement crash → fix and re-run permissible
(F13F/META_LABEL precedent); post-measurement → never. No hyperparameter
variants: c=2.5, band [0.5,1.5], halflife 5, tail quantiles Q20/Q80, ridge
1e-6 were frozen a priori at this seal. Registry:
`campaign/hunts/META_LABEL_HUNT2/`. Dead-row 82 reserved.

## 8. Limitations disclosed at seal

1. Daily-sign labels, not triple-barrier — inherited AFML adaptation from
   HUNT1 (unchanged classifier).
2. Pooled classifier, not per-sleeve.
3. Five hand-frozen features; no feature search performed (none permitted).
4. Tail quantiles Q20/Q80 chosen a priori (not tuned); they define "tail" on
   the IS zema distribution only.
5. sklearn absent: numpy IRLS reimplementation (determinism pinned; library
   parity not claimed).
6. Tail de-risking overlaps vol targeting by construction; G7 (M−V ≥ +0.05) is
   the load-bearing anti-degeneration gate, and the V twin is one strawman
   (raw 63d ratio).
7. IS statistics (including the frozen quantiles) are in-sample for the
   classifier — report-only, but they DO enter the rule definition; a NEGATIVE
   result may reflect quantile staleness rather than absence of tail signal.
8. OOS 2017–2026 shares the economic regime era of IS training.
9. One config measured: a NEGATIVE result closes THIS configuration; a further
   variant (per-sleeve classifiers, triple-barrier labels, different
   quantiles/band) would need new pre-registration.
10. Lever tail raises exposure; G2/G3 are the guardrails.

## 9. Provenance

- Champion/weights/sleeve sha16 pins: §2 table (verified pre-seal 14/14 GREEN).
- Reconstruction GREEN: `META_LABEL_HUNT1/work/recon_check.py`,
  `META_LABEL_HUNT1/work/recon_stdout.txt` (6.870e-16); re-verified as G-1 at
  run time in this hunt (fail-closed).
- Canonical builder: `campaign/scripts/rawew13v2_build.py` (importlib, ROOT
  patched to this machine; the only patch).
- Environment: .venv Python 3.12.16, numpy 2.5.4, pandas 3.1.0, scipy 1.18.1,
  NO sklearn.

Sealed: 2026-11-26, BEFORE any b_{i,t} computation, tail-quantile computation,
arm construction, or gate scoring. All hyperparameters above are frozen. No
peeking, no re-tuning after arms run.
