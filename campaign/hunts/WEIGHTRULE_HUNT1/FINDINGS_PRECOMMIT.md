# FINDINGS PRECOMMIT — WEIGHTRULE_HUNT1 (allocation-RULE change: HRP vs the IS-SR argmax)

Date sealed: 2026-11-26. This document is committed BEFORE any candidate weight
vector, book, arm series, or gate statistic is computed. Every rule constant,
arm definition and threshold below is frozen at seal. No peeking, no re-tuning
after the arms run. Discovery record: `DISCOVERY.md` (same date, same seal).

## 1. Objective and law audit

Test **hierarchical risk parity** (López de Prado 2016; survey #6, lineage
mlfinlab `clustering/`, `networks/{mst,pmfg}.py`, ml4t 17/06, mlfinlab ch16) as
an **allocation-rule replacement** on the champion's verified 12-sleeve pool:
the rule that maps the IS return panel to relative weights becomes HRP instead
of the shrunk-covariance long-only max-Sharpe SLSQP fit. The champion of record
is the incumbent weight vector; the book mechanics downstream of `relw` are
unchanged.

- Lawful under campaign rules #147/#148 as a **rule change** (weight-rule
  family precedent: ITER15/20/21/61 shipped as champion). NOT a scalar de-risk
  overlay → the row-78 §4.3 environment-stability first stage does not apply
  (it closes scalar overlays; this is a static in-book weight vector).
- Prior art: `campaign/results/DEAD_IDEAS.csv` rows 1–80 audited at discovery
  for `hrp|hierarch|cluster|risk.?parity|inverse.?vol|min.?var|diversif|
  deflated|sortino|calmar|purged|combinatorial|objective` → **zero hits**.
- The measured-closed frontier covers nine axes (gear, weight grid, grid edges,
  census/data, ledger, credit, covariance-target, recipe sweep, sleeve-level).
  All nine vary *hyper-parameters of one estimator*; **the estimator has never
  been varied**. HRP is a different estimator class (inversion-free).
- H1 as stated in `DISCOVERY.md` §3: the champion is the feasible IS-SR argmax
  by construction, so the only non-trivial testable claim is OOS robustness —
  a parameter-free rule gives up IS-SR but overfits less. An all-rows fit could
  only prove "some vector beats the committed one", which is why §4.6 fixes IS
  as the only fitting window and pre-commits the OOS gate.

## 2. Frozen data (sha16 pins, asserted at run time, pre and post)

Champion daily `campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`
**a8ed233bd0f6fd5d** (4806 rows, 2008-03-31..2026-08-28). Committed relw
`campaign/results/RAWEW13v2_IS_SR_weights.csv` **2b0f5fbc43113149**.

| sleeve | sha16 | committed relw | first live row |
|---|---|---|---|
| brwt10 | b0a0bd99338e2bb4 | 0.10698899419106099 | full |
| brwt7 | 680c5468856361c8 | 0.09857308412971368 | full |
| brwt5 | ca5151f346524469 | 0.11613852898225518 | full |
| C5ng | 3d2b80691ef7a448 | 0.15290004106783203 | full |
| C5ngsum | 0f572f6f8fea2c0d | 0.12709995893216800 | full (trunc ≤ 2026-08-24) |
| A5r2 | 7ec85336e7f7d00f | 0.026875082003004654 | 2009-09-18 |
| a6r7 | e281e8c4cc5682fb | 0.09325158164297218 | full |
| QAxasts | c40d008ddbf7c579 | 0.05912117244154822 | full |
| carryv2 | 03f4d0e099da9759 | 0.02567372589478585 | full |
| dualmom | 7462a8dfa391b18f | 0.06685776568309926 | full |
| diescrack | 1b07ad09049b0b11 | 0.12652006503156019 | full |
| CFX4 | 0e448b301fba08c7 | 0.0 | NONE (2019-09-10..) |

Committed relw sum 1.0000000000000002, max 0.15290004106783203. No other data
enters; every input to every arm is these files.

