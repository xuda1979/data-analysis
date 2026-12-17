# DISCOVERY — frontier audit and selection for the next hunt

Date: 2026-11-26
Goal: `0d4496fb-eab2-495d-b22d-b8c9e09fd56c` — "use all kinds of novel research
and data ideas to improve the champion significantly"
Champion of record: RAWEW13v2 WEIGHTED @ gear 1.0 (ITER61 DDCON) — SR
3.7844894672049048 / CAGR 23.861% / MDD −3.30% / 0 of 19 negative years /
gross 1.0 exact / turnover 4.1917 bp/yr.

**Status of everything below:** audit and prior-art only. No hunt has been
sealed for this cycle and **no candidate weight vector or book has been
measured**. Sections 6 and 7 are explicitly marked report-only/exploratory and
are feasibility evidence, not gate measurements. Campaign law #147/#148 forbids
measurement before pre-registration.

---

## 1. New data axes — both flagged rows are MEASURED-CLOSED

The frontier map flagged two on-disk axes as "ready": row 19 (Nikkei / NKY) and
row 20 (propane). Both were checked against the hunt records on disk.

### 1.1 Row 19 — NKY: measured-closed, 0/4 adoptable

`campaign/agents/chief/coord/HUNT_INTERNATIONAL2/FINDINGS.md` (8 published rows
= 4 configs × {full, champwin} spans), verbatim:

```
  NKY_f1  full     SR +0.0284 (pub +0.0284) negyr 36  scr_p 0.945 bp_best 0.2801 MATCH
  NKY_f1  champwin SR -0.4439 (pub -0.4439) negyr 15  scr_p 0.835 bp_best 0.5336 MATCH
  NKY_f5  full     SR +0.0184 (pub +0.0184) negyr 37  scr_p 0.870 bp_best 0.2801 MATCH
  NKY_f5  champwin SR -0.3845 (pub -0.3845) negyr 13  scr_p 0.855 bp_best 0.5336 MATCH
```

A full-window SR of +0.03 with bootstrap p 0.945 / 0.870 and a *negative*
champwin SR cannot move a 3.78-SR book. Same family: HUNT_TIMESFM R5 "0/4
adoptable, exemplary honest negative. NKY 77y (n=19,190…)".

### 1.2 Row 20 — propane: measured-closed, honest negative 0/28

`campaign/agents/chief/coord/HUNT_CMDT2/FINDINGS.md:478`, verbatim:

```
## ROUND 5 (2026-09-08 04:55-06:3x CST) — pre-registered propane corner (DPROPANEMBTX) — HONEST NEGATIVE, 0/28
```

The same document's published NKY/PROP table shows PROP_f1 full SR +0.4548
(scr_p 0.555). Upstream provenance on disk is also broken:
`campaign/agents/C5_newdata/FINDINGS.md:188` records that
`DPROPANEMTXCF.csv and DPUFUEUS2M.csv on disk are HTML-corrupt (tokenizer
errors)`. ITER24 assigned WTI and propane exactly 0.0 weight. No lawful
re-derivation exists on this host.

**Conclusion for new data:** both flagged rows are closed with measured
negatives; neither is a candidate.

---

## 2. New data surface — MEASURED UNAVAILABLE **on disk** (amended 2026-11-26)

> **Scope correction (FRONTIER_BOUNDS_1).** The lint below reports what is *on
> this host's data tree*, not what is reachable. Keyless network egress **is**
> live here (e.g. `FRED fredgraph.csv?id=DGS10` → HTTP 200, 269,519 bytes), but
> there is **no repo-root `.env.local`** (only `.env.example` /
> `.env.local.example`), so key-gated vendor catalogs are unusable. Re-probed and
> still **blocked**: Stooq 404, Polygon options 403, Yahoo options/fundamentals
> 403, DTCC ETP 404, LME 403, gld/slv CSV 404. The one genuinely open axis — ETF
> creation/redemption fund flow — has no hunt, no DEAD row, and **no proven
> acquisition path** (see §4.6).

`campaign/hunts/WEIGHTRULE_HUNT1/work/data_surface_lint.json` (re-verified this
cycle):

