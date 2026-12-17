# FRONTIER_BOUNDS_1 — report-only oracle bound on static engine addition

**Status: `REPORT_ONLY_NOT_A_HUNT`.** No seal, no candidate weight vector, no
book, no gate statistic on any tradeable rule. This exists solely to test a
feasibility question before spending another sealed cycle:

> Is G1 (OOS dSR ≥ +0.150) reachable at all by a *static* blend that adds
> at most 0.5pp of CAGR sacrifice (G2), drawing on the on-disk sleeve library?

The answer computed here is **no**, and the bound is a hindsight upper bound, so
any real IS-fitted static rule must land at or below it.

Date: 2026-11-26. Goal `0d4496fb-eab2-495d-b22d-b8c9e09fd56c`.

---

## 1. Why this probe was needed

Prior cycles closed three static weight-rule hunts, all failing G1:

- META_LABEL_HUNT1 — NEGATIVE (G2 1.185pp > 0.5pp; DEAD row 79)
- WEIGHTRULE_HUNT1 — NEGATIVE / INVALID_G6_NULL_NOT_DISCRIMINATING (G2 4.218pp; DEAD row 80)
- CARRYBLOCK_ALLOC_HUNT1 — NEGATIVE+VALID (G1 −0.0733; best sub-block rule only +0.010 SR; DEAD row 81)

Three independent negatives *suggest* the family is closed, but do not prove it.
The obvious asymptotic argument — required IR = `√(b²+s²) ≈ 1.076` at book SR
3.784, against a measured library ceiling of +0.941 own-SR — is **invalid**: the
two-asset tangency Sharpe `√((b²−2ρbs+s²)/(1−ρ²))` *exceeds* `√(b²+s²)` when
`ρ<0`, so a sufficiently negatively-correlated sleeve can beat the naive IR bound.
That hole is why a direct hindsight computation was necessary.

---

## 2. Method — G2-constrained hindsight oracle

All three probes load the champion daily file
`campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv` (4806 rows,
2008-03-31..2026-08-28) and the 42-sleeve library
`campaign/results/sleeve_library/*.csv`. Sleeves are reindexed onto the champion
calendar and forward-filled/zero-filled to match. Metrics use the sealed
conventions:

- SR = `mean/std(ddof=1)·√252`
- CAGR = `exp(252·mean(ln(1+r)))−1`
- OOS = `2017-01-02..2026-08-28` (n = 2520)
- G2 tolerance = 0.5pp of full-window CAGR.

Because the oracle sees the full sample when choosing weights, its OOS dSR is an
**upper bound** on what any causal (IS-fitted) static rule can achieve. If the
oracle cannot clear +0.150, no static rule can.

Champion reference values recomputed inside the oracle: CAGR 0.238610,
SR 3.784489, OOS SR 3.657593.

### 2.1 Single-sleeve oracle — `oracle_bound.py`

For each sleeve, sweep blend weight `w ∈ [0, 0.60]` step 0.005, greedy-maximise
OOS dSR subject to full-window CAGR sacrifice ≤ 0.5pp.

Result (`oracle_bound.csv` / `.json`): max **+0.138412** at w = 0.055 on
`L_S_Market_Neutral` — a sleeve that is *correctness-disqualified* (flip bug,
DISCOVERY §4.3). Highest **honest** single sleeve is `Multi_Strategy_SharpeW`
**+0.102965** at w = 0.050.

Verdict printed: `ORACLE CANNOT CLEAR G1`.

### 2.2 Multi-sleeve SLSQP oracle — `multi_oracle.py`

SLSQP maximises OOS dSR over a blend of `k` sleeves at aggregate weight `w`, with
G2 as an inequality constraint. Three sleeve sets, to isolate the discredited
feeds:

| set | k | best OOS dSR | w | G2 giveup | composition |
|---|---|---|---|---|---|
| generous_all42 | 42 | **+0.398311** | 0.164 | 0.5000pp | XGB1y_deploy 0.6211, L_S_Market_Neutral 0.3789 |
| honest_36 | 36 | +0.103038 | 0.050 | 0.5000pp | Multi_Strategy_SharpeW 1.0 |
| strict_live90 | 28 | +0.103038 | 0.050 | 0.5000pp | Multi_Strategy_SharpeW 1.0 |