## 3. Pinned baseline and metric conventions

Champion PIN: SR **3.7844894672049048**, CAGR **0.23860978396835986**,
MDD **−0.03304849169440516**, 0 negative calendar years of 19 (2008–2026).
KW-sealed conventions (KW_TERMPREMIA_HUNT1 precommit §3):
SR = mean/std(ddof=1)·√252; CAGR = exp(252·mean(ln(1+r)))−1;
MDD = min(NAV/cummax−1). *Explicitly NOT* `prod**(252/n)−1`, which is the
ITER31 helper form and is not the campaign's sealed convention.
Windows: IS `< 2017-01-01` (2286 champion rows, IS SR 4.194838666184767);
OOS `2017-01-02..2026-08-28` (2520 rows, OOS SR 3.657592531632032).
Mechanics: NAV-drift T+1 causal weighting, row-normalized to gross 1.0;
cost = FULL |dW| at 6.4 bps one-side; margin 0 at gear 1.0; champion turnover
4.1917 bp/yr (recon Path B).

G0 windows — the champion's own top-3 drawdown episodes, computed from the
pinned daily CSV pre-seal (no candidate involved):
E1 2023-12-28..2024-01-11 (−3.3048% peak-to-trough, 49 d);
E2 2018-06-20..2018-06-25 (−3.2517%, 16 d);
E3 2026-03-10..2026-03-17 (−2.7620%, 16 d).

## 4. Frozen methodology

### 4.1 Data prep
Load the 12 sleeves via canonical builder `PATHS` (C5ngsum truncated
≤ 2026-08-24); window 2008-03-31..2026-08-28 via `VINTAGE_END`. Sleeves with
zero IS observations are dropped: `have` = the 11 non-CFX4 sleeves, in
`B.NAMES` order. CFX4 is pinned 0 in every arm by champion invariant
(discredited vendor feed, ITER14/17).

### 4.2 Fitting panel (the ONLY window any rule may see)
`X = isr[have].dropna()` where `isr = df[df.index < 2017-01-01]` — complete-case
IS rows. Verified count: **1809 rows, 2009-09-18..2016-12-30** (`n/p = 164`).
(Correction to `DISCOVERY.md` §7 item 5, which quoted an estimate of 1870 before
the complete-case intersection was computed; 1809 is the verified figure.)
No OOS row contributes to any fitted quantity, in any arm.

### 4.3 Panel characterization (report-only, recorded at run time)
Mean off-diagonal |correlation| 0.075; brwt internal correlations 0.836 / 0.702
/ 0.823 (brwt10/brwt7, brwt10/brwt5, brwt7/brwt5); C5ng/C5ngsum 0.572;
annualized covariance condition number 86.1. This is the stated mechanism for
H1: an IS-SR argmax re-solved on a heavily-shrunk covariance whose dominant
eigen-direction is the brwt block maximally exploits estimation error, and HRP
never inverts the matrix.

### 4.4 The rule (HRP) — frozen exactly
1. `Sig = X.cov() * 252` (sample, ddof=1, annualized); `Corr = X.corr()`.
2. Distance `d_ij = sqrt(0.5*(1 − Corr_ij))`; condensed vector in `have` order.
3. `Z = scipy.cluster.hierarchy.linkage(condensed, method='single')`.
4. Order `ord = scipy.cluster.hierarchy.leaves_list(Z)`.
5. Recursive bisection over `ord`, cluster variance
   `V(idx) = ivp @ Sig[np.ix_(idx,idx)] @ ivp`, `ivp ∝ 1/diag(Sig)[idx]`:
   split each cluster into `ord[:n//2]` (left) and `ord[n//2:]` (right);
   `a = 1 − V_L/(V_L+V_R)` (a = 0.5 if `V_L+V_R <= 0`); multiply left by `a`,
   right by `1−a`; recurse until singletons.
6. Unprojected weight vector `w_raw` over `have` (sums to 1 by construction).
No hyper-parameter exists in this rule: no shrinkage, no window, no
regularizer, no optimizer, no initial point.

