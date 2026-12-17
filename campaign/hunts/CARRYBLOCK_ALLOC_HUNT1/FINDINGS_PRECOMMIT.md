# FINDINGS PRECOMMIT — CARRYBLOCK_ALLOC_HUNT1 (carry-anchored re-allocation of the non-carry sleeves)

Date sealed: 2026-11-26. This document is committed **BEFORE** any candidate weight
vector, book, arm series, or gate statistic is computed for this hunt. Every rule
constant, arm definition and threshold below is frozen at seal. No peeking, no
re-tuning after the arms run. Discovery record: `campaign/hunts/DISCOVERY.md`
(same date; §7 selects this hunt).

## 0. Reconciliation with DISCOVERY §7 lettering (disclosed at seal)

`DISCOVERY.md` §7 listed arms as "M = committed champion; V = inverse-vol; R =
risk-parity (ERC); W = HRP restricted to the non-carry block; D1/D2 = negative
controls (equal-weight and a seeded random point)". That lettering assigns `M` to
the incumbent, which cannot carry a `dSR vs champ` gate (it would be identically
zero). This seal therefore fixes the campaign-standard lettering, with every
DISCOVERY arm preserved:

| DISCOVERY §7 name | this seal | role |
|---|---|---|
| W = HRP on non-carry | **M** | PRIMARY, the only gated candidate |
| V = inverse-vol | **V** | G7 anti-degeneration twin |
| R = risk-parity (ERC) | **R** | report-only diagnostic |
| D1 = equal weight | **D1** | negative control, must NOT clear gates |
| D2 = seeded random point | **D2** | negative control, must NOT clear gates |
| (G6 null) | **N** | 200 seeded Dirichlet draws on the non-carry sub-simplex |
| (not in DISCOVERY) | **D3** | HRP on the FULL complete-case non-carry panel — leakage diagnostic, report-only |

No arm, gate, threshold or decision rule is added or removed by this mapping;
only the labels are made unambiguous so that `M` is the gated candidate.

## 1. Objective and law audit

Test whether re-allocating **only the decorrelated (non-carry) block** by an
inversion-free rule captures OOS robustness that the champion's IS-SR argmax
misses, while the energy/carry block — the entire return engine — is held
**bitwise at its committed relative weights**.

- Lawful under campaign rules #147/#148 as a **rule change on existing on-disk
  data**. It is not a new data axis (none is available; `DISCOVERY.md` §1–§2
  record measured-closed / NEW_DATA_UNAVAILABLE for the whole 87-axis manifest).
- Not a scalar de-risk overlay, so the row-78 §4.3 environment-stability first
  stage does not apply: the output is a static in-book weight vector.
