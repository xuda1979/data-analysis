# Measured Feasible Frontier — consolidated (stop_condition #3)

**Status:** published 2026-12-15; **restated 2026-12-16.** Pure replay of the
frozen runner on the frozen panel; no parameter or gate changes. Every cell is
retrospective **development diagnostic** on 2007-07-26..2026-11-03
(4850 sessions, panel edge); all pre-T0 intervals are development history
per the data-exposure registry (T0 = 2026-11-04). **Not confirmation
evidence.**

**Restatement (2026-12-16).** The 2026-12-15 panel refresh restored provider
dividend history on BIL/IEF/TIP/TLT (in-window records the earlier snapshot
lacked; the old snapshots are unrecoverable). The frozen runner is unchanged;
re-replaying it on the restored dividends restates every NAV. Blame is
isolated to dividends (B2 and B0-SPY/B0-cash prices unchanged; only the
BIL/IEF/TIP/TLT-holding paths move). The verdict below is unchanged: still
0/20 joint gate passes. Pre-restatement tables are retained in git history.

**Purpose.** Plan §9 / protocol `stop_conditions[3]`: *"If no portfolio
meets the simultaneous targets without leverage, publish the measured
feasible frontier and retain the constraint."* The P3/P4/P5 records
measured the frontier piecewise; this record consolidates it in one table
and locks it with a regression test (`test_frontier.py`) that must
reconcile with every published per-phase headline.

**Reproduce:** `.venv/bin/python research/baselines/frontier.py`
(runs all 20 registered development configs through the frozen runner,
plus the B0 bookkeeping references).

## Frontier (all registered development configs, sorted by Sharpe)

Start $100k, all-in costs (§6.2 base grid), whole 2007-07-26..2026-11-03
path. `gate2` = all five §1 numerical gates hold jointly.

| config | NAV end | net CAGR | Sharpe | MaxDD | ann.ht | r252 | gate2 |
|---|---|---|---|---|---|---|---|
| A1[a-monthly] | $317,096 | 6.17% | 0.657 | 11.88% | 2.260 | 4.820 | fail |
| A1[c-error-band] | $293,102 | 5.74% | 0.604 | 21.74% | 0.084 | 0.863 | fail |
| A1[d-full] | $295,369 | 5.78% | 0.577 | 22.18% | 0.087 | 0.660 | fail |
| A3[asymmetric] | $284,223 | 5.57% | 0.564 | 12.16% | 1.630 | 4.601 | fail |
| A4 (=H3-asym) | $284,223 | 5.57% | 0.564 | 12.16% | 1.630 | 4.601 | fail |
| B3-minvar | $232,359 | 4.47% | 0.554 | 16.45% | 0.149 | 0.886 | fail |
| B1 | $321,286 | 6.24% | 0.551 | 24.29% | 0.054 | 0.485 | fail |
| A2[persistence] | $237,278 | 4.58% | 0.549 | 9.37% | 1.058 | 1.792 | fail |
| A3[vol-only] | $291,769 | 5.71% | 0.544 | 18.35% | 0.622 | 3.361 | fail |
| A4-loo-dd | $291,769 | 5.71% | 0.544 | 18.35% | 0.622 | 3.361 | fail |
| A4-loo-monitor | $265,000 | 5.19% | 0.542 | 11.39% | 1.399 | 3.487 | fail |
| A2[fixed-bands] | $285,316 | 5.59% | 0.532 | 21.93% | 0.063 | 0.860 | fail |
| B4 | $285,330 | 5.59% | 0.532 | 21.92% | 0.063 | 0.860 | fail |
| A1[b-cost-band] | $285,330 | 5.59% | 0.532 | 21.92% | 0.063 | 0.860 | fail |
| A3[static] | $285,330 | 5.59% | 0.532 | 21.92% | 0.063 | 0.860 | fail |
| A2[uniform] | $338,207 | 6.53% | 0.521 | 21.25% | 0.363 | 0.981 | fail |
| B3-ivvol | $236,570 | 4.57% | 0.521 | 18.46% | 0.094 | 0.881 | fail |
| A3[symmetric] | $238,926 | 4.62% | 0.464 | 11.80% | 1.819 | 6.155 | fail |
| B2 | $248,939 | 4.85% | 0.450 | 14.62% | 1.503 | 3.267 | fail |
| A4-loo-vol | $260,271 | 5.09% | 0.447 | 15.22% | 1.416 | 5.360 | fail |

## B0 bookkeeping references (plan §8; context, not gate candidates)

No trades, no costs — reference indices quoted for horizon context. Sharpe
is reported as computed (cash/BIL have negative Sharpe against a positive
risk-free rate; the ratio is uninformative for zero-vol series).

| B0 reference | net CAGR | Sharpe | MaxDD |
|---|---|---|---|
| B0-cash | 0.00% | -13.024 | 0.00% |
| B0-BIL | -0.03% | -1.932 | 1.36% |
| B0-SPY | 8.82% | 0.451 | 56.47% |
| B0-6040 | 5.81% | 0.429 | 35.24% |
| B0-6040-capped | 4.11% | 0.277 | 38.17% |

