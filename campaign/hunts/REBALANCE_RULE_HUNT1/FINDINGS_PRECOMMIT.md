# REBALANCE_RULE_HUNT1 — In-book rebalance-tilt (NAV-drift mixer power) family

**Status: SEALED — pre-registration written BEFORE any measurement.**
Seal date: 2026-11-27. Champion of record: RAWEW13v2 WEIGHTED @ gear 1.0 (ITER61 DDCON).
Commit parent: ce58d96 (META_LABEL_HUNT2 NEGATIVE).

## §1 Objective and law audit

Operator objective (root): "use all kinds of novel research and data ideas to improve the
champion significantly." Current operator sub-objective (ITER20/21 adoption): **maximise
Sharpe ratio subject to ann ≥ 20 %, gross ≤ 1.0** (gear 1.0 canonical).

Campaign law #147/#148: a lawful hunt is a NEW data axis OR a RULE CHANGE on existing
on-disk data, pre-registered/sealed BEFORE measurement; a NEGATIVE verdict appends to
`campaign/results/DEAD_IDEAS.csv`.

**Seam audit (M2).** DEAD_IDEAS rows 1–82 contain NO rebalance-mechanics / constant-mix /
no-trade-band / drift-memory row (verified by grep: the only `drift` hits are *alpha*-drift
evidence inside unrelated hunts). `campaign/hunts/REBALANCE_RULE_HUNT1/` existed only as an
empty `work/` directory (no seal, no runner — nothing in flight to reconcile).
`campaign/agents/chief/coord/ITER15_WEIGHTOPT/work/mixing.py` scanned the ancestor of this
seam (additive `rho` ∈ [0,1], rho=1 canonical, rho=0 constant-mix) but ONLY at the retired
SR^P heuristic weights, at gear 1.6, under the retired ann-max criterion, and NEVER for
anti-drift (negative tilt). The current champion (DDCON IS max-Sharpe weights + brwt/NG
caps, gear 1.0, SR-max objective) has never had its drift-tilt **exponent** questioned, and
the anti-momentum region (p<0) is entirely untested. This hunt is therefore lawful and novel.

**Mechanism (the lever).** The champion's daily construction is exactly a multiplicative
NAV-drift tilt on top of the fitted weights:
        w_i(t) ∝ relw_i · x_{i,t},      x_{i,t} = nav_i(t-1) / mean_j nav_j(t-1),
with `nav` the T+1-causal NAV (`(1+r).cumprod().shift(1)`). The exponent on `x` is a free
rebalance rule that nobody has varied at this config. We parameterise the power tilt
        w_i(t) ∝ relw_i · (x_{i,t})^p ,
so **p = 1 is the champion exactly**, **p = 0 is constant-mix** (hold w ∝ relw fixed), and
**p < 0 is anti-drift** (tilt AGAINST in-book winners). Row-normalisation to ΣK, gross
scaling, cost (FULL |dW| @ 6.4 bps) and margin are IDENTICAL to the champion for every p.

## §2 Frozen inputs (sha16 = first 16 hex of sha256; verified at run time, fail-closed)

