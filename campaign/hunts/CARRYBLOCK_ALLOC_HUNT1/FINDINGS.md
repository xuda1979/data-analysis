# CARRYBLOCK_ALLOC_HUNT1 — carry-anchored re-allocation of the non-carry block

**Status: `CLOSED` — VALID but NEGATIVE.**
Run seal 2026-11-26. Measured after seal per campaign law #147/#148. This
document is the terminal verdict record; it adds no measurement beyond the
sealed run already in `work/arm_results.json`.

Source artifacts (all committed, sha-pinned at run):
- `debugprecommit` = `FINDINGS_PRECOMMIT.md` sha256 `da3b337118fa18ab0cd9e203f27f52e2f40a094865e5e5560f230694b7f2ff54`.
- `work/run_hunt.py` sha256 `4e73bc4283634f1a18235267069689844dd3a443727f78351d7557d9fa209aa0`.
- `work/arm_results.json` (all numbers below); `work/panel_check.json`; `work/run_stdout.txt`.

## 1. Hypothesis under test

Hold the entire return engine — the carry block
`{brwt10,brwt7,brwt5,C5ng,C5ngsum,diescrack}` — **bitwise at its committed
relative weights** (mass **0.7282206723345901**), and re-allocate only the
decorrelated block `D = {A5r2,a6r7,QAxasts,carryv2,dualmom}`
(mass **0.27177932766541013**) with an inversion-free rule. H1: the champion's
full-pool IS-SR argmax is a noisy function of carry-block covariance error, and
re-solving only the small D remainder can reduce estimation-error exposure OOS.

Primary gated arm **M = HRP** on the IS D panel (single linkage on
`sqrt(0.5(1-corr))` + IVP bisection). Twin **V = inverse-vol** (G7). Controls
D1 = equal-weight, D2 = seeded Dirichlet(1); diagnostics R = ERC/Spinu
(report-only), D3 = HRP on the full D panel (leakage diagnostic). Null
N = 200 seeded Dirichlet(1) draws on the D sub-simplex at fixed carry mass.

## 2. Validity gates (run is VALID)

| gate | result | note |
|---|---|---|
| G-1 identity | **6.870e-16** | vs champion CSV, <1e-12 → GREEN |
| I1 carry mass | **0.0 dev, all arms** | carry block held bitwise (M_C = 0.7282206723345901 exactly); no anchor leak |
| I2 CFX4 | 0.0 | discredited feed pinned out |
| I3 Σ weights | 1.0000000000000002 | simplex valid |
| G6 null discriminating | **PASS** | binding max OOS dSR **+0.104696** < +0.15; 0/200 draws ≥ threshold; secondary Dirichlet(20p) max +0.056479 |

G6 PASS means the null is discriminating — unlike WEIGHTRULE_HUNT1 (VOID), this
run is lawfully evaluable. DEGENERATE = **False** (max|u_M − 1/5| = 0.200000,
cap-bound at 0.40 on a6r7).

## 3. Gate table (sealed thresholds, fail-closed)

| gate | pass | value | threshold |
|---|---|---|---|
| G0 drawdown-window | **FAIL** | 0/3 windows better (E1 −0.033498, E2 −0.034010, E3 −0.028350 vs champ) | all windows |
| G1 OOS dSR | **FAIL** | **−0.073307** | ≥ +0.15 |
| G2 CAGR sacrifice | PASS | 0.1184 pp (M ann 23.7425% vs champ 23.8610%) | ≤ 0.5 pp |
| G3 MDD | PASS | −3.4010% vs −3.3048% (within +1 pp) | ≤ +1 pp |
| G4 incremental cost | PASS | ≈ −0.003 bp/yr (value −3.19e-05) | ≤ 0.5 pp |
| G5 max rolling-252 cost | PASS | 2.53e-06 | ≤ 75 bp |
| G6 null | PASS | max +0.104696 | < +0.15 |
| G7 anti-degeneration (M−V) | **FAIL** | **−0.032946** | ≥ +0.05 |

**VERDICT: NEGATIVE** — joined-FAIL set {G0, G1, G7}; required gates not all
passed.

## 4. Book comparison (full window SR / ann / MDD · IS SR / OOS SR)

| arm | full SR | full ann | full MDD | IS SR | OOS SR |
|---|---|---|---|---|---|
| champ | 3.784489 | 0.238610 | −0.033048 | 4.194839 | 3.657593 |
| **M (HRP)** | 3.684343 | 0.237425 | −0.034010 | 4.049265 | 3.584285 |
| V (inverse-vol) | 3.726387 | 0.237953 | −0.033468 | 4.108161 | 3.617231 |
| R (ERC) | 3.794564 | 0.239144 | −0.033251 | 4.171703 | 3.679798 |
| D1 (EW) | **3.794565** | 0.239144 | −0.033251 | 4.171703 | 3.679799 |
| D2 (random) | 3.794299 | 0.239692 | −0.033700 | 4.117070 | 3.694160 |
| D3 (HRP full) | 3.717095 | 0.237689 | −0.033852 | 4.109965 | 3.603624 |

## 5. Interpretation (why NEGATIVE)

1. **HRP on the D block is dominated by naive equal weight on the same block**
   (M full SR 3.684 < D1 3.795). The estimation error of fitting HRP on 5
   near-uncorrelated sleeves (mean off-diagonal |corr| 0.1197) costs more than
   it gains versus simply equal-weighting them.
2. **The movable lever is too small.** The D block is only 0.2718 of mass;
   even the best sub-block rule (D1/R ≈ 3.7946) clears the champion by just
   +0.010 SR — far short of the +0.15 OOS dSR G1 bar.
3. **IS-fit weighting is worse OOS than a leakage-fit one.** D3 (HRP on the
   full complete-case D panel, which peeks) beats M by +0.0897 SR, confirming
   that IS estimation error on the 5-sleeve D block is the binding cost.
4. Report-only: M's rolling-252 SR min 1.6080; M's OOS dSR rank **197/200**
   among null draws (the realized arms sit well inside the null, consistent
   with no capturable edge); brwt share M 0.321701 == champ 0.321701 (pinned);
   realized carry NAV share mean 0.8988 (min 0.7282 / max 0.9721) via drift.

## 6. Disclosure (seal 7)

Four pre-measurement crashes were repaired and disclosed per seal 7 with **no
gate statistic existing beforehand**: tuple key on Series; leaves-order int32
(×2); missing `invariants` key. Post-run sha16 unchanged for all 12 sleeves;
champion `a8ed233bd0f6fd5d` exact.

## 7. Scope of closure

Closes **this configuration only**: HRP / ERC / equal-weight / inverse-vol
re-allocation of the 5-sleeve decorrelated block D at this fixed carry mass
(0.7282) on the IS panel 2009-09-18..2016-12-30. The carry block was never
movable here by construction; this is a rule change on existing on-disk data,
not a new data axis. Recorded in `campaign/results/DEAD_IDEAS.csv` row 82
(status `dead`).
