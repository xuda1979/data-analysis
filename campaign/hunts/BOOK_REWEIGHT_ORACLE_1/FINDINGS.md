# BOOK_REWEIGHT_ORACLE_1 — REPORT ONLY (not a hunt, no seal)

**Question.** FRONTIER_BOUNDS_1 measured that ADDING a library sleeve on top of the
champion clears at most +0.103 OOS dSR (honest) and is ceiling-closed. It never tested
the *pure in-book 12-sleeve reweight* — the exact ceiling gating every remaining static
hunt. Is there headroom in reallocating the champion's own 12 sleeves? And if so, can any
**lawful causal IS-fit rule** capture it?

**Champion contract (preserved, unchanged).**
- Artifact `campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`, sha16 `a8ed233bd0f6fd5d`.
- Full SR 3.7844894672049048, ann 0.23860978396835986, OOS SR 3.657592531632032 (n=2520, 2017-01-02..2026-08-28).
- Gear 1.0, full |ΔW|@6.4bps one-side, CFX4 pinned to 0 (discredited feed = champion invariant).

## Part A — hindsight NET oracle (`oracle_bound.py`)

Identity gate G-1 = **6.870e-16** (vs champ CSV, <1e-12). Search: 60k Dirichlet draws over
the committed-relw simplex (gross feasibility on ann ≥ champ_ann − 0.5pp), then SLSQP net
polish at W_MAX/k caps with CFX4 forced to 0.

| metric | value |
|---|---|
| best **net** OOS dSR | **+0.383958** |
| best net OOS SR | 4.041550 |
| best net full SR | 3.886322 |
| best net ann | 0.233610 (exactly 0.5pp G2 giveup) |
| best net MDD | −0.040121 |
| gross-feasible dSR | +0.440597 |
| gross-any dSR | +0.603314 |
| verdict | **IN_BOOK_ORACLE_CLEARS_G1** |

Oracle weights: diescrack=0, carryv2=0; a6r7, QAxasts, C5ngsum pinned at cap 0.1667;
brwt triad + C5ng + A5r2 + small dualmom. So in-book *hindsight* headroom (+0.384) is far
larger than the add-a-sleeve bound (+0.103) — the earlier "static family closed" read was
incomplete.

## Part B — lawful causal capturability (`causal_probe.py`)

Every candidate is a lawful causal rule: fit ONLY on IS (<2017-01-01) through the champion's
own pipeline `fit_relw → apply_brwt_cap → cap_block(NG,0.28)`, then scored OOS. Two principled
variance-reduction variants of the SHRINK_D=0.70 max-Sharpe fit (no sleeve exclusion):

- `P<shrink>` plain IS max-Sharpe on SHRINK_GRID {0.2..0.9}
- `B<shrink>` bagged = bootstrap-average of N=120 IS max-Sharpe fits, shrink ∈ {0.4,0.5,0.6,0.7}

| rank | rule | OOS SR | IS SR | OOS dSR vs champ |
|---|---|---|---|---|
| 1 | B0.70 | 3.658613 | 4.189166 | **+0.001021** |
| 2 | P0.80 | 3.658300 | 4.184586 | +0.000708 |
| 3 | P0.90 | 3.658228 | 4.173104 | +0.000636 |
| … | P0.70 (champion) | 3.657593 | 4.194839 | 0 |
| 11 | P0.30 | 3.639176 | 4.228462 | −0.018417 |
| 12 | P0.20 | 3.625388 | **4.233737** (IS best) | **−0.032205** |

**IS→OOS rank correlation = −0.9301** over 12 candidates.

## Verdict — CLOSED (report-only)

The in-book oracle headroom is **pure hindsight**. No lawful IS-fit rule gets anywhere near
the +0.150 G1 bar (best +0.001021), and IS selection is **anti-predictive** — the IS-best
reallocation (P0.20, IS SR 4.2337) is the OOS-worst (3.6254). This is the same signature that
closed CARRYBLOCK_ALLOC_HUNT1, META_LABEL_HUNT1/2, and REBALANCE_RULE_HUNT1: static in-book
reweighting at this book is causally closed. Sealing a reweight hunt would be a knowingly
negative experiment, so none is sealed.

**Consequence for the root objective.** Both static families are now measured-closed:
1. static ADDITION from the on-disk library (FRONTIER_BOUNDS_1), and
2. static IN-BOOK reweight (this hunt).
The surviving levers must be non-static (time-varying book) or a genuinely new data axis.

## Part C — non-static test: causal annual/2yr/quarterly walk-forward refit (`wf_refit_probe.py`)

The one surviving non-static lever: does a *time-varying* book (refit the weights as history
accrues) beat the pinned static champion OOS? Every refit runs the champion's own caps
(`fit_relw → apply_brwt_cap(0.30) → cap_block(NG,0.28)`, CFX4 re-pinned 0) — this is **not**
ITER17, whose refit was raw/CFX4-leaky (its +0.389pp ann edge was all CFX4; honest edge −0.016pp).
Expanding window, weights at refit date t use `df[t' < t]` only.

| variant | refits | OOS SR | OOS dSR vs champ | IS SR |
|---|---|---|---|---|
| **WF-2YS-s0.5** | 8 | 3.695051 | **+0.037458** | 4.133789 |
| WF-YS-s0.5 | 15 | 3.682905 | +0.025313 | 4.146312 |
| WF-2YS-s0.7 | 8 | 3.673911 | +0.016318 | 4.125890 |
| WF-QS-s0.9 | 62 | 3.624844 | −0.032748 | 4.111092 |

Identity control: the static-capped single fit reproduces the champion OOS at maxabs 4.66e-10
(< 1e-9). IS→OOS rank corr +0.7333 over 9 variants — but the absolute edges are trivial.

**Verdict — CLOSED (report-only).** Best OOS dSR **+0.037458 ≪ +0.150** G1 bar, ~4x short and
inside the G6 null band (|dSR| < 0.15 is indistinguishable from selection noise). The honest
time-varying book has roughly an order of magnitude less edge than the CFX4-leaky ITER17 refit
suggested once the discredited sleeve is pinned out. Non-static refit family is measured-closed.

Artifacts: `work/oracle_bound.json`, `work/causal_probe.json`, `work/wf_refit_probe.json`;
DEAD_IDEAS.csv rows 85 (static in-book reweight) and 86 (non-static walk-forward refit).