The conventional **B0-6040** holds 60% in a single ETF (SPY), which breaches
the frozen per-ETF cap (per_non_cash_ETF = 0.35). Plan §8 (lines 529-531)
requires this fact to be labelled and a constraint-matched version reported.
**B0-6040-capped** keeps the same 60% aggregate equity / 40% bond split but
splits the equity leg inside every cap: 35% SPY + 15% VEA + 10% VWO = 60%
equity, 40% IEF, monthly re-weight, no costs. Matching the constraint lowers
CAGR from 5.81% to 4.11% and Sharpe from 0.429 to 0.277 (MaxDD rises to
38.17% as the diversified equity leg no longer concentrates in SPY's
recovery path) — the conventional 60/40 figure is an unconstrained
comparison index, not an investable path under this contract.

## Verdict (constraint retained)

**No configuration clears all five §1 gates jointly** (CAGR ≥ 10%,
Sharpe ≥ 1.00, MaxDD ≤ 15%, annual half-turn ≤ 1.00, roll-252 ≤ 1.50) at
$100k without leverage. The measured frontier's best Sharpe is
**A1[a-monthly] 0.657** — but at 2.260 annual half-turn (roll-252 4.820),
it blows both turnover gates; the only configs under all turnover gates
(B4 family, ~0.06 half-turn) sit at Sharpe ~0.53 and MaxDD ~22%. Every
risk-controlled config (MaxDD ≤ 15%: A2[persistence], A3[symmetric],
A3[asymmetric], A4-loo-monitor, B2) pays for the drawdown control in
turnover and/or returns, never reaching the Sharpe gate.

The honest published frontier is therefore **a negative result about the
target set, not a candidate**: within the unlevered, cost-realistic,
cash-account contract, the simultaneous §1 targets are not met on
development history, and the constraint is retained rather than relaxed
(protocol `acceptance_gates.rule`: thresholds are not lowered after
examining evaluation returns).

## Admission gate 2 — promotion vs the B4 control (§8)

§8 admission gate 2 asks whether any config beats the selected **B4/simple
control** on development data by a *material* margin: **≥ +0.15 Sharpe**
improvement, **≤ 0.5pp CAGR sacrifice**, **≤ 1pp drawdown deterioration**
(or a separately preregistered Pareto claim). This is a separate admission
stage from the §1 joint gate above — a config can clear the promotion bar yet
still fail the §1 level gates, so both stay visible. `frontier.py` reports
both per config (`dSR_vsB4 / dCAGR_pp / dDD_pp → promotable(§8g2)`).

**No config is promotable over B4.** The best Sharpe gain is A1[a-monthly] at
**+0.125 < +0.15** (and it blows the turnover gates at 2.26 annual half-turn);
the largest drawdown *improvements* (A3[asymmetric]/A4 −9.76pp) come with a
dSharpe far under +0.15. This is consistent with the gate-4 paired bootstrap
(A1[a-monthly] − B4 95% CI [−0.219, +0.458] contains 0): the incremental-edge
claim is **inconclusive, not validated**. Locked by
`test_frontier.py::test_no_config_is_promotable_over_b4`.

## Matched static cash blend — explanatory diagnostic (§8 line 544-545)

Plan §8 requires "a matched static cash blend at comparable realized
volatility as an explanatory diagnostic; its hindsight risk match is not an
investable selection rule." `frontier.py` reports it for every config against
the B4 control path (every A-family config is "B4 + Hx"):

- **w_vol** = the cash/control mix whose daily-return variance equals the
  candidate's (the plan's literal "comparable realized volatility"),
  `sqrt(var_c/var_s)` clipped to [0,1] (never leverages).
- **w_dd** = the mix whose whole-path MaxDD equals the candidate's (the H3
  pre-registration rejection test).
- the blend's own CAGR / Sharpe / MaxDD at w_vol.

Reconciliation: for A3[asymmetric] the MaxDD-matched weight is **0.530** —
exactly the published 53.0% static / 47.0% cash (P5_H3_COMBINED.md), so the
general diagnostic reproduces the H3 rejection test. Read across the table,
the volatility-matched blend never recovers the candidate's Sharpe / CAGR at
the same risk, i.e. no drawdown improvement here is explained by a static
cash allocation alone. Locked by
`test_frontier.py::test_matched_static_cash_blend_reconciles_h3_published_weight`
and `..._clips_and_handles_flat_control`. **Explanatory only** — the
hindsight volatility/MaxDD match is not a selection rule (§8).

## Reconciliation with per-phase records

All 18 published terminal NAVs (plus the 4 B0 CAGRs) reproduce **exactly**
under this replay (tolerance $1), on the 2026-12-16 restated panel. Enforced
by `research/baselines/test_frontier.py::test_terminal_nav_reconciles` (its
`PUBLISHED_NAV` locks are re-pinned to the restated replay); the
`test_no_config_passes_all_gates` guard pins the joint-fail verdict.
Notable wiring: B2 uses `reserve="cash"` (plan §8 "cash when ineligible"),
taken from the authoritative `DEFAULT_CONFIGS` — routing it through BIL
misstates its costs and changes its NAV ($255,426 vs the correct
$248,939, which the restatement leaves unchanged: B2 prices unchanged).
