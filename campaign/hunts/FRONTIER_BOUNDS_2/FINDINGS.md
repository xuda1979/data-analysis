# FRONTIER_BOUNDS_2 — report-only bound on STATIC RE-ALLOCATION reachability

**Status: `REPORT_ONLY_NOT_A_HUNT`.** No seal, no candidate weight vector, no book,
no gate statistic on any tradeable rule. This exists solely to test a feasibility
question that the DEAD_IDEAS frontier left open:

> The static-add ceiling was bounded (FRONTIER_BOUNDS_1: honest +0.103 < +0.150).
> Before treating STATIC RE-ALLOCATION as also closed — and in particular before
> spending another sealed cycle on a within-carry "covariance-hygiene"/ridge rule
> — is the G2-constrained re-allocation region *reachable by a causal IS-fitted
> rule*, or is its ceiling only a hindsight artifact?

The answer computed here is: the oracle region **clears G1 with room to spare**
(CARRY6 +0.302, FULL11 +0.451; a broad 8–11% of G2-ok draws clear +0.15), **but no
causal IS-fitted static rule reaches it** — every skill-ranking rule lands NEGATIVE
OOS, and only volatility-driven min-variance helps (and fails G2 unshrunk). The seam
is reachability-closed.

Date: 2026-11-30. Goal `acf655b0-c0fe-4f4c-926b-d16302e4ee8c`.

---

## 1. Why this probe was needed

Prior cycles closed the static weight-rule family from the *hunt* side:

- WEIGHTRULE_HUNT1 — NEGATIVE / INVALID_G6 (G2 4.218pp; HRP-on-D dominated)
- CARRYBLOCK_ALLOC_HUNT1 — NEGATIVE+VALID (G1 −0.073; best sub-block rule +0.010 SR)
- META_LABEL_HUNT1/HUNT2 — NEGATIVE (CAGR-tax / vol-targeting)
- REBALANCE_RULE_HUNT1 — INVALID_G6 (placebo P +0.4196 ⇒ G1 non-discriminating)

