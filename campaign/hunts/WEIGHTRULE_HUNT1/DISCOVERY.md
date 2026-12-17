# DISCOVERY — WEIGHTRULE_HUNT1 (allocation-RULE change: HRP / risk-parity / alternative fit objective)

Date: 2026-11-26
Survey source: `campaign/research/GITHUB_QUANT_SURVEY_2026-11-13.md` items #5
("Objective-function sweep in the weight fit", freqtrade `hyperopt_loss/` 12
objectives) and #6 ("HRP / network-based weight variant", mlfinlab
`clustering/`, `networks/{mst,pmfg}.py`; ml4t 17/06; mlfinlab ch16).

Everything in §1–§5 was recorded BEFORE the pre-registration seal and BEFORE
any candidate weight vector, book, or gate statistic was computed. §6 lists
what was deliberately not done.

## 1. Why this hunt, and not a new-data hunt

The active objective is *"use all kinds of novel research and data ideas to
improve the champion significantly."* Both halves were audited:

- **New data — MEASURED IMPOSSIBLE on this host.** `work/data_surface_lint.py`
  (span-gated, MIN_DAYS=250 distinct day-stamps) reports 1 of 87 manifest axes
  present (`cboe_options`, 303 files) and every one of the 8 candidate surfaces
  (freight, base-metals basis, refined-vs-crude, metals basis, credit premia,
  COT, intraday/overnight, climate/ENSO) SPAN-FAIL; the best hit
  (`metals_basis`, 25 days) is single-day CBOE GLD option snapshots, not a
  time series. `VERDICT: NEW_DATA_UNAVAILABLE`, exit 1.
  Artifact: `work/data_surface_lint.json`.
- **Rule change — LAWFUL and UNMEASURED.** Weight-rule changes inside the book
  are the established lawful family (ITER15/20/21/61 changed the weight rule
  and ITER20/21/61 shipped as champion). The *measured-closed* frontier covers
  nine axes (gear ITER21; weight grid ITER22; grid edges ITER23; census
  ITER24/27/28; ledger ITER25; credit ITER26; covariance-target ITER29/31;
  recipe sweep ITER30; sleeve-level ITER32–39) — but every one of them varies
  *hyper-parameters of the same estimator* (shrunk-covariance long-only
  max-Sharpe). **The estimator itself has never been varied.**

## 2. Law audit

- Campaign law #147/#148 (frontier closure): a new hunt needs a new data axis
  or a rule change. This is a rule change: the *rule that maps the pool's IS
  return panel to relative weights*. The champion is not a special case to be
  patched — it is the incumbent to be beaten on a pre-registered gate family,
  exactly as META_LABEL_HUNT1 treated `b ≡ 1`.
- No scalar de-risk overlay is involved → the row-78 wall (§4.3
  environment-stability first stage; ICP 2026-11-08 p_S≈2e-06, F13F 2026-11-13
  p_first 1.59e-06) does **not** apply. The change is inside the book on the
  weight rule.
- Prior art audit of `campaign/results/DEAD_IDEAS.csv` (79 data rows, greps
  `hrp|hierarch|cluster|risk.?parity|inverse.?vol|min.?var|diversif|deflated|
  sortino|calmar|purged|combinatorial|objective`): **zero hits.** No allocation
  -rule row exists.

## 3. The honest hypothesis (and why it is not trivially false)

The champion's `relw` is the IS-SR **argmax** over a (shrink, brwt-cap) grid
(ITER20/22/61). Consequence, stated openly: **no allocation rule fitted on the
same IS window can beat the champion's IS-SR** — the champion is by
construction the feasible IS-SR maximum, and ITER22 recorded the book "sitting
at the corner of its own constraints."

Therefore the only non-trivial claim available is **out-of-sample robustness**:

> H1: A parameter-free, inversion-free allocation rule (HRP / risk parity)
> fitted on the same IS window gives up some IS-SR but overfits less, and
> delivers a higher OOS Sharpe than the IS-optimized champion.

