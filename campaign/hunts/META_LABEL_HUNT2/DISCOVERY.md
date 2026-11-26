# DISCOVERY — META_LABEL_HUNT2 (tail-only episodic meta-labeling bet-sizing)

Date: 2026-11-26. Pre-measurement discovery record, sealed with
`FINDINGS_PRECOMMIT.md` in the same commit. No measurement performed at seal.

## 1. Why this hunt, and why now

The root objective is a *significant* improvement to the champion (SR
3.7844894672049048 / CAGR 23.861% / MDD −3.30%). Two walls bind the search:

1. **Static re-allocation tax.** Every static re-allocation of the book pays the
   carry-block CAGR tax: META_LABEL_HUNT1 −1.185pp (row 80), WEIGHTRULE_HUNT1
   HRP 4.218pp (row 80 INVALID/NEGATIVE), CARRYBLOCK_ALLOC_HUNT1 (+0.010 SR
   sub-block lever only; row 81 NEGATIVE), and FRONTIER_BOUNDS_1 oracle shows
   the honest 36-sleeve static-add ceiling is OOS dSR +0.103 < +0.15.
2. **Conditioning-overlay stability wall.** Every scalar conditioning overlay
   must pass a first-stage environment-stability test: ICP p_S 1.97e-06..2.96e-06
   (row 78), F13F p_first 1.59e-06 (row 79); a new-data axis used as a scalar
   overlay reruns a three-times-refuted hypothesis.

In-book **weight rules** (`relw_i · b_{i,t}`) are exempt from wall (2) — they do
not need a first-stage stability gate (META_LABEL_HUNT1 §1 precedent, ITER
weight-rule family). And the ONLY near-miss that ever moved in the right
direction was META_LABEL_HUNT1: its *tail* mechanism was measured present
(G0 3/3, MDD shallower −3.09% vs −3.30%, G7 +0.071 pass) while its *everyday*
activation caused the binding tax (96.01% activity; six carry sleeves pinned at
b≈0.5; G2 −1.185pp; G1 +0.137). `FINDINGS.md` §8.9 names "tail-only activation"
as the required successor; §6 states the rule "target the tails, not the
everyday mean."

## 2. Hypotheses

- H1: the classifier's information is in its distribution tails, not its mean;
  restricting the bet multiplier to the tails captures the measured
  drawdown-window mechanism while avoiding the everyday CAGR tax.
- H1-null (degeneration): any tail edge is merely volatility targeting — if so,
  the V twin (vol-target) will match M and G7 (M−V ≥ +0.05) fails.
- H1-falsify: if the carry block *is* the tail, tail restriction will still pay
  the tax (G2 fails) → structural, family closes at this config.

## 3. Data pins (verified GREEN 14/14 pre-seal on this machine)

See `FINDINGS_PRECOMMIT.md` §2 table. Champion csv sha16 a8ed233bd0f6fd5d,
weights 2b0f5fbc43113149, 12 sleeve csvs each sha16-pinned. No new data enters;
all features from sleeve return series alone (free-data law). Environment: .venv
numpy 2.5.4 / pandas 3.1.0 / scipy 1.18.1, NO sklearn (matches the sealed
META_LABEL_HUNT1 env exactly).

## 4. Law basis

Rule change on existing on-disk data (#147/#148). In-book weight rule → no §4.3
environment-stability first stage. No prior tail-only meta-labeling row in
DEAD_IDEAS (rows 1–81 audited). Single config, single frozen run, sealed before
measurement; NEGATIVE → data row 82.

## 5. Reused components (no new pipeline)

The entire verified META_LABEL_HUNT1 harness: `pinned_build_with_b` (Path B
`b≡1` identity at 6.870e-16), `sleeve_features`, `fit_logistic_irls`,
`place_on_grid`, the gate/report scaffolding, and the 14-file sha16 pin set. The
single discriminating change is the bet mapping (§4.4 of the seal): body-inert,
two-tail-active with frozen IS quantiles Q20/Q80 per sleeve.

## 6. Success / failure

POSITIVE requires G-1 and G0–G7 all pass, then adoption reqs (full-window MDD
strictly shallower than −3.304849%, 19/19 non-negative years preserved). Any
fail → NEGATIVE → `campaign/results/DEAD_IDEAS.csv` data row 82.