| key | sha16 | path |
|---|---|---|
| baseline_daily | a8ed233bd0f6fd5d | campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv |
| weights | 2b0f5fbc43113149 | campaign/results/RAWEW13v2_IS_SR_weights.csv |
| brwt10 | b0a0bd99338e2bb4 | campaign/agents/chief/coord/CAMP_COST/sleeves/brwt10_2000__costfix.csv |
| brwt7 | 680c5468856361c8 | campaign/agents/chief/coord/CAMP_COST/sleeves/brwt7__costfix.csv |
| brwt5 | ca5151f346524469 | campaign/agents/chief/coord/CAMP_COST/sleeves/brwt5__costfix.csv |
| C5ng | 3d2b80691ef7a448 | campaign/agents/E1_20yspan/sleeves/E1_C5ng_weekday_prem.csv |
| C5ngsum | 0f572f6f8fea2c0d | campaign/agents/E1_20yspan/sleeves/E1_C5ng_summer_weekday.csv |
| A5r2 | 7ec85336e7f7d00f | campaign/agents/A5_vol_cond/sleeves/A5_r2_contango_rateshock__vt024.csv |
| a6r7 | e281e8c4cc5682fb | campaign/agents/E1_20yspan/sleeves/E1_a6r7_bond2y_trend_1990.csv |
| QAxasts | c40d008ddbf7c579 | campaign/agents/E1_20yspan/sleeves/E1_QAxasts_tsmom189__vt015.csv |
| carryv2 | 03f4d0e099da9759 | campaign/agents/E1_20yspan/sleeves/E1_carryv2_GLD_2006.csv |
| dualmom | 7462a8dfa391b18f | campaign/agents/A3_xs_quality/sleeves/QA_dualmom_band121.csv |
| diescrack | 1b07ad09049b0b11 | campaign/agents/loop_team/HUNT_BASIS2/sleeves/diescrack_L40Z20_net.csv |
| CFX4 | 0e448b301fba08c7 | campaign/agents/loop_team/HUNT_CARRYFX/sleeves/CFX4_DTF21_63_raw_daily.csv |

(These 12 sha16 match the META_LABEL_HUNT2 §2 pin table — the same frozen sleeve set.)

## §3 Baseline and metric conventions (sealed)

- Window 2008-03-31 .. 2026-08-28; C5ngsum truncated ≤ 2026-08-24 (ITER61 sealed vintage);
  `dropna` per sleeve; builder `VINTAGE_END` honoured. CFX4 pinned relw = 0 (never live).
- IS = index < 2017-01-01; OOS = index ≥ 2017-01-01.
- SR = mean/std(ddof=1)·√252; CAGR = exp(252·mean(ln(1+r)))−1; MDD = min(NAV/cummax−1).
- Champion pins (must reproduce under G−1): SR 3.7844894672049048, ann 0.23860978396835986,
  MDD −0.03304849169440516.
- Book mechanics: identical to `rawew13v2_build.build()` Path-B pinned-weight branch
  (relw SUPPLIED, never refit), EXCEPT the drift term is `x^p` instead of `x`. gear=1.0 ⇒
  margin term = 0. Costs FULL |dW|·BPS/1e4 with BPS=6.4.

## §4 Frozen methodology

### §4.1 Tilt family (pre-registered grid — no post-seal additions)
    P_GRID = [ 0.00, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50, 2.00, -0.50, -1.00 ]
- p=0.00 = constant-mix (zero-information tilt); p=1.00 = champion (identity); p>1 =
  amplified in-book relative momentum; p<0 = anti-momentum (mean-reversion within book).
- For each p the book is `d2 = (x)^p * relw`, row-normalised to ΣK, `Wg=d2*(gear/K)`,
  port, to, net — exactly the champion arithmetic with x replaced by x^p. x>0 always.

### §4.2 Arms
- **M1 (primary treatment)** = the p in P_GRID that **maximises IS SR** subject to
  IS ann ≥ 20 %, IS MDD ≥ −6 %, and 0 IS negative years (pre-committed selection rule,
  IS-only ⇒ leak-free; may legitimately return p=1.00).
- **M2 (secondary treatment, report + gates)** = the same rule applied over **{p ∈ P_GRID :
  p ≠ 1.00}** (forces the best *non-champion* tilt; answers "is ANY other tilt better").
- **P (placebo control, G6)** = time-reversed drift: `x` replaced by `x_{T+1−t}` per sleeve
  (full series reversal over the grid) at the M1-selected p — destroys causal drift
  direction while preserving cross-sectional magnitude.
- **N (iid control, G6)** = per-day random re-assignment of the 12 cross-sectional `x^p`
  values across sleeves (same multiset of tilted weights, wrong sleeve↔momentum mapping),
  seed 20261127, at the M1-selected p.