The generous set clears G1 **only** by loading two feeds that are invalid as
integration sources: `XGB1y_deploy` (DEAD row 13 flattening artifact — 211
distinct values / 4684 rows, ac1 0.951) and `L_S_*` (flip bug). Both honest sets
peak at +0.103, i.e. Multi_Strategy_SharpeW alone, well below +0.150.

`multi_oracle.json` verdict: `ORACLE_CLEARS_G1` — i.e. only via the discredited
feeds.

### 2.3 Independent random-search confirmation — `multi_oracle_verify.py`

To rule out SLSQP local optima, a dense stratified Dirichlet random search was
run (20,000 draws, seed 20261127, chunk 2000, `α ∈ {0.03, 0.1, 0.3, 1.0}` cycling
per chunk so concentrated corners are reachable; `w ∈ [0, 0.40]` step 0.01).

| set | best OOS dSR | w | G2 giveup | top sleeve |
|---|---|---|---|---|
| honest_36 | +0.085776 | 0.04 | 0.4047pp | Multi_Strategy_SharpeW 0.9916 |
| strict_live90 | +0.102937 | 0.05 | 0.4999pp | Multi_Strategy_SharpeW 0.9994 |

Both reproduce the SLSQP honest-set optimum at Multi_Strategy_SharpeW-alone and
do **not** exceed it — two independent optimisers agree. Verdict:
`ORACLE_CANNOT_CLEAR_G1`.

---

## 3. Conclusion

No static blend of the on-disk 42-sleeve library can reach G1's +0.150 under the
G2 0.5pp CAGR constraint. The single-sleeve ceiling is +0.138 (discredited feed),
the honest single-sleeve ceiling +0.103, the honest multi-sleeve ceiling +0.103
(two optimisers agreeing), and the generous 42-set clears only through XGB1y +
L_S. This retro-explains the three negative weight-rule hunts: they were not
under-tuned, they were pressed against a library-level ceiling.

**Consequence for hunt selection:** static engine addition from the current
on-disk library is measured-bounded and closed. The surviving families are
(a) a genuinely new data axis (DISCOVERY §2: none on disk), or (b) a
non-static change whose edge is not a straight blend of existing sleeves.

---

## 4. Artifact inventory (sha256, first 24 hex)

| file | sha256 |
|---|---|
| `work/oracle_bound.py` | `d8c45712cfec9aa03fd39e95` |
| `work/multi_oracle.py` | `56eecb9b99ec99857b407302` |
| `work/multi_oracle_verify.py` | `a8affb53464b96b22eebe4e2` |
| `work/oracle_bound.json` | `02cdbc9d5187b6a1cc08b98f` |
| `work/multi_oracle.json` | `ce1190e43244a13dd7389b21` |
| `work/multi_oracle_verify.json` | `6658dc5c35812d353c2fbf89` |
| `work/library_audit.csv` | `dccc2ec69ba67007f496f27b` |
| `work/oracle_bound.csv` | `75c6ef15b152e62e5bb5dd0e` |

Reproduce: `cd work && python oracle_bound.py && python multi_oracle.py && python multi_oracle_verify.py`.

---

## 5. Part 4 — long-short (sign-free) sleeve tilt / spread family

The one lever class not covered above or by the reweight/refit probes: **shorting**
a sleeve (component of the sleeve span outside the long-only simplex; pairwise
spreads are a special case). This is the theoretical negative-correlation escape,
since a two-asset tangency Sharpe √((b²−2ρbs+s²)/(1−ρ²)) can exceed √(b²+s²) when ρ<0.

- **`ls_sleeve_oracle.py`** — hindsight oracle. *Note:* the first framing vol-normalised
  sleeves to unit std, which is an out-of-class degenerate (~65× champion vol; the
  clipped `<−1` tails manufactured a spurious +1.33 dSR). The corrected **raw-return
  unit-gross** framing gives a hindsight LS oracle **+0.863 dSR at w=1.0**, but it is a
  full-sample **replacement refit** (mostly a re-tilted long: brwt7 .27, C5ngsum .24, …),
  not an in-book overlay — an inherent overfit upper bound, not a capturable edge.
  Identity 5.019e-10 GREEN.