```
verdict  NEW_DATA_UNAVAILABLE
n_axes_on_disk 1 / n_axes_in_manifest 87 / n_axes_absent_here 86
axes_on_disk ["cboe_options"]   (303 files, data_tree /home/david/software/data-analysis/tools/quant/data)
eligible {freight_shipping 0, base_metals_basis 0, refined_vs_crude 0,
          metals_basis 25, credit_premia 0, cot_positioning 0,
          intraday_overnight 0, climate_enso 0}
```

The single present axis is a **forward-only** collection: first archive day
20260929 per `tools/quant/data/cboe_options/FINDINGS.md` (§"STATUS: PASS —
harness LIVE; first archive day captured (20260929, 9/9 symbols)"; 25 day-dirs
on disk 20260908..20261104). It has no historical span for an IS<2017 fit, and
option-derived overlays are already measured-closed:

`campaign/agents/chief/coord/HUNT_VOL2/FINDINGS.md:384`, verbatim:

```
V2 BATTERY RESULTS — VERDICT: **NOTHING_ADOPTABLE (0/148; 0/224 unfiltered)**
- **8c dAnn > 0 (HARD): 0/148 — binding fail.** Best dAnn **-0.429pp** (pcr_vix z>2.0 to=0.5).
  Unfiltered grid: best **-0.404pp** … **0/224 with dAnn>0**
  **0/148 dSR>=0**. 8a 74/148, 8b 100/148 (both moot — 8c binds).
```

And the engine bar itself is infeasible on on-disk data,
`campaign/GOAL100_ITER65_SYNTHESIS.md:26-27`:

```
(or ~4 engines at SR≥4.8). Best engine ever found = CFX4 at SR 1.91. So the 5-goal set is
  **infeasible on any on-disk data domain** — nothing has produced even ONE net-SR-3.9 engine.
```

---

## 3. `.meta` format (sleeve provenance) — inspected

`campaign/results/sleeve_library/*.csv.meta` is a single provenance line, e.g.
`CTA_15vol.csv.meta`: `converted from tools/quant/hedge_fund_strats/results/equity_CTA_15vol.csv`.
42 CSVs + 42 `.meta`. Schema of the CSVs: `date,ret` (daily). No PIT/borrow
metadata is carried by `.meta` — which is why the short-leg borrow question had
to be settled separately (`campaign/agents/chief/coord/CAMP_SHORT/FINDINGS.md`).

---

## 4. Alternative candidates audited and RULED OUT

### 4.1 Sleeve library — max legitimate full-window SR +0.941

Recomputed this cycle, daily SR on each `sleeve_library` CSV:

| sleeve | full-window daily SR | n |
|---|---|---|
| XGB1y_deploy | **+4.319** (artifact — see 4.2) | 4684 |
| AP_gold | +0.941 | 4663 |
| ls_n10r14_2018 | +0.924 | 2161 |
| Multi_Strategy_SharpeW | +0.867 | 4930 |
| L_S_Market_Neutral | +0.867 | 4680 |
| L_S_120_20 | +0.825 | 4683 |
| Risk_Parity_Bridgewater | +0.748 | 4683 |
| Merger_Arb_PEAD | +0.455 | 4683 |

No decorrelated engine above ~0.94 exists. Under the sealed gate family (G2
CAGR sacrifice ≤ 0.5pp) a 0.94-SR sleeve cannot lift a 3.78-SR book
significantly without large weight, which the energy/carry block dominates.

### 4.2 XGB1y's +4.319 is a frequency-flattening artifact (already DEAD)