- **V (twin / anti-degeneration, G7)** = constant-mix p=0.00 book (zero-information tilt):
  G7 tests whether M1 beats the *no-drift-information* book, i.e. whether ANY drift tilt
  earns its keep versus merely holding relw fixed.

### §4.3 Gates (fail-closed; applied to M1 as primary; M2 gates reported alongside)
- **G−1 identity**: p=1.00 book vs champion CSV max|Δ| < 1e-12 → else INVALID, exit 1.
- **G0** drawdown-window pre-screen — stricter of M1 vs champion daily-net cumulative sum in
  ≥1 of 3 windows: E1 2023-12-28..2024-01-11, E2 2018-06-20..2018-06-25,
  E3 2026-03-10..2026-03-17 (strict >).
- **G1** OOS dSR(M1) = OOS SR(M1) − OOS SR(champ) ≥ +0.15.
- **G2** CAGR sacrifice = champ full ann − M1 full ann ≤ 0.5 pp (0.005).
- **G3** MDD(M1) full ≥ champ full MDD − 1 pp (i.e. no worse than 1 pp deeper).
- **G4** incremental cost ≤ 50 bp/yr: (mean(to_M1) − mean(to_champ))·252·6.4.
- **G5** max rolling-252 incremental cost ≤ 75 bp.
- **G6** discrimination: OOS dSR(P) < +0.15 AND OOS dSR(N) < +0.15 (both controls must fail
  the +0.15 bar for the run to be VALID).
- **G7** anti-degeneration: OOS dSR(M1 − V) ≥ +0.05 (M1 must beat the constant-mix twin).
- **PASS** iff G0∧G1∧G2∧G3∧G4∧G5∧G6∧G7 all true.
- The SAME gates are reported for M2. The run's headline verdict is M1's; M2 is reported.

### §4.4 Disclosures / limitations
- **G2 kept conservative (≤0.5 pp ann sacrifice)** per the sealed convention used in all 82
  DEAD_IDEAS rows — NOT relaxed to the operator's 20 % floor. Consequence: a constant-mix or
  strong-tilt book that buys SR by sacrificing >0.5 pp ann (ITER15 found rho=0 traded
  ~5.8 pp ann for SR at gear 1.6) will FAIL G2 here and be reported as family EVIDENCE, not a
  gate PASS. Any such book would require a SEPARATE operator-signed policy pre-registration
  (ann-floor-feasible SR-max), which this hunt does not claim.
- Multiple-comparison family size = 10 (report-only): the +0.15 OOS-dSR bar is large vs the
  champion's OOS sampling error; a Bonferroni-style note is reported but G1 is not adjusted
  (kept comparable to the sealed family).
- Drift tilt is a within-book rebalance rule on existing on-disk sleeve returns; no new data.

## §5 Report-only (no gate weight)
Full P_GRID table of full/OOS/IS SR, ann, MDD, turnover per p; family-dominance count
(# p with OOS dSR ≥ +0.15 AND G2 pass); per-sleeve realized mean weight share at M1 vs champ;
yearly returns M1 vs champ; activity = fraction of sleeve-days with |w_tilt/w_champ − 1|>0.01.

## §6 Seal immutability
`work/run_hunt.py` asserts `sha256(FINDINGS_PRECOMMIT.md) == SEAL_SHA256` before measuring
(exit 2 on drift) and prints its own sha256 at execution. Order of operations: run-time pin
verification (exit 1) → seal hash check (exit 2) → G−1 identity (exit 1) → arms → gates →
`work/arm_results.json` + `work/run_stdout.txt`.

## §7 Reproducibility
Single frozen run: `.venv/bin/python campaign/hunts/REBALANCE_RULE_HUNT1/work/run_hunt.py`.
N seed 20261127. Identity threshold 1e-12. No hyperparameter may change post-seal.