- **`ls_causal_probe.py`** — lawful IS-only sign-free tangency (w ~ shrunk-cov⁻¹μ,
  shrink grid, bagged N=120) as replacement and additive overlay, 48 candidates.
  **0/48 pass G1∧G2∧G3.** Best-by-dSR LS0.90 replacement +0.3775 FAILS G2 (+1.05pp
  giveup) + G3 (−3.96% MDD) and is **purely long-only** (short_gross 0.000 — shrinkage
  collapses tangency to inverse-variance). Only G2∧G3-feasible overlay LS0.90@l0.25 =
  **+0.0933 < +0.150**, and its "give −6.468pp" is a leverage illusion (annvol 0.0692 vs 0.0570).
- **`ls_causal_verify.py`** — decisive apples-to-apples: LS0.90 through the champion
  nav-drift+caps pipeline = **OOS dSR −0.0218** (the replacement edge evaporates past
  the caps, exactly as ITER17). Genuine shorts ≤0.005 gross; their books give >1pp
  CAGR (G2 FAIL) + deeper MDD (G3 FAIL).

**Verdict: sign-free sleeve-tilt/spread class causally CLOSED.** The negative-correlation
escape does not materialise because IS tangency picks near-long-only inverse-variance
weights at the shrinks any feasible (G2/G3) book requires. DEAD_IDEAS row 87.

---

## 6. Bounded frontier — consolidated closed-lever ledger

This section assembles every lever class measured against the champion
(RAWEW13v2 WEIGHTED @ gear 1.0, full SR 3.7845, OOS SR 3.6576, MDD −3.30%)
into one closed-ledger view. The champion is **unchanged** throughout: no
candidate cleared the sealed G1..G7 gate family, so nothing was promoted.

| lever class | best measured dSR vs G1 +0.150 | gate result | row |
|---|---|---|---|
| **Static engine addition** (blend on-disk library) | +0.103 honest joint hindsight bound (+0.138 single-sleeve discredited feed) | bound < G1; any IS rule lands ≤ it | §2-3 |
| **Static in-book reweight** (12-sleeve oracle + causal) | ~0 causal; oracle headroom is pure hindsight | cannot clear G1 | 85 |
| **Non-static walk-forward refit** (YS/2YS/QS × shrink) | +0.037458 (WF-2YS-s0.5, OOS SR 3.6951) | ≪ G1 | 86 |
| **Long-short / sign-free sleeve tilt** (48 causal cands) | +0.3775 best-by-dSR but FAILS G2/G3 and is purely long-only; only G2∧G3-feasible overlay +0.0933; through champion caps −0.0218 | 0/48 pass G1∧G2∧G3 | 87 |
| **Overlays / meta-label / gates** | — | all measured-closed | 70, 77-84 |
| **Carry-block re-allocation / HRP / tail meta-label** | — | NEGATIVE | 81-83 |
| **New cross-asset ETF panel** (20 ETFs, 2000-2026, keyless Yahoo) | hindsight +0.154 (QQQ@w.08) but CAUSAL IS-fit → +0.025, 0/19 pass G1∧G2∧G3 | causally closed | 88 |
| **Panel-vol book conditioning** (causal risk-scale `s_t=1+θ·(clip(v̄_IS/rv_panel,0.4,1.2)−1)`, θ=0.5 IS-selected) | faithful book rebuild passes ALL G0–G7 (OOS dSR +0.3743, give 0.2369pp, null p=0.000) BUT ex-2020 dSR **+0.0458** — edge is entirely the 2020 COVID episode (2020 alone +0.4151; 2018 vol-spike year −0.0336) | single-episode, not robust → closed | 89 |
| **Causal yield-curve conditioning** (FRED DGS10/DGS3MO term-spread/level/chg, 7 families, θ IS-selected) | best pooled OOS dSR +0.0479 with ex-2020 −0.0301 (negative); all others θ=0; ROBUST = NONE | ≪ G1 | 90 |
| **Causal cross-sectional regime conditioning** (21d avg pairwise corr / cross-sectional dispersion / 200d-MA breadth, 6 families, θ IS-selected) | 3/6 IS-infeasible at θ=0.25; best `disp_high_off` OOS +0.197 but ex-2020 **−0.062** (2020-only carries it); `avgcorr_high_off` +0.038/−0.065; ROBUST = NONE | single-episode-2020, ≪/below G1 | 91 |
| **Causal macro regime conditioning** (keyless FRED credit BAA10Y / fin-conditions NFCI/ANFCI / stress STLFSI4 / recession USREC, 8 families, θ IS-selected) | pooled winners `baa_high_off` +0.281 & `stlfsi_high_off` +0.359 pass G1∧G2∧G3 but ex-2020 **−0.097/−0.012** (2020-only +0.40/+0.49); ROBUST = NONE | single-episode-2020, below G1 ex-2020 | 92 |
| **Causal implied-vol / dollar / funding-stress conditioning** (VIXCLS / DTWEXBGS / TEDRATE, 6 families, θ IS-selected) | `vix_high_off` +0.221 & `ted_high_off` +0.221 pass G1∧G2∧G3 but ex-2020 **−0.011/−0.025**; ROBUST = NONE | single-episode-2020, below G1 ex-2020 | 93 |
| **Orthogonal non-regime ideas** (book-own-drawdown-adaptive / turn-of-month / day-of-week / month-of-year, 8 families) | 7/8 θ=0 (no IS edge); `month_best_on` OOS −0.0007/ex-2020 −0.0211; ROBUST = NONE | no IS-feasible edge | 94 |