and FRONTIER_BOUNDS_1 bounded static *addition* by a G2-constrained single/multi-
sleeve hindsight oracle (honest ceiling +0.103). What was NOT yet bounded is the
*re-allocation* space — re-distributing the champion's own relw vector on the
simplex. The prior belief ("shifting ≤0.05 mass is a lever too small to matter;
carry-block realloc pays a ~4.2pp CAGR tax") was an *assumption*, never measured.

Two exact questions, answered in order:
1. **Feasibility upper bound.** With the champion construction fixed but relw chosen
   with FULL-SAMPLE hindsight, does any long-only relw clear G1 (+0.15) under G2
   (≤0.5pp CAGR giveup)?  → `realloc_oracle.py`
2. **Reachability.** Can a causal IS<2017-fitted rule actually land there?
   → `audit_carry_is.py`, `audit_rank_persistence.py`, `reachability_rules.py`

## 2. Method

All scripts load the champion builder (`campaign/scripts/rawew13v2_build.py`) and
reconstruct the champion daily series from the committed relw via the exact long-
only T+1-causal NAV-drift construction, vectorised across a batch of relw vectors:

```
navnorm[t,i] = nav[t,i] / rowmean(nav)          nav = cumprod(1+r).shift(1)
Wg[t,i]      = gear · navnorm[t,i]·relw[i] / (navnorm[t]·relw)
port[t]      = Σ_i Wg[t,i]·r[t,i]
to[t]        = gear · Σ_i relw[i]·|Q[t,i]−Q[t-1,i]| ,  Q = navnorm/(navnorm·relw)
net[t]       = port[t] − |to|·6.4e-4              (gear 1 ⇒ no margin term)
```

Sealed metrics: SR=mean/std(ddof=1)·√252; CAGR=exp(252·mean(ln(1+r)))−1;
OOS=2017-01-02..2026-08-28; G2 tol 0.5pp full-window CAGR.

**Construction identity verified**: reconstruct-from-committed-relw vs champion
daily file = **5.019e-10** max-abs; vs `B.build()` net = **2.776e-17**. Reproduces
champion: CAGR 0.238610 / SR 3.784489 / OOS SR 3.657593. (5.019e-10 is the
documented Path-A scipy float drift; well inside the <1e-12-class contract on the
build net.)

Arm-sets searched (long-only, Σrelw=1, gross=gear=1, CFX4 pinned 0):
- **FULL11** — arbitrary relw over the 11 sleeveable names.
- **CARRY6** — within-carry only: {brwt10,brwt7,brwt5,C5ng,C5ngsum,diescrack} on a
  sub-simplex at committed carry mass (0.728221); non-carry held committed.
- **D5** — non-carry only: {A5r2,a6r7,QAxasts,carryv2,dualmom} at committed mass
  (0.271779). Included to checkpoint CARRYBLOCK's "+0.010 SR" claim.

Each arm: 40,000 Dirichlet(1) draws, seed 20261130.

## 3. Result 1 — feasibility oracle (`realloc_oracle.py`)

| arm | k_free | best G2-ok OOS dSR | giveup | unconstrained dSR | frac G2-ok ≥+0.15 | pct99 G2-ok |
|---|---|---|---|---|---|---|
| FULL11 | 11 | **+0.451062** | 0.0493pp | +0.641516 | 11.18% | +0.326 |
| CARRY6 | 6 | **+0.301714** | 0.4651pp | +0.355122 | 8.34% | +0.251 |
| D5 | 5 | +0.124762 | −0.3417pp | +0.124762 | **0.00%** | +0.101 |

Verdict: **ORACLE_CLEARS_G1** (max G2-ok +0.451). The clearing region is BROAD
(8–11% of G2-ok draws clear +0.15; pct99 +0.25..+0.33), not a lone extrema-search
point — so it survives the REBALANCE_RULE_HUNT1 "G1 clears noise" caveat as a
*feasibility* statement. But note D5 = **0/40000**, confirming (via the oracle) that
non-carry reallocation is closed exactly as CARRYBLOCK concluded.

Consistent clearing direction across arms: **C5ngsum + diescrack UP;
brwt5 / brwt10 / C5ng DOWN.**

## 4. Result 2 — reachability (the decisive test)

The oracle is full-sample hindsight. A causal rule must choose relw from the IS
panel. Three independent audits:

### 4.1 IS-orientation (`audit_carry_is.py`)
Carry-block IS<2017 corr eigenvalues [2.603,1.611,0.977,0.388,0.300,0.119];
condition number 21.8; **effective bets 3.40 of 6** (the carried block is NOT one
eigendirection — 3+ distinct bets — but is heavily conditioned).

Sleeve IS vs OOS skill vs oracle desire:

| sleeve | IS_SR | OOS_SR | IS_IR | OOS_IR | oracle wants |
|---|---|---|---|---|---|
| brwt10 | 2.97 | 2.56 | +1.71 | +0.51 | ↓ |
| brwt7 | 3.03 | 2.88 | +1.50 | +0.82 | ~ |
| brwt5 | 2.92 | 2.77 | +1.32 | +0.67 | ↓ |
| C5ng | 2.32 | 1.38 | +0.57 | +0.14 | ↓ |
| C5ngsum | **1.78** | **2.49** | **−0.03** | +1.16 | **↑** |
| diescrack | **0.84** | 1.05 | **−1.76** | −1.08 | **↑** |

The oracle upweights **C5ngsum** (mediocre IS, excellent OOS — regime rotation) and
**diescrack** (dead-last on IS skill). Neither is visible to any IS-*skill* statistic.
The only IS statistic that likes them is *low volatility* (min-variance /
inverse-variance), i.e. the diversification axis G7 exists to flag.

### 4.2 IS→OOS rank persistence (`audit_rank_persistence.py`)
- All 11 sleeves: Spearman(IS_SR,OOS_SR)=+0.709, Pearson=+0.820;
  Spearman(IS_IR,OOS_IR)=+0.718. Strong persistence **in general**.
- Carry 6: Spearman(IS_SR,OOS_SR)=+0.886 but Spearman(IS_IR,OOS_IR)=+0.257;
  pairwise IR-ordering agreement only 0.60 (near coin-flip).

So cross-sectional skill *does* persist broadly — yet the specific sleeves the
oracle wants are exactly the IS-worst. Persistence exists but points the wrong way.

### 4.3 Causal-rule measurement (`reachability_rules.py`) — the verdict
Built the descriptor rules a causal analyst would actually fit on IS and measured
their true OOS dSR through the identical construction:

| rule | OOS dSR | giveup pp | G2 ok |
|---|---|---|---|
| carry_SRprop | −0.2461 | −1.25 | yes |
| carry_invvar | +0.0144 | 1.14 | no |
| carry_minvar | +0.1303 | 0.83 | **no** |
| full_IRprop | −0.6856 | −4.04 | yes |
| full_SRprop | −0.2547 | −1.77 | yes |
| carry_SRprop_shrink50 | −0.1262 | −0.65 | yes |
| carry_invvar_shrink50 | +0.0096 | 0.55 | no |
| carry_minvar_shrink50 | +0.0655 | 0.40 | yes |
| full_IRprop_shrink50 | −0.4450 | −2.31 | yes |
| full_SRprop_shrink50 | −0.1366 | −0.94 | yes |

Verdict: **REGION_UNREACHABLE.** Every skill-ranking causal rule (the only kind
with an *information* edge) is NEGATIVE out-of-sample — they pick IS-good sleeves
that rotate away. The only positive contributor is min-variance, which pays 0.83pp
(fails G2) and, shrunk to pass G2, yields only +0.065 — and its edge is pure
volatility diversification (G7-degenerate). Best G2-ok causal rule +0.065 < +0.15.

## 5. Conclusion

**Static re-allocation over the on-disk sleeve pool is feasibility-OPEN but
reachability-CLOSED.** The hindsight ceiling (+0.30..+0.45) is large, but it lives
entirely in full-sample regime rotation (C5ngsum) and volatility diversification
(diescrack/min-variance). No causal IS-fitted static rule — SR-prop, IR-prop,
inverse-variance, ridge min-variance, any within-carry or full-11 variant — clears
G1; the skill-based ones are outright negative OOS.

This closes the **last remaining structural lever on existing on-disk data**
(DISCOVERY §6: "within-carry collinearity"). Combined with:
- static *addition* bound (FRONTIER_BOUNDS_1: honest +0.103) — closed,
- static *re-allocation* bound (this report) — closed,
- meta-label both activations — closed,
- rebalance-tilt (INVALID_G6) — closed,

**every rule-change-on-existing-data family is now measured-bounded and closed.**

**Consequence for hunt selection (unchanged direction, now forced):** the only
surviving lawful move is **(a) a genuinely new data axis** not yet on disk. There is
no remaining rule change on the existing 12-sleeve panel whose *causal* form clears
G1+G2 without begging G7. (Attempting one anyway would be an unchanged retry of a
refuted hypothesis.)

## 6. Artifact inventory (sha256, first 24 hex)

| file | sha256 |
|---|---|
| `work/realloc_oracle.py` | `5f67f0d0f2c79a41f2f536c5` |
| `work/realloc_oracle.json` | `6f33a7e3e206b218e3a396bd` |
| `work/audit_carry_is.py` | `241fa5b5850ae33c00ea48dd` |
| `work/audit_rank_persistence.py` | `041face4d3140b95dfd42648` |
| `work/reachability_rules.py` | `f8b2dc4f8095c8cd9a809515` |
| `work/reachability_rules.json` | `007d3cd75fdb99d86eead431` |

Reproduce: `.venv/bin/python campaign/hunts/FRONTIER_BOUNDS_2/work/realloc_oracle.py`
(≈60 s), then `.../audit_carry_is.py`, `.../audit_rank_persistence.py`,
`.../reachability_rules.py`.