- Successor mandate: `WEIGHTRULE_HUNT1/FINDINGS.md` §7, verbatim — "A variant
  that also repairs the CAGR tax (e.g. HRP on the non-carry sleeves with the
  champion's carry block held at committed weights) is the most obvious untested
  direction and is explicitly *not* covered by this seal."
- Prior art: `campaign/results/DEAD_IDEAS.csv` rows 1–80 contain no
  carry-anchored / block-restricted allocation entry. The two nearest neighbours
  are both full-pool re-allocations that paid a CAGR tax (row 79 META_LABEL
  1.185 pp; row 80 WEIGHTRULE/HRP 4.218 pp + INVALID_G6 null). Those taxes
  arise because full-pool rules move mass **into/out of** the carry block; this
  hunt forbids exactly that move by construction.

H1: the champion is the feasible full-pool IS-SR argmax, and that argmax is
solved on a heavily-shrunk near-singular covariance whose dominant
eigen-directions are the carry block's internal correlations. The argmax is
therefore a noisily-estimated function of the carry block's covariance error.
Holding the carry block fixed and re-solving only the 0.2718 remainder cannot
improve the engine, but it can (a) reduce estimation-error exposure and (b)
improve diversification inside a 5-sleeve block that the full-pool argmax
under-weights (A5r2 0.0269, carryv2 0.0257). H1 is testable only OOS, because M
gives up IS SR by construction.

## 2. Frozen data (sha16 pins, asserted at run time, pre and post)

Champion daily `campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`
**a8ed233bd0f6fd5d** (4806 rows, 2008-03-31..2026-08-28). Committed relw
`campaign/results/RAWEW13v2_IS_SR_weights.csv` **2b0f5fbc43113149**.

| sleeve | sha16 | committed relw | block |
|---|---|---|---|
| brwt10 | b0a0bd99338e2bb4 | 0.10698899419106099 | CARRY |
| brwt7 | 680c5468856361c8 | 0.09857308412971368 | CARRY |
| brwt5 | ca5151f346524469 | 0.11613852898225518 | CARRY |
| C5ng | 3d2b80691ef7a448 | 0.15290004106783203 | CARRY |
| C5ngsum | 0f572f6f8fea2c0d | 0.12709995893216800 | CARRY (trunc ≤ 2026-08-24) |
| diescrack | 1b07ad09049b0b11 | 0.12652006503156019 | CARRY |
| A5r2 | 7ec85336e7f7d00f | 0.026875082003004654 | DECORR |
| a6r7 | e281e8c4cc5682fb | 0.09325158164297218 | DECORR |
| QAxasts | c40d008ddbf7c579 | 0.05912117244154822 | DECORR |
| carryv2 | 03f4d0e099da9759 | 0.02567372589478585 | DECORR |
| dualmom | 7462a8dfa391b18f | 0.06685776568309926 | DECORR |
| CFX4 | 0e448b301fba08c7 | 0.0 | EXCLUDED (pinned 0) |

Committed relw sum **1.0000000000000002**, max 0.15290004106783203.
Frozen block masses (computed from the committed file on this host, 2026-11-26):

- CARRY block mass `M_C` = **0.7282206723345901** (brwt10+brwt7+brwt5+C5ng+
  C5ngsum+diescrack).
- Sub-check: brwt-only = **0.32170060730302985** — **above** the builder's
  `W_BRWT_CAP = 0.30`. This is why the champion's own brwt share is 0.3157 in the
  WEIGHTRULE diagnostic and why **`WEIGHTRULE_HUNT1.proj()` may not be reused
  here**: it would force brwt ≤ 0.30 and thereby move the pinned block,
  silently converting this hunt into a full re-allocation. §4.5 defines a
  carry-anchoring projection instead and asserts the block is untouched.
- DECORR block mass `M_D` = **0.27177932766541013** (= 1 − M_C to 1 ulp).
- Committed DECORR internal proportions: A5r2 **0.0988856740277568**, a6r7
  **0.34311506487268595**, QAxasts **0.21753373573111787**, carryv2
  **0.0944653374313774**, dualmom **0.24600018793706205**.

No other data enters; every input to every arm is these files.

## 3. Pinned baseline and metric conventions

Champion PIN: SR **3.7844894672049048**, CAGR **0.23860978396835986**, MDD
**−0.03304849169440516**, 0 negative calendar years of 19 (2008–2026), gross 1.0
exact, turnover 4.1917 bp/yr.

Conventions (identical to `WEIGHTRULE_HUNT1` §3, KW-sealed): SR =
mean/std(ddof=1)·√252 on **daily** returns; CAGR = exp(252·mean(ln(1+r)))−1;
MDD = min(NAV/cummax−1). Frequency mixing is forbidden: no arm or gate value may
be computed on monthly-aggregated series. Windows: IS `< 2017-01-01`; OOS
`2017-01-02..2026-08-28`.

Mechanics: NAV-drift T+1 causal weighting, row-normalized to gross 1.0;
cost = FULL |dW| at 6.4 bps one-side; margin 0 at gear 1.0.

G0 windows — the champion's own top-3 drawdown episodes (frozen, computed from
the pinned daily CSV pre-seal, no candidate involved):
E1 `2023-12-28..2024-01-11` (−3.3048% peak-to-trough, 49 d);
E2 `2018-06-20..2018-06-25` (−3.2517%, 16 d);
E3 `2026-03-10..2026-03-17` (−2.7620%, 16 d).

## 4. Frozen methodology

### 4.1 Data prep
Load the 12 sleeves via the canonical builder `PATHS` (C5ngsum truncated ≤
2026-08-24), window 2008-03-31..2026-08-28 via `VINTAGE_END`, exactly as
`WEIGHTRULE_HUNT1.pinned_build` does. `C = (brwt10, brwt7, brwt5, C5ng,
C5ngsum, diescrack)`; `D = (A5r2, a6r7, QAxasts, carryv2, dualmom)`; CFX4 is 0
in every arm.

### 4.2 Fitting panel (the ONLY window any rule may see)
`Xd = df[df.index < 2017-01-01][D].dropna()` — complete-case IS rows over the
five decorrelated sleeves. Verified count on this host: **1819 rows,
2009-09-18..2016-12-30** (`n/p = 364`). Fail closed if the count deviates.
No OOS row contributes to any fitted quantity in any arm. (Reference only,
reported: the 11-sleeve complete-case panel is 1809 rows, same span.)