**On-disk data axis audit (DISCOVERY §2).** Two on-disk axes exist outside the sleeve
library:
- `cboe_options` (303 files, `archive/` spans 2026-09-08 → 2026-11-04, **forward-only,
  no IS<2017 span**); option/tail overlays already measured-closed (HUNT_VOL2: 0/148).
- `research/data/panel` (20 cross-asset ETFs: SPY,VEA,VWO,IEF,TLT,TIP,GLD,BIL,DBC,EEM,
  EWJ,GDX,HYG,IWM,IYR,LQD,QQQ,SHY,SLV,UUP; keyless Yahoo v8, 2000→2026, IS-covered).
  **Measured in part 5 here:** a G2-respecting *hindsight* single-ETF blend reaches
  OOS dSR **+0.154** (QQQ @ w=0.08) — just over the G1 bar — but that is a full-sample
  upper bound. The lawful IS-only-fitted rule (single global pick by best IS SR) gives
  OOS dSR **+0.0253** (LQD, w=0.03), **0/19** ETFs pass G1∧G2∧G3 cost-netted, and the
  cherry-picked best-by-OOS (+0.0784) sits inside the random-ETF null (N=200: max
  +0.0790). The panel edge is hindsight/selection noise, not a capturable static
  addition → causally CLOSED (static addition). Every long-history on-disk axis maps
  to a closed DEAD_IDEAS row (NKY row 19, propane row 20, panel rows 88-89).

**Part 6 — panel-vol book conditioning (dynamic use of the same panel).** Having
found the panel has no *static-additive* edge, part 6 asked whether it carries a
*dynamic risk-scaling* edge: scale the whole book gross `W_g,t` by a causal scalar
`s_t = 1 + θ·(clip(v̄_IS / rv_panel,t−1, 0.4, 1.2) − 1)`, where `rv_panel` is the
equal-weight live-panel composite realised vol (21d, annualised). A simplified daily-
return probe (`panel_conditioning_probe.py`, `panel_conditioning_followup.py`) showed
θ=0.5 clearing G1/G2/G3 and beating a 400-draw null while a *self-vol* twin (arm VT)
failed — strong enough to demand a faithful book check, because daily-return scaling
ignores NAV-drift weight formation and turnover re-cost.