### 4.5 Feasibility projection PROJ (frozen; applied identically to every arm)
Champion invariants are re-imposed on any candidate vector, in this exact
order, deterministically:
1. `CFX4 = 0`.
2. `apply_brwt_cap(w, 0.30)` (canonical builder): pro-rata down-scale of the
   brwt block to share 0.30, excess pro-rata to non-block, CFX4 re-pinned 0.
3. `cap_block(w, NG_BLOCK, 0.28)` (canonical builder): same for C5ng/C5ngsum.
4. Per-sleeve feasibility cap `2/k = 0.18181818181818182` (k = 11), by
   deterministic water-fill iterated ≤ 200 times: for every sleeve above
   `cap + 1e-12`, clip it to `cap` and redistribute the excess pro-rata (by
   current weight) over receivers = sleeves **not** in `BRWT_BLOCK`, **not** in
   `NG_BLOCK`, **not** CFX4, and strictly below `cap − 1e-12`. Receivers are
   restricted to those two excluded blocks so steps 2–3 cannot be undone.
   No receiver → `RuntimeError` (fail closed).
5. Asserts: `|sum − 1| < 1e-12`; brwt block share ≤ 0.30 + 1e-9; NG block
   share ≤ 0.28 + 1e-9; `max(w) ≤ cap + 1e-9`; `w['CFX4'] == 0`.
Failure of any assert → the arm is recorded infeasible and fail-closed, never
silently repaired.
PROJ is disclosed as a **projection diagnostic**: both the unprojected and
projected vectors are reported, plus the total mass moved by projection.

### 4.6 Arms (single frozen run; exactly ONE primary candidate)

- **M (PRIMARY, one only)**: HRP fitted on the IS panel (§4.4) → PROJ.
  This is the sole candidate whose gates can promote.
- **V (G7 twin)**: inverse-volatility parity, `w_i ∝ 1/σ_i` with `σ_i` = the
  IS panel's annualized per-sleeve std → PROJ. HRP's natural degenerate cousin.
- **R (G6 null)**: 200 draws `w ~ Dirichlet(α=1_11)` over `have`, seed
  **20261126** (`np.random.default_rng`), each → PROJ → own book. The null is
  the control because a static vector has no time-varying signal to reverse
  (the META_LABEL P time-reversal control is inapplicable here — disclosed).
- **W (degeneracy reference, report-only)**: equal weight `1/11` over `have`
  → PROJ (identity at these invariants).
- **D1 (diagnostic, not gated)**: HRP on the FULL 4806-row complete-case
  panel — i.e. the leakage arm; reported only to quantify what the IS
  discipline costs. It can never promote.
- **D2 (diagnostic, not gated)**: alternative-objective SLSQP fit on the IS
  panel — Sortino (`mean/downside-std`, long-only, sum 1, cap 2/k, 3 starts,
  maxiter 800, ftol 1e-12) → PROJ. Optimizer-based, therefore machine-
  dependent at ~1e-9 (Path A precedent 5.019e-10) and diagnostic-only.

Book construction for every arm: the champion's NAV-drift machinery verbatim
(`nav.shift(1)`, row-normalize to gross `len(NAMES)`, `Wg = d2·gear/12`,
FULL |dW| at 6.4 bps, margin 0 at gear 1.0).

### 4.7 Identity check (run validity, fail-closed)
The committed weight vector through the same machinery must reproduce the
pinned champion daily CSV to `max|new−old| < 1e-12`, and all §2 sha16 pins must
match before and after the run. Provenance: `work/recon_check.py`,
`work/recon_stdout.txt`, GREEN 6.870e-16 pre-seal. Any mismatch → run INVALID,
nothing measured.

## 5. Sealed gates and decision rule