### 4.3 Panel characterization (report only, recorded at run time)
Mean off-diagonal |correlation| **0.11967535611440609**; annualized covariance
condition number **29.322281859248523**; annualized per-sleeve vol A5r2 0.2150,
a6r7 0.0436, QAxasts 0.1549, carryv2 0.0696, dualmom 0.1142.
Correlation matrix (Xd): A5r2/dualmom **0.560**, A5r2/a6r7 **−0.218**,
a6r7/dualmom **−0.227**, all others |·| ≤ 0.076.
Mechanism note: the decorrelated block is NOT correlation-free — it contains one
strong pair (A5r2/dualmom 0.560) and two strong negatives (A5r2/a6r7,
a6r7/dualmom), so a covariance-inverting rule (ERC) and an inversion-free rule
(HRP) can differ materially here, and the committed proportions (a6r7 34% of the
block at 4.4% vol) are far from equal-risk. These are report-only facts; no gate
depends on them.

### 4.4 Rules — frozen exactly
All rules produce a 5-vector `u` on the decorrelated simplex, then pass through
§4.5. No rule sees a carry sleeve's return series and none sees any OOS row.

1. **M — HRP on D (primary).** Verbatim `WEIGHTRULE_HUNT1.hrp_weights`
   algorithm, applied to `Xd`: `Sig = Xd.cov()*252`, `Corr = Xd.corr()`,
   `d_ij = sqrt(0.5*(1−Corr_ij))`, `linkage(d, 'single')`, `leaves_list`,
   recursive bisection with inverse-variance-portfolio cluster variance,
   `a = 1 − V_L/(V_L+V_R)` (0.5 if `V_L+V_R ≤ 0`). No hyper-parameter.
2. **V — inverse-vol twin (G7).** `u_i ∝ 1/σ_i`, `σ_i` = annualized IS std of
   `Xd` column `i`.
3. **R — equal risk contribution on D (report-only).** Spinu convex form:
   `min_w 0.5·wᵀΣw − (1/5)·Σ ln w_i`, `Σ = Xd.cov()`, `w > 0`, SLSQP,
   maxiter 800, ftol 1e-12, start `1/5`, then `u = w/Σw`. Optimizer path →
   machine-dependent ~1e-9 (Path A precedent 5.019e-10); **diagnostic only, no
   gate reads R.**
4. **D1 — equal weight on D (negative control).** `u = 1/5`.
5. **D2 — one seeded random point on the D simplex (negative control).**
   `u ~ Dirichlet(1_5)`, `np.random.default_rng(20261127)`, first draw only.
6. **D3 — HRP on the FULL complete-case D panel (leakage diagnostic).**
   `Xdf = df[D].dropna()` (all rows 2008-03-31..2026-08-28); HRP as in (1);
   report-only, can never promote.