`panel_book_verify.py` rebuilt the actual book under the **pinned** weights and scaled
`W_g,t` row-wise, re-charging full `|ΔW|` turnover. Identity: 6.870e-16 GREEN. At
θ=0.5 (IS-selected) the faithful book **passes every sealed gate G0–G7**: full SR
4.0679, OOS SR 4.0319 (dSR **+0.3743**), CAGR give 0.2369pp (G2 ok), OOS MDD −0.0357
(G3 ok, limit −0.0430), incr cost 9.34bp/yr / roll-max 22.10bp (G4/G5 ok), 21d-block
permutation null N=200 p=0.000 (null max +0.326 < observed; G6 ok), and the arm-V
self-vol twin only +0.1129 (G7 discrimination +0.2614 ≥ 0.05 ok).

**But the edge is one episode.** `panel_book_robust.py` decomposed it: 2020 alone
contributes **+0.4151** dSR while **ex-2020 is only +0.0458** (far below the +0.150
G1 bar); 2022 −0.1110, 2025 −0.0783, 2026 −0.0923, and even 2018 (a vol-spike year)
−0.0336. The heavy null stays p=0.000 across block sizes 5/21/63, so the *pooled*
number is real — but it is entirely a **2020-COVID conditional hedge**, useless as a
standing champion improvement (a strategy that only helps in one 12-week window in
nine years and is flat-to-negative otherwise does not "significantly improve the
champion"). No seal warranted. → CLOSED (DEAD_IDEAS row 89).

**Network acquisition.** Keyless egress is live: the keyless FRED macro feed
(`fredgraph.csv?id=<ID>&cosd=2007-01-01`) returns full-history 200 for credit-spread,
financial-conditions and recession series (tested in Part 8 below). But there is no
repo-root `.env.local`, so every key-gated **return-stream** vendor (Stooq, Polygon,
Yahoo, DTCC, LME) returns blocked. The keyless Yahoo-v8 price feed was already harvested
into the panel above (and is evaluated-only, no entitlement contract); genuinely new
long-history *return* data cannot be acquired with current credentials. `NEWASSET_AXIS_1` pushed this
further: it *fetched* a disjoint new-asset-class keyless ETF panel (convertibles-adjacent
debt, EM/PCY debt, JNK, MUB, AGG/BND, US sectors, commodity breadth, currencies,
MLP/infra/REIT) and found it causally closed (feasibility ladder collapses; universal
transfer bound only opens at SR≈0.75 @ impractical N; real-stream provenance scan
FULLY-CLOSED; scrambled-flag control −0.3856). No reachable stream qualifies.

**Part 7 — yield-curve and cross-sectional regime conditioning.** Two remaining
*exogenous* regime axes were tested with the same faithful-book, θ-IS-selected,
ex-2020-decomposed template as panel-vol. **Yield curve** (`yield_cond_probe.py`):
7 FRED DGS10/DGS3MO term-spread/level/change families; best pooled OOS dSR +0.0479 with
ex-2020 **−0.0301** (negative), all others θ=0; ROBUST = NONE → closed (row 90).
**Cross-section** (`xsec_cond_probe.py`): 21d average pairwise correlation, cross-sectional
return dispersion, and 200d-MA breadth — genuinely different hypotheses (correlated /
dispersed regimes, not vol magnitude); 3/6 families are IS-infeasible at θ=0.25 (breadth
violates the IS CAGR give by 1.6–5.1pp), the best IS-feasible family (`disp_high_off`,
de-risk when dispersion is high) reaches OOS dSR +0.197 at θ=0.25 but ex-2020 **−0.062**
(2020-only carries it; `avgcorr_high_off` +0.038/−0.065); ROBUST = NONE → closed (row 91).
Both reproduce the panel-vol lesson: any pooled edge is the single 2020 COVID episode.

**Part 8 — exogenous macro regime conditioning (keyless FRED).** The one genuinely
new axis the live keyless FRED feed *can* fetch — credit stress (BAA10Y, Moody's Baa−10y
spread), financial conditions (NFCI/ANFCI), financial stress (STLFSI4) and the NBER
recession flag (USREC), all persisted to `research/data/panel/*.csv` — was tested with the
same faithful-book, θ-IS-selected, ex-2020-decomposed template (`macro_cond_probe.py`).
8 causal families (shift-1, zIS-standardized): two pooled winners clear G1/G2/G3 —
`baa_high_off` (de-risk on high credit spread) OOS dSR **+0.2813** and `stlfsi_high_off`
(de-risk on high financial stress) **+0.3585** — but both are **entirely 2020**
(ex-2020 **−0.0973** / **−0.0117**; 2020-only +0.4009 / +0.4859). NFCI/ANFCI/recession
families are +0.08..+0.12 pooled with ex-2020 ≈ 0. ROBUST = NONE → closed (row 92). This
confirms the macro axis is the same one-episode COVID hedge as every other conditioner,
not a standing improvement.

---

## FINAL

**The champion sits at its measured research frontier given the available on-disk
signal set and the credential-limited acquisition surface.** Every independent lever
class was measured and closed: static addition (+0.103 joint hindsight bound), static
reweight (~0), non-static refit (+0.037), sign-free long-short (sub-bar once gated,
negative through caps), overlays/meta-label/gates, static cross-asset ETF panel
addition (hindsight +0.154 but causal IS-fit +0.025, 0/19 gated pass), dynamic
panel-vol book conditioning (faithful book passes G0–G7 at +0.3743 pooled, but the
edge is *entirely* the 2020 COVID episode: ex-2020 dSR +0.0458), yield-curve
conditioning (best +0.0479 with ex-2020 −0.0301; ROBUST none), cross-sectional
regime conditioning (best `disp_high_off` OOS +0.197 but ex-2020 −0.062; ROBUST none),
exogenous macro regime conditioning (keyless FRED credit/financial-conditions/
recession; pooled winners `baa_high_off` +0.281, `stlfsi_high_off` +0.359 but ex-2020
−0.097/−0.012; ROBUST none), implied-vol/dollar/funding-stress conditioning (VIXCLS/
DTWEXBGS/TEDRATE; `vix_high_off`/`ted_high_off` +0.221 each but ex-2020 −0.011/−0.025;
ROBUST none), orthogonal non-regime ideas (book-own-drawdown / turn-of-month /
day-of-week / month-of-year; 7/8 θ=0, rest negative; ROBUST none), and regime-conditional
**cross-sleeve reallocation** (time-varying *relative* sleeve weights, distinct from
whole-book gross scaling and static/drift reweight: `stress_SR_tilt` learns per-sleeve
IS SR stress-edge and tilts relative weight only when VIX-stress is on — best OOS dSR
+0.0943 < G1, ex-2020 −0.0075, 2020-only +0.1394; `invvol_realloc` IS-selects θ=0;
ROBUST none — again a single-2020-COVID episode, not a standing improvement; row 95),
plus a part-2 of the same relative-reweight space: cross-sectional sleeve trailing-momentum
z-tilt (signal genuine but IS SR recedes monotonically with θ → θ=0) and full-covariance
causal minimum-variance reallocation (raises IS SR marginally 4.21 vs 4.19 but only by
sacrificing 1.1–5.4pp IS CAGR ≫ G2 tolerance → IS-infeasible, θ=0; textbook de-risking,
not edge; row 96). The cross-sleeve relative-weight mechanism space (stress-edge tilt,
marginal inv-vol, xsec momentum, full-covariance min-var) is exhaustively falsified.
Both on-disk axes outside the sleeve library are accounted for: `cboe_options` is
forward-only/exploited, and `research/data/panel` carries neither a static-additive
nor a robust dynamic edge (raw level, vol, yield-curve, or cross-sectional). A newly
*fetched* disjoint new-asset-class ETF panel (NEWASSET_AXIS_1) is likewise causally
closed. GOAL100_ITER65 independently concurs: the goal set is infeasible on any
available data domain.

This is a **report-only boundary**, not a promotion: the champion
(`campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`, sha16
`a8ed233bd0f6fd5d`, weights sha16 `2b0f5fbc43113149`, identity G-1 6.870e-16) is
byte-for-byte unchanged. Advancing beyond this frontier requires a genuinely new,
long-history data axis that the current credentials cannot fetch — an external
dependency, not a tuning problem.