This has a mechanism: the pool's energy block (brwt10/brwt7/brwt5) is
mutually +0.62..+0.84 correlated while the decorrelated sleeves are small, so
the IS-SR argmax must be re-solved on a near-singular, shrunk covariance —
an estimator whose error is concentrated in exactly the eigen-directions the
optimizer maximally exploits. HRP never inverts the covariance, which is the
known remedy (survey #9). ITER16/ITER15 already documented that the naive
SR^P rule *failed* because it was covariance-blind; the untested middle ground
is allocation that uses the correlation structure but not the inverse.

If H1 is false, that is a clean negative and the family is documented-closed.

## 4. Prerequisite: champion reconstruction GREEN (pre-seal)

`work/recon_check.py` (Path B, committed weights pinned, NAV-drift mechanics
replicated): max|new−old| = **6.870e-16**, weights maxdev 0.000e+00, PIN
SR 3.7844894672049048 / ann 0.23860978396835986 / MDD −0.03304849169440516,
turnover 4.1917 bp/yr, gross exactly 1.0. **GREEN.** (Path A full refit is
diagnostic only: 5.019e-10 weights dev from scipy SLSQP version drift.)

Consequence: any arm's book is compared against a book this host reproduces
bit-identically, so every dSR in the gate table is a genuine weight-vector
difference and not machinery noise.

## 5. Frozen inputs (verified 2026-11-26, pre-seal)

Champion daily `campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`
**a8ed233bd0f6fd5d** — 4806 rows, 2008-03-31..2026-08-28; IS (<2017-01-01)
2286 rows, OOS 2520 rows (2017-01-02..2026-08-28).
Committed relw `campaign/results/RAWEW13v2_IS_SR_weights.csv` **2b0f5fbc43113149**.

| sleeve | sha16 | committed relw | IS coverage |
|---|---|---|---|
| brwt10 | b0a0bd99338e2bb4 | 0.10698899419106099 | full |
| brwt7 | 680c5468856361c8 | 0.09857308412971368 | full |
| brwt5 | ca5151f346524469 | 0.11613852898225518 | full |
| C5ng | 3d2b80691ef7a448 | 0.15290004106783203 | full |
| C5ngsum | 0f572f6f8fea2c0d | 0.12709995893216800 | full (trunc ≤ 2026-08-24) |
| A5r2 | 7ec85336e7f7d00f | 0.026875082003004654 | 2009-09-18.. |
| a6r7 | e281e8c4cc5682fb | 0.09325158164297218 | full |
| QAxasts | c40d008ddbf7c579 | 0.05912117244154822 | full |
| carryv2 | 03f4d0e099da9759 | 0.02567372589478585 | full |
| dualmom | 7462a8dfa391b18f | 0.06685776568309926 | full |
| diescrack | 1b07ad09049b0b11 | 0.12652006503156019 | full |
| CFX4 | 0e448b301fba08c7 | 0.0 | **NONE** (starts 2019-09-10) |

Committed relw: sum 1.0000000000000002, max 0.15290004106783203
(= 0.9174 × the 2/13 = 0.15384615384615385 per-sleeve feasibility cap).

Champion's own top-3 drawdown episodes, computed from the pinned daily CSV
(pre-seal, no candidate involved) — depth / first-breach / trough / length:

1. −3.3048% 2023-12-28 / 2024-01-11 / 49 d
2. −3.2517% 2018-06-20 / 2018-06-25 / 16 d
3. −2.7620% 2026-03-10 / 2026-03-17 / 16 d

These are the G0 windows. (They coincide with the META_LABEL_HUNT1 E1/E2/E3
windows, which is expected: those windows were chosen as the champion's worst
episodes. They remain valid here because the arm is a *static* weight vector —
the stress episodes are properties of the sleeve panel, not of the champion's
weighting.)

Zero negative calendar years in 19 (2008–2026); adoption must preserve this.

## 6. What was NOT done (pre-measurement integrity)

- No candidate weight vector computed (no HRP linkage, no risk-parity solve,
  no alternative-objective solve, no water-fill).
- No candidate book built; no arm returned series touched.
- No gate statistic computed (no dSR, no control distribution).
- No hyper-parameter tuned. Every constant in the seal is a pre-existing
  champion invariant (2.0× cap, brwt 0.30, NG 0.28, CFX4 = 0, 6.4 bps,
  gear 1.0) or a literature default frozen below.

## 7. Hazards

1. **In-sample / out-of-sample confusion (the decisive hazard).** See §3: a
   rule fitted on all 4806 rows can only prove "some vector beats the committed
   one", not "a rule works". The seal therefore fixes the IS window as the
   only fitting window and pre-commits the OOS gate.
2. **SLSQP version dependence** (ITER22/FINDINGS §2; Path A 5.019e-10): any
   optimizer-based arm is machine-dependent at ~1e-9. HRP is optimizer-free
   (linkage + bisection, no SLSQP), which is both a robustness claim and a
   portability advantage. The alternative-objective arm is optimizer-based and
   is therefore *diagnostic-only* at this seal.
3. **Multiplicity.** Searching allocation rules is a search over weight space;
   ITER30's 90-cell recipe sweep was rejected precisely on OOS police grounds.
   Mitigation: (a) exactly ONE primary candidate is declared at seal (HRP-IS),
   (b) a 200-draw random-feasible-vector null is a sealed gate (G6), (c) the
   G7 twin is inverse-volatility parity, HRP's natural degenerate cousin.
4. **Degeneracy.** On a near-singular block HRP can collapse toward
   inverse-variance or toward equal weight. Both are pre-empted: G7 catches
   inverse-vol, and a sealed divergence-from-EW rule catches equal-weight.
5. **Covariance-estimation window.** HRP on 1870 IS rows with 11 assets is
   well-posed (n/p > 170), unlike the Ledoit-Wolf shrinkage question — no
   hyper-parameter is introduced by this arm.
6. **COST.** A static vector still churns under NAV drift. Incremental cost vs
   champion is a sealed gate (G4/G5), not an assumption.
7. **CFX4** relw is pinned 0 by champion invariant (discredited vendor feed);
   every rule arm runs on k=11 with CFX4 = 0.
8. **NaN gaps** (A5r2 from 2009-09-18) → the IS fit uses complete-case rows;
   the book uses `fillna(0)` exactly as the champion does.