`campaign/agents/chief/coord/AUDIT_CHAMP2/work/*/GOAL100_FINAL_STATE.md:105`
("Evidence (XGB1y_deploy.csv): only 211 distinct values / 4684 rows; lag-1
autocorr 0.951") and `campaign/results/DEAD_IDEAS.csv` row 13:
`XGB1y flattened-daily,dead,"ac1 0.951, 211 distinct values/4684rows, removed",LOOP_XGB1YFLAT`.
Honest monthly-resampled SR ≈ 1.03 over 224 months at ann_geo 15.33%; with
borrow 0.5/2/8%/yr → ≈0.99/0.90/0.50. Also its short leg is un-priced in the
generator (`CAMP_SHORT` HEADLINE FINDING 2: `|short|/NAV = 1.0 on every live
month`, 8% HARD tier ≈ 8.0%/yr drag).

### 4.3 L_S family books are mislabelled (flip bug) — not integrable

`campaign/agents/chief/coord/CAMP_SHORT/work_r3/BLEND_PREGATE.md`, verbatim:

```
L_S_130_30 / 120/20 / Market_Neutral / Dollar_Neutral / volmanaged: measured |short| ≈ 0
— the generator FLIPS the short leg long (`* -1`, strat_ls_equity.py:134). Zero borrow due,
but the books are not what their names say.
```

So the whole +0.80..+0.87 L/S cluster is disqualified as an integration source on
correctness grounds, independent of SR.

### 4.4 Exploratory monthly-frequency union probe — REPORT-ONLY, not a seal

Fit weights on IS (monthly resampled) across the sleeve library, blend with the
champion, evaluate OOS monthly SR. Corrected (first version mixed IS variance
with OOS means — discarded). Top results:

| sleeve | w | OOS monthly dSR | blend ann |
|---|---|---|---|
| Risk_Parity_Bridgewater | 0.115 | **+0.166** | 23.76% (champ 25.68%) |
| Multi_Strategy_SharpeW | — | +0.112 | — |
| L_S_120_20 | — | +0.103 | — |

Best is +0.166 OOS monthly dSR at ~1.9pp CAGR give-up, from a sleeve whose daily
SR is only 0.748 and whose monthly fit uses a different frequency than the
sealed daily gates. This is prior-art evidence that static engine-addition is
not the lever: it cannot clear "significantly" and it pays the CAGR tax. **Not a
measurement, not a candidate.**

### 4.5 Weight-rule hunts already run in this family

- META_LABEL_HUNT1 (AFML bet-sizing): NEGATIVE — G2 CAGR sacrifice 1.185pp >
  0.5pp; DEAD_IDEAS row 79.
- WEIGHTRULE_HUNT1 (HRP full pool): NEGATIVE, and notably **INVALID_G6_NULL_NOT_DISCRIMINATING**
  — gate table `G2 0.04218259521687129 FAIL`, `G6 max 0.5029140500812268 …
  38/200`, verdict `INVALID_G6_NULL_NOT_DISCRIMINATING`. DEAD_IDEAS row 80.
- CARRYBLOCK_ALLOC_HUNT1 (carry block pinned bitwise, D sub-block re-allocated):
  **NEGATIVE but VALID** — carry mass 0.72822067233459009 held bitwise in all 6
  arms (I1–I3 max dev 0.0), G6 PASS max null OOS dSR +0.104696 < +0.15 (0/200,
  null discriminating), G-1 6.870e-16 GREEN. FAIL set: G0 0/3 windows better
  (E1 −0.033498, E2 −0.034010, E3 −0.028350 vs champ), G1 OOS dSR −0.073307,
  G7 M−V −0.032946. PASS: G2 0.1184pp, G3 −3.4010%, G4/G5 trivial cost.
  Full-window SR: champ 3.784489 / M 3.684343 / D1(EW) 3.794565 — HRP on D is
  **dominated by equal weight on the same block**, and the best sub-block rule
  clears champ by only +0.010 SR. The 0.2718 movable mass is too small a lever
  for the +0.15 OOS bar; D3 (full-panel leakage HRP, 3.717) > M (3.684)
  confirms IS estimation error on 5 near-uncorrelated sleeves costs more than
  it gains. run_hunt.py sha256 `4e73bc42…fa209aa0`, seal `da3b3371…b7f2ff54`.
  DEAD_IDEAS row 81. Reproduced bit-identically on a second independent run
  (0 differing JSON leaves).

Prior-art grep of DEAD_IDEAS for `hrp|hierarch|cluster|risk.?parity|inverse.?vol|min.?var|diversif`
found **zero hits before row 80** — i.e. no allocation-rule row existed prior to
this cycle, and rows 79/80 now cover the two static re-allocation attempts.

### 4.6 Library-level oracle bound — static engine addition is measured-closed

`campaign/hunts/FRONTIER_BOUNDS_1/FINDINGS.md` (`REPORT_ONLY_NOT_A_HUNT`; three
probe scripts + JSON, sha256s recorded there). A **G2-constrained hindsight
oracle** — weights chosen with full-sample foresight, OOS dSR maximised, every
blend required to sacrifice ≤0.5pp full-window CAGR — gives an upper bound on any
static blend of the 42-sleeve library:

| oracle | best OOS dSR | note |
|---|---|---|
| single-sleeve | **+0.138412** @ w 0.055 | L_S_Market_Neutral — flip-bug disqualified (§4.3) |
| single-sleeve, honest | +0.102965 @ w 0.050 | Multi_Strategy_SharpeW |
| multi-sleeve SLSQP, honest_36 | +0.103038 @ w 0.050 | Multi_Strategy_SharpeW alone |
| multi-sleeve SLSQP, strict_live90 | +0.103038 | same |
| multi-sleeve SLSQP, generous_all42 | +0.398311 | **only** via XGB1y 0.62 + L_S 0.38 (both disqualified) |
| independent 20k-draw Dirichlet search | +0.085776 / +0.102937 | confirms honest ceiling, two optimisers agree |

No honest static blend reaches G1's +0.150; the generous set clears **only**
through XGB1y (§4.2 artifact) + L_S (§4.3 flip bug). This retro-explains all
three negative weight-rule hunts: they were pressed against a library ceiling,
not under-tuned. **Static engine addition from the on-disk library is closed.**
The earlier "IR ≥ 1.076 ⇒ G1 unreachable" derivation is **retired** as invalid
(tangency Sharpe exceeds `√(b²+s²)` for ρ<0); the oracle replaces it with a valid
bound.

---

## 5. Law audit (#147/#148)

A lawful hunt must be either a **new data axis** (§1–2: none available) or a
**rule change on existing on-disk data**. All new-data paths are measured-closed
or absent, so the only live family is a rule change inside the book. The
weight-rule change is the established shipped family (ITER20/21/61), and the
frontier of *estimator hyper-parameters* is measured-closed (ITER22/23/24/27–31).

---

## 6. The gap that remains genuinely untested

WEIGHTRULE_HUNT1 `FINDINGS.md` §7 (successor path), verbatim:

> A different linkage (average/ward), a minimum-variance or max-diversification
> arm, or a walk-forward refit is a different rule and needs fresh
> pre-registration — with the same G6 null and the same CAGR gate, because that
> pair is what this run established is binding. **A variant that also repairs the
> CAGR tax (e.g. HRP on the non-carry sleeves with the champion's carry block
> held at committed weights) is the most obvious untested direction and is
> explicitly *not* covered by this seal.**

Why this is structurally different from both killed hunts:

- META_LABEL re-weighted **every** sleeve by a classifier → de-weighted the
  carry-core and paid 1.185pp of CAGR.
- HRP-full re-solved **every** sleeve from covariance → paid 4.218pp of CAGR and
  its null proved the OOS gain magnitude was not scarce (38/200 random simplex
  points also reached +0.15).
- A **carry-block-anchored** re-allocation holds the brwt triad (brwt10 0.1070,
  brwt7 0.0986, brwt5 0.1161) + C5ng 0.1529 + C5ngsum 0.1271 + diescrack 0.1265
  at committed relw — together **0.7282 of gross, ~91% of the energy/carry
  engine** — and re-allocates only the decorrelated remainder (A5r2, a6r7,
  QAxasts, carryv2, dualmom). It is **structurally immune to the G2 CAGR tax**
  that killed both predecessors, because the CAGR engine is untouched by
  construction.

The honest hypothesis to test in the successor hunt:

> H1: Within the non-carry block, a parameter-free inversion-free rule (risk
> parity / inverse-vol, or HRP restricted to that block) fitted on IS<2017
> improves OOS SR versus the champion's own committed weights on the same block,
> without moving the carry block, so G2 is satisfied by construction and the
> remaining question is whether the OOS dSR is scarce relative to a null that
> perturbs *only the non-carry block*.

A trivially-false outcome is possible and must be stated: the non-carry block is
small (0.2718 of gross) and the champion already solved it at the IS-SR argmax,
so the feasible OOS dSR may be tiny. If so → clean negative, family closed.

---

## 7. Selected hunt (ONE) — **STALE: this hunt has since run and is NEGATIVE**

> **Amendment 2026-11-26.** CARRYBLOCK_ALLOC_HUNT1 was sealed (seal `da3b3371…`)
> and executed (run_hunt.py sha256 `4e73bc42…`); result **NEGATIVE but VALID**
> (G0 0/3, G1 −0.0733, G7 −0.0329; D1 equal-weight beat HRP on the same block by
> +0.110 SR; G6 discriminating +0.1047; G-1 6.870e-16). DEAD_IDEAS row 81. The
> selection text below is retained as the record of what was pre-registered;
> §8's "no seal exists yet" is superseded. Successor options are now bounded by
> §4.6 (static addition closed at library level) and §6's "two walls".

**CARRYBLOCK_ALLOC_HUNT1** — carry-block-anchored re-allocation of the
non-carry sleeves.

- **Rule change**, on existing on-disk data (lawful #148).
- Carry block (brwt10, brwt7, brwt5, C5ng, C5ngsum, diescrack) **pinned at
  committed relw**, sum 0.7282 unchanged in every arm.
- Non-carry block (A5r2, a6r7, QAxasts, carryv2, dualmom) re-allocated by a
  frozen, parameter-free inversion-free rule, total mass fixed to the committed
  non-carry mass 0.2718.
- Arms (to be frozen at seal): M = committed champion; V = inverse-vol on the
  non-carry block; R = risk-parity (ERC) on the non-carry block; W =
  HRP restricted to the non-carry block; D1/D2 = negative controls (equal-weight
  and a seeded random point on the non-carry simplex), which must **not** clear
  the gates.
- **G6 null must be repaired**: draw null weights by perturbing *only* the
  non-carry block's sub-simplex (Dirichlet around committed proportions), so
  the null cannot "win" by moving the carry block. WEIGHTRULE_HUNT1's null
  failed because full-pool draws could reach +0.15 by chance; a block-restricted
  null directly tests scarcity of the block's OOS gain.
- Gates: identical G-1 (identity <1e-12) + G0–G7, **G2 ≤ 0.5pp is expected to be
  satisfied by construction** and is retained as a live check (any breach means
  the anchoring failed and the run is INVALID, not merely negative).

Selection rationale against the host milestone criterion ("MOVE the champion
significantly, not a CAGR-tax re-allocation"): this is the **only** audited
direction that (a) was not measured-closed, (b) is structurally exempt from the
CAGR tax that defeated every prior static re-allocation, and (c) has a
mechanism — the IS-SR argmax over a shrunk near-singular covariance over-weights
the carry block's correlated eigen-directions, and an inversion-free rule on the
decorrelated remainder may capture OOS robustness the argmax misses, without
disturbing the engine.

---

## 8. Deliberately not done in this cycle — **SUPERSEDED 2026-11-26**

> Both bullets below are historical. CARRYBLOCK_ALLOC_HUNT1 was subsequently
> sealed and run (NEGATIVE+VALID, DEAD row 81), and FRONTIER_BOUNDS_1 (§4.6)
> closed static engine addition at the library level. This DISCOVERY document is
> now a completed audit of the weight-rule family, not a live selection memo.
> The live successor decision is tracked in the goal's `work-state.json`.

- (historical) No weight vector, book, or gate statistic for CARRYBLOCK_ALLOC_HUNT1
  had been computed at time of writing. §4.4's union probe was labeled report-only
  and used only to exclude static engine addition.
- (historical) No seal existed at time of writing; the successor hunt must be
  pre-registered/blinded before any measurement (M3).

---

## 9. NEW AXIS FOUND — ECB Data Portal live via direct egress (2026-12-01, feasibility only)

> **Provenance:** recorded during the M4 frontier re-audit under the current goal
> (`9041c3de…`). This is an **acquisition-feasibility probe only**. No weight
> vector, book, or gate statistic was computed. Campaign law #147/#148 still
> requires a sealed pre-registration BEFORE any measurement.

### 9.1 Why this amends §2

§2's scope correction said keyless egress is live but only FRED worked and the
only open non-CBOE axis (ETF creation/redemption flow) had no acquisition path.
The dead host proxy `127.0.0.1:10801` (all TLS) had masked paths. Under restored
**direct** egress (`curl --noproxy '*'`), the probe found:
- FRED `fredgraph.csv` → HTTP 000 (connection refused on this run; not re-tested as a new axis — already used)
- Stooq `q/d/l` → 200 but JS-challenge/empty page (unusable, unchanged)
- CFTC Socrata, Nasdaq Data Link, Yahoo chart → 403 (unchanged)
- **ECB Data Portal (`data-api.ecb.europa.eu`) → HTTP 200, real CSV** ← new

### 9.2 ECB measured facts (load + continuity, NOT a strategy measurement)

EA AAA spot yield curve (`YC/B.U2.EUR.4F.G_N_A.SV_C_YM.<tenor>`):

| tenor | rows | range |
|---|---|---|
| SR_3M/6M/1Y/2Y/5Y/10Y/30Y | 5,684 each | 2004-09-06 → 2026-11-27 |

- Panel shape 5684×7; 98.2% business-day coverage over the last ~5y.
- 10Y−3M spread range −1.781 … +3.538, last +0.609 (sane curve).
- **2,463 rows fall inside the champion window** (2017-01-02 → 2026-08-28).
- EURUSD daily (`EXR/D.USD.EUR.SP00.A`): 7,210 rows, 1999-01-04 → 2026-11-30.

### 9.3 Consequence for the frontier

The euro-area AAA curve is a keyless, deep, IS-spanning stream that is **NOT on
disk** (data_surface_lint n_axes_on_disk 1/87 still holds — it was an on-disk
count, not a reachability count). Candidate future axes also reachable on the
same portal (unprobed this turn): EA curve by rating, EURIBOR/€STR rates, EA
macro (HICP, IP), balance-of-payments. Each needs its own feasibility + seal.

### 9.4 Closure — ECB is a US-curve echo with no orthogonal edge (2026-12-01)

Before spending a sealed hunt on the EA AAA curve, ran a pure **feasibility /
orthogonality** screen (data-only statistics, no strategy weight vector — this
is NOT a strategy measurement under #147/#148):

- **Input collinearity:** EA 10Y−3M slope vs US 10Y−3M slope — level corr
  **0.830**, weekly-change corr **0.475**. The euro curve is largely a US-curve
  echo.
- **No information vs champion:** dEA_slope (1d/5d/21d) vs champion return
  = **−0.0339 / +0.0333 / +0.0230** — all ≤0.034, indistinguishable from noise.
- **Residual test:** regress EA_slope on US_slope (R²=0.226), take residual,
  corr residual vs champion = **+0.0154** — *lower* than the raw 0.0333, i.e.
  once the US-curve component is removed nothing orthogonal remains.

**Prior-art reconciliation (both framings already dead):**
- DEAD_IDEAS row 51: "sovereign-curve shape features (JGB/BoE/ECB-YC/BIS-EER)
  on FX/ETF proxies" → **dead** — "56 variants all <0.3 SR; best 0.261/4neg".
- DEAD_IDEAS row 90: "Causal YIELD-CURVE book conditioning (FRED DGS10 /
  DGS3MO…)" → **dead** — the US-curve conditioner is closed.

The §4.6 transfer bound requires a new stream of **SR~0.75 at ρ~−0.2**; the EA
curve delivers <0.3 SR standalone and ρ≈0 orthogonal residual. **The ECB axis is
causally closed — it is not a lever.** Reconfirmed: CBOE options remains the sole
open lawful new-data axis. Recorded as DEAD_IDEAS row 96.

**Status: CLOSED.** No sealed hunt warranted. The archived panel
(`tools/quant/data/ecb_curve/`) is retained as the feasibility receipt only.