| gate | test | threshold |
|---|---|---|
| G-1 | identity: max\|book(committed relw) − champion CSV\| | < 1e-12 (fail-closed) |
| G0 | drawdown pre-screen: M cumulative > champion cumulative in E1, E2, E3 | ≥ 1 of 3 strictly better |
| G1 | OOS dSR = SR_M,OOS − SR_champ,OOS | ≥ +0.15 |
| G2 | full-window CAGR sacrifice vs champion (KW CAGR form) | ≤ 0.5 pp |
| G3 | full-window \|MDD_M\| | ≤ champion + 1 pp |
| G4 | incremental cost = (mean(to_M) − mean(to_champ))·252·6.4 bp | ≤ 50 bp/yr |
| G5 | max rolling-252 of incremental daily cost | ≤ 75 bp |
| G6 | validity: max over the 200 seeded null draws of OOS dSR_R | < +0.15 |
| G7 | anti-degeneration: OOS dSR_M − OOS dSR_V | ≥ +0.05 |

Sealed degeneracy rule (applied before gates are read): if
`max_i |w_M,i − 1/k| < 0.02`, M is **DEGENERATE** (indistinguishable from equal
weight) and the run is recorded NEGATIVE regardless of gate outcomes.

Report-only (never promote, never rescue): IS dSR (in-sample, inflated by
construction), unprojected vs projected vectors and mass moved by PROJ, W and
D1/D2 OOS dSR, per-year returns, rolling-252 SR minimum, empirical null rank of
M's OOS dSR (count of 200 draws ≥ M; a 0/200 count is reported but G6's
absolute threshold is the binding form), turnover decomposition, M's
stopped-mass analysis of the brwt block vs the champion's 0.3157.

**Sealed decision rule:** G-1 AND G0–G7 all pass AND M is not DEGENERATE →
POSITIVE candidate → promotion memo. Adoption is a separate operator round with
two additional requirements: full-window MDD **strictly shallower** than
−3.304849% (i.e. `MDD_M > −0.03304849169440516`) AND zero negative calendar
years preserved (19/19). ANY gate fail or DEGENERATE → NEGATIVE →
`campaign/results/DEAD_IDEAS.csv` row 81. If any null draw reaches +0.15 OOS
dSR (G6 fail) → gates non-discriminating → run INVALID, recorded NEGATIVE, no
promotion. If D1 (leakage arm) passes gates that M fails, that is recorded as
evidence *for* the overfitting hypothesis and does not promote anything.

## 6. Falsification criteria

- M fails G1 → HRP adds no OOS value over the IS-SR argmax at this config.
- M passes G1 but fails G7 → the edge is inverse-volatility, not hierarchical
  risk parity (degeneration).
- M passes G1 but fails G2 → the IS-SR sacrifice is not worth the OOS gain.
- M passes G1 but fails G0 → no drawdown-window mechanism presence.
- M passes G1 but fails G4/G5 → the value is consumed by churn.
- M is DEGENERATE → equal weight already delivers it; the rule family is not
  the finding.
- A null draw reaches G1 → gate family non-discriminating; result void.
- All gates pass but adoption requirements fail → candidate not promotable;
  recorded.

## 7. Budget and registry