7. **N — G6 null.** 200 draws `u ~ Dirichlet(1_5)`, `rng =
   np.random.default_rng(20261126)`, `size=200`, each through §4.5 → own book.
   Binding form is the **uniform** draw (parameter-free; the direct restriction
   of `WEIGHTRULE_HUNT1`'s full-simplex null to the block). A **secondary,
   report-only** null uses `Dirichlet(20·p_committed)` (mean = committed
   proportions) to characterize how much of any null spread is "near the
   incumbent". The secondary null may **never** be substituted for the binding
   one after measurement.

### 4.5 Carry-anchoring projection PROJ_B (frozen; applied identically to every arm)
Given a raw 5-vector `u_raw` on D, deterministically:
1. Clip negatives to 0 (`u = max(u_raw, 0)`).
2. If `Σu ≤ 0` → `RuntimeError` (fail closed). Renormalize `u ← u/Σu`.
3. Per-sleeve block cap `c = 2/5 = 0.4` **in units of block mass** (i.e. a
   sleeve may not exceed 40% of `M_D`), by deterministic water-fill iterated
   ≤ 200 times: sleeves above `c + 1e-12` clipped to `c`, excess redistributed
   pro-rata over sleeves strictly below `c − 1e-12`; no receiver → fail closed.
   (The committed vector satisfies this: max block share 0.34312.)
4. Assemble the full 12-vector: `w[n] = committed[n]` for `n ∈ C`;
   `w[n] = M_D·u[n]` for `n ∈ D`; `w['CFX4'] = 0`.
5. Asserts (fail closed, arm recorded infeasible, never silently repaired):
   `|Σw − 1| < 1e-12`; **`max_n∈C |w[n] − committed[n]| == 0.0` exactly**
   (bitwise: the carry block is assigned, never computed);
   `|Σ_{n∈D} w[n] − M_D| < 1e-12`; `max_{n∈D} u[n] ≤ 0.4 + 1e-9`;
   `w['CFX4'] == 0`.
6. Reported for every arm: `u_raw`, `u` (post-cap), and `0.5·Σ|u − u_raw|`
   (block-internal mass moved by the cap) — so the projection's contribution is
   visible. No `W_BRWT_CAP` / `W_NG_CAP` pass is applied: they are champion
   invariants of the *full-pool* problem and would move the pinned block (§2).

### 4.6 Book construction
The champion's NAV-drift machinery verbatim: `nav = (1+df.fillna(0)).cumprod()
.shift(1).fillna(1)`, `d2 = nav/nav.mean(axis=1)·relw`, `d2 = d2/d2.sum(axis=1)
·12`, `Wg = d2·(GEAR/12)`, `port = Σ df·Wg`, cost `= |ΔWg| sum · 6.4 bps`,
margin 0 at gear 1.0. Unchanged for every arm, including the champion baseline.

### 4.7 Identity check (run validity, fail-closed)
The committed weight vector through this machinery must reproduce the pinned
champion daily CSV to `max|new−old| < 1e-12`; PIN SR/ann/MDD must match to
1e-9; all §2 sha16 pins must match before **and** after the run.
Provenance: `GOAL100` recon Path B GREEN 6.870e-16 (pre-seal). Any mismatch →
run INVALID, nothing measured.

### 4.8 Structural invariants (independent of the gates)
- I1: `Σ_{n∈C} relw[n] == M_C` in **every** arm and in the champion baseline —
  asserted to 1e-15 by construction of §4.5 step 4 and re-verified post-hoc.
- I2: `w['CFX4'] == 0` in every arm.
- I3: every arm's relw sums to 1 within 1e-12.
Breach of I1/I2/I3 → run INVALID (fail closed). I1 is the structural claim of
this hunt: the return engine is untouched.

## 5. Sealed gates and decision rule

| gate | test | threshold |
|---|---|---|
| G-1 | identity: max\|book(committed relw) − champion CSV\| | < 1e-12 (fail-closed) |
| G0 | drawdown pre-screen: M cumulative > champion cumulative in E1, E2, E3 | ≥ 1 of 3 strictly better |
| G1 | OOS dSR = SR_M,OOS − SR_champ,OOS | ≥ +0.15 |
| G2 | full-window CAGR sacrifice vs champion | ≤ 0.5 pp |
| G3 | full-window \|MDD_M\| | ≤ \|MDD_champ\| + 1 pp |
| G4 | incremental cost = (mean(to_M) − mean(to_champ))·252·6.4 bp | ≤ 50 bp/yr |
| G5 | max rolling-252 of incremental daily cost | ≤ 75 bp |
| G6 | validity: max over the 200 binding null draws of OOS dSR_N | < +0.15 |
| G7 | anti-degeneration: OOS dSR_M − OOS dSR_V | ≥ +0.05 |

Sealed degeneracy rule (applied before gates are read): if
`max_{n∈D} |u_M,n − 1/5| < 0.02`, M is **DEGENERATE** (indistinguishable from
equal weight inside the block) → recorded NEGATIVE regardless of gates.

**G2 is expected to hold by construction** (the engine is pinned; only 0.2718
of mass moves) and is retained as a **live** check: a G2 breach means the
carry anchoring failed, so the verdict is `INVALID_ANCHOR_LEAK` (not merely
NEGATIVE), and it is recorded as a defect in this hunt's implementation.

Report-only (never promote, never rescue): IS dSR (tautologically negative for a
non-argmax rule), `u_raw` vs `u` and cap mass moved, R / D1 / D2 / D3 OOS dSR,
the secondary null distribution, per-year returns, rolling-252 SR minimum,
empirical null rank of M's OOS dSR, carry-block realized share over time, and
M's turnover decomposition.

**Sealed decision rule.** G-1 AND I1–I3 AND G0–G7 all pass AND M not DEGENERATE
→ POSITIVE candidate → promotion memo. Adoption remains a separate operator
round with two additional requirements: full-window MDD **strictly shallower**
than −3.304849% (`MDD_M > −0.03304849169440516`) AND 19/19 non-negative
calendar years preserved.
If G2 fails → `INVALID_ANCHOR_LEAK`. If G6 fails → `INVALID_G6_NULL_NOT_DISCRIMINATING`
(the gate family is non-discriminating at this config; recorded NEGATIVE, no
promotion; the α=20·p secondary null is reported but cannot rescue).
Otherwise any gate fail or DEGENERATE → NEGATIVE → `campaign/results/DEAD_IDEAS.csv`
row **81**. D1/D2 clearing any gate while M fails is recorded as evidence against
the mechanism and promotes nothing. If D3 (leakage) passes gates M fails, that is
evidence *for* the overfitting hypothesis and promotes nothing.

## 6. Falsification criteria

- M fails G1 → re-allocating the decorrelated block adds no OOS SR over the
  full-pool argmax; the champion's carry-block dominance is not an
  estimation-error artefact exploitable by a block-local rule.
- M passes G1 but fails G7 → the edge is inverse-volatility, not HRP/risk
  structure (degeneration).
- M passes G1 but fails G0 → no drawdown-window mechanism presence.
- M passes G1 but fails G4/G5 → any OOS gain is consumed by block-internal churn.
- M is DEGENERATE → equal-weighting the block already delivers it.
- A binding null draw reaches G1 → gate family non-discriminating; result void.
- I1 fails → implementation defect, run void (the structural claim is untreated).

## 7. Budget and registry

Single frozen run `work/run_hunt.py` (asserts this file's sha256 is unchanged
before executing — fail closed; its own sha256 is printed and stored). Outputs
`work/arm_results.json`, `work/run_stdout.txt`, `work/panel_check.json`.
Pre-measurement crash → fix and re-run permissible (F13F precedent, and
`WEIGHTRULE_HUNT1` A1/A2 precedent for disclosed pre-measurement amendments);
post-measurement → never. Registry: `campaign/hunts/CARRYBLOCK_ALLOC_HUNT1/`.
**DEAD_IDEAS row 81 reserved.**

## 8. Limitations disclosed at seal

1. One rule set, one config, one fitting window. A NEGATIVE closes *this*
   configuration (HRP/ERC/inverse-vol on these five sleeves, single linkage, IS
   fit); a different linkage, a walk-forward refit, or a different block
   definition needs fresh pre-registration.
2. The movable mass is only 0.2718, so the **maximum attainable** full-window
   SR change is small; G1 is an OOS dSR test, not a full-window SR test, and a
   G1 pass with a negligible full-window SR change is still a mechanism finding
   only for the block, not for the champion as a whole. This is stated up front
   so a POSITIVE is not oversold.
3. H1's premise — that the full-pool argmax's carry tilt is partly estimation
   error — is not directly measurable pre-seal; the hunt tests its *implication*
   (block-local rules improve OOS SR), not the premise.
4. Xd has 1819 rows / 5 assets, condition number 29.3: well-posed, but
   covariance level error is untested.
5. Single linkage can chain; the observed A5r2/dualmom pair (0.560) may dominate
   the dendrogram, which is a fact about this block, not a choice.
6. The binding null is uniform Dirichlet(1_5) — it tests luck over the whole
   block simplex, not a posterior over plausible allocation rules. Its
   restriction to 0.2718 mass bounds how far a draw can move the book, so it is
   a *weaker* stress than the full-pool null that invalidated
   `WEIGHTRULE_HUNT1`; that asymmetry is disclosed rather than corrected.
7. Block cap 2/5 in block-mass units is a feasibility rule; if it binds for M,
   M is partly determined by the cap and `u_raw` is reported alongside.
8. Cost gates assume the champion's 6.4 bps one-side rate for the newly-tilted
   sleeves; real-world cost differences are untested.
9. OOS 2017–2026 overlaps the IS regime era; a positive is era-robustness, not a
   universal claim.
10. G0 windows are the champion's worst episodes; a vector holding slightly
    different weights may win them mechanically.

## 9. Provenance

- sha16 pins, block masses and panel counts re-verified on this host 2026-11-26
  from the on-disk files via the canonical builder (`mod.ROOT` patched to this
  repository — the only patch): 12/12 sleeve pins match `WEIGHTRULE_HUNT1` §2
  exactly; champion a8ed233bd0f6fd5d; weights 2b0f5fbc43113149; df 4806 rows
  2008-03-31..2026-08-28; Xd 1819 rows; Xall 1809 rows.
- Canonical builder: `campaign/scripts/rawew13v2_build.py`. Reused:
  `NAMES`, `PATHS`, `load`, `C5NGSUM_TRUNC`, `VINTAGE_END`, `GEAR`, `BPS`,
  `RATE`. Not reused: `apply_brwt_cap` / `cap_block` / `proj()` (§2, §4.5).
- Environment: repo `.venv` Python 3.12, numpy 2.5.4, pandas 3.1.0,
  scipy 1.18.1.

Sealed: 2026-11-26, BEFORE any HRP linkage on Xd, any projection, any arm book
or any gate statistic for this hunt. All rules, arms and thresholds above are
frozen.
