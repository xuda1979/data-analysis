# Measured Feasible Frontier — consolidated (stop_condition #3)

**Status:** published 2026-12-15. Pure replay of the frozen runner on the
frozen panel; no new data, no parameter changes. Every cell is
retrospective **development diagnostic** on 2007-07-26..2026-11-03
(4850 sessions, panel edge); all pre-T0 intervals are development history
per the data-exposure registry (T0 = 2026-11-04). **Not confirmation
evidence.**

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
| A1[a-monthly] | $316,328 | 6.16% | 0.655 | 11.88% | 2.260 | 4.820 | fail |
| A1[c-error-band] | $292,673 | 5.73% | 0.603 | 21.74% | 0.084 | 0.863 | fail |
| A1[d-full] | $294,978 | 5.77% | 0.576 | 22.18% | 0.087 | 0.660 | fail |
| A3[asymmetric] | $283,529 | 5.56% | 0.562 | 12.16% | 1.630 | 4.601 | fail |
| A4 (=H3-asym) | $283,529 | 5.56% | 0.562 | 12.16% | 1.630 | 4.601 | fail |
| B3-minvar | $231,486 | 4.45% | 0.551 | 16.45% | 0.149 | 0.886 | fail |
| B1 | $320,686 | 6.23% | 0.550 | 24.29% | 0.054 | 0.485 | fail |
| A2[persistence] | $236,560 | 4.57% | 0.547 | 9.37% | 1.058 | 1.792 | fail |
| A3[vol-only] | $291,232 | 5.70% | 0.543 | 18.35% | 0.622 | 3.361 | fail |
| A4-loo-dd | $291,232 | 5.70% | 0.543 | 18.35% | 0.622 | 3.361 | fail |
| A4-loo-monitor | $264,422 | 5.17% | 0.541 | 11.39% | 1.399 | 3.487 | fail |
| A2[fixed-bands] | $284,862 | 5.58% | 0.531 | 21.93% | 0.063 | 0.860 | fail |
| B4 | $284,877 | 5.58% | 0.531 | 21.92% | 0.063 | 0.860 | fail |
| A1[b-cost-band] | $284,877 | 5.58% | 0.531 | 21.92% | 0.063 | 0.860 | fail |
| A3[static] | $284,877 | 5.58% | 0.531 | 21.92% | 0.063 | 0.860 | fail |
| A2[uniform] | $337,683 | 6.52% | 0.521 | 21.25% | 0.363 | 0.981 | fail |
| B3-ivvol | $235,896 | 4.55% | 0.519 | 18.46% | 0.094 | 0.881 | fail |
| A3[symmetric] | $238,353 | 4.61% | 0.462 | 11.80% | 1.819 | 6.155 | fail |
| B2 | $248,939 | 4.85% | 0.450 | 14.62% | 1.503 | 3.267 | fail |
| A4-loo-vol | $259,883 | 5.08% | 0.446 | 15.22% | 1.416 | 5.360 | fail |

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

## Verdict (constraint retained)

**No configuration clears all five §1 gates jointly** (CAGR ≥ 10%,
Sharpe ≥ 1.00, MaxDD ≤ 15%, annual half-turn ≤ 1.00, roll-252 ≤ 1.50) at
$100k without leverage. The measured frontier's best Sharpe is
**A1[a-monthly] 0.655** — but at 2.260 annual half-turn (roll-252 4.820),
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

## Reconciliation with per-phase records

All 14 published terminal NAVs reproduce **exactly** under this replay
(tolerance $1). Enforced by `research/baselines/test_frontier.py::test_terminal_nav_reconciles`;
the `test_no_config_passes_all_gates` guard pins the joint-fail verdict.
Notable wiring: B2 uses `reserve="cash"` (plan §8 "cash when ineligible"),
taken from the authoritative `DEFAULT_CONFIGS` — routing it through BIL
misstates its costs and changes its NAV ($255,426 vs the correct
$248,939).