Single frozen run `work/run_hunt.py` (sha256 recorded at execution, asserting
this file's sha256 unchanged — fail closed). Outputs `work/arm_results.json`,
`work/run_stdout.txt`. Pre-measurement crash → fix and re-run permissible
(F13F precedent); post-measurement → never. No hyper-parameter variants exist
to sweep: the rule has none (`DISCOVERY.md` §6). Registry:
`campaign/hunts/WEIGHTRULE_HUNT1/`. **DEAD_IDEAS row 81 reserved.**

## 8. Limitations disclosed at seal

1. One rule, one config, one fitting window. A NEGATIVE closes *this*
   configuration (HRP, single linkage, IS fit, this pool); a different linkage,
   a minimum-variance or max-diversification arm, or a walk-forward refit would
   need fresh pre-registration.
2. The champion is the feasible IS-SR argmax, so M *must* lose IS SR. IS dSR is
   therefore tautological evidence, reported for transparency only.
3. Sample covariance over 1809 rows / 11 assets is well-posed but not
   error-free; HRP is robust to covariance *inversion* error, not to covariance
   *level* error.
4. Single linkage is known to produce chained dendrograms (mlfinlab default and
   what is frozen here); an average/ward linkage would be a different arm.
5. The projection PROJ (§4.5) can bind and therefore partially determines the
   candidate; unprojected results are reported alongside so the projection's
   contribution is visible.
6. The null is Dirichlet(1) on the 11-sleeve simplex after projection — uniform
   by construction, not a posterior over plausible rules. It tests luck, not
   "the space of reasonable allocation rules".
7. D2's optimizer path may drift ~1e-9 across scipy versions; it is
   diagnostic-only for that reason, and no gate depends on it.
8. OOS 2017–2026 overlaps the economic regime era of IS 2009–2016; a positive
   is evidence of robustness in this era, not a universal claim.
9. The G0 windows are the champion's worst episodes, so a static vector's
   advantage there is partly mechanical (it holds less of whatever fell).
10. Cost gates assume the champion's 6.4 bps one-side rate; a genuinely
    different sleeve mix could face different real-world costs, untested here.

## 9. Provenance

- sha16 pins and window counts: re-verified on this host 2026-11-26
  (champion a8ed233bd0f6fd5d, weights 2b0f5fbc43113149, 12 sleeve hashes
  matching `DISCOVERY.md` §5 exactly; IS 2286 / OOS 2520; IS SR 4.194839,
  OOS SR 3.657593; 0/19 negative years).
- Reconstruction GREEN: `work/recon_check.py`, `work/recon_stdout.txt`
  (Path B 6.870e-16, weights maxdev 0.000e+00).
- Canonical builder: `campaign/scripts/rawew13v2_build.py` (importlib; the ONLY
  patch is `mod.ROOT` → this machine). Reused helpers: `apply_brwt_cap`,
  `cap_block`.
- Environment: repo `.venv` Python 3.12.16, numpy 2.5.4, pandas 3.1.0,
  scipy 1.18.1.

Sealed: 2026-11-26, BEFORE any HRP linkage, projection, arm book or gate
statistic was computed. All rules, arms and thresholds above are frozen.

## 10. Amendments (pre-measurement only, disclosed)

**A1 — PROJ step-2/3 composition (2026-11-26, BEFORE any gate statistic).**
The first execution of `work/run_hunt.py` reached the D2 arm and raised
`AssertionError: PROJ brwt share`. Cause, diagnosed without reading any gate:
§4.5 steps 2–3 apply the canonical builder's two cap passes once, in order, and
`cap_block(NG)` redistributes its excess pro-rata over *every* non-NG sleeve —
including the brwt block — which pushes brwt back above 0.30. The champion's own
committed brwt share is 0.3157 for exactly this reason, so a single pass cannot
satisfy the §4.5 step-5 brwt assert. Fix: iterate steps 2–3 to a fixpoint
(`max change < 1e-15`, ≤ 200 iters, else fail closed), then run the step-4
per-sleeve water-fill once. This makes the frozen **invariants** (step 5)
govern instead of the frozen *pass count*. No threshold, arm, window, null,
tolerance, or decision rule changed; no gate value existed at the time of the
change. The alternative (relaxing the brwt assert to 0.3157) was rejected as a
threshold change.

**A2 — §4.3 panel characterization figures.** Run-time recomputation on the
verified 1809-row panel gives mean off-diagonal |correlation| **0.1070** (seal
§4.3 quoted 0.075, which was computed over the pre-complete-case panel); brwt
pairwise correlations 0.836 / 0.702 / 0.823, C5ng/C5ngsum 0.572, annualized
condition number 86.1 all reproduce exactly. Report-only: no gate or arm
depends on these figures, and H1's mechanism claim (brwt block dominance) is
unchanged.

Amended seal sha256 recorded in `work/run_hunt.py` `SEAL_SHA256` and in
`work/arm_results.json`.
