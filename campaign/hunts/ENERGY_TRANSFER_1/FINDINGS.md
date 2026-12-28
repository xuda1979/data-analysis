# Does a quiet oil spread hide risk in its two legs?

**Research decision, 23 December 2026.** Keep the [GOAL100 champion](../../CHAMPION_CARD.md)
in place and carry the fourth rule forward as a research candidate. On the
2,520 rows from 2017-01-02 through 2026-08-28 it added **0.592 daily Sharpe
points and 2.59 percentage points of annualized compound return**. Both
paired 95% intervals exclude zero. The wider intervals for eight comparisons
include zero. We developed the follow-ups after looking at earlier results
on these dates, so this is exploratory evidence.

| Period | Book | Annualized compound return | Daily Sharpe | Maximum drawdown |
|---|---|---:|---:|---:|
| 2008-03-31 to 2016-12-30 | Champion | 20.26% | 4.195 | 2.71% |
| | Fourth rule | 24.16% | 3.855 | 3.92% |
| 2017-01-02 to 2026-08-28 | Champion | 27.22% | 3.658 | 3.30% |
| | Fourth rule | **29.81%** | **4.250** | **2.90%** |
| All 4,806 rows | Champion | 23.86% | 3.784 | 3.30% |
| | Fourth rule | **27.09%** | **4.066** | **3.92%** |

The challenger earned more in eight of the ten evaluation calendar periods.
It lagged in 2020 and partial 2026. Both books made money in every calendar
period. The challenger had a **deeper full-history drawdown** on 2014-05-02
and its early-period Sharpe was lower. The worst calendar return fell from
7.55% to 6.23%. Additional outer trading cost averaged 20.00 bp per 252
rows, peaking at 51.86 bp above the champion over a rolling 252 rows.

## Economic mechanism

The incumbent holds three strategies on the Brent–WTI spread and two on
Henry Hub gas. One gas strategy trades only April through October. A
stable spread can coincide with large moves in both oil prices. An
allocator that monitors just the spread can miss that stress. Simply
moving exposure into gas when oil risk rises also ties two different
risk decisions together.

The proposed contribution is a specific combination of seasonal allocation,
separate limits on individual prices and the spread, and two ways to
allocate the capital released by those limits. Volatility management itself
is well established. See [Moreira and Muir (2017)](https://doi.org/10.1111/jofi.12513)
and the [out-of-sample evidence of Cederburg et al. (2020)](https://www.sciencedirect.com/science/article/abs/pii/S0304405X2030132X).
The claim of novelty is relative to the prior experiments in this repository.

1. In April–October allocate 60% to the three oil sleeves, 30% to summer
   gas and 10% to the remaining basket. In November–March use 85%, 5%
   year-round gas and 10% respectively. Retain the champion's within-oil
   proportions. The residual basket contains A5r2, a6r7, QAxasts, carryv2,
   dualmom and diescrack. It includes energy exposure and can lose money.
2. Use 10-observation windows of log changes ending at least seven calendar
   days before the weight date. Oil stress is the largest of spread RMS
   divided by 0.03, maximum absolute Brent change divided by 0.075 and
   maximum absolute WTI change divided by 0.075. Gas stress takes the larger
   of gas RMS divided by 0.05 and maximum absolute change divided by 0.12.
3. Multiply each sector's budget by `max(0.5, 1 / max(1, stress))`.
   Keep the original 10% residual basket in the champion's drifting
   proportions. Route the released dollars to the same six sleeves in
   their **initial** relative proportions, avoiding a large transfer into
   a sleeve solely because its historical NAV has grown.

Oil can reach 85% of portfolio weight versus 78.98% in the incumbent.
The maximum single sleeve weight rises from 28.14% to 35.84%. The
challenger changes allocation rules, including the original fit-time
block caps. Both books sum to 1.0 across sleeves and keep CFX4 at zero.

## What the experiments showed

Each design was committed before scoring that specific rule. Each later
design had access to earlier evaluation results. The first study selected
one of 162 configurations using only the 2,286 training rows (159 eligible).
The next three used fixed parameters. The first three failures are retained
in [the research log](../../results/DEAD_IDEAS.csv).

| Rule and design commit | Full return | 2017+ ΔSharpe | Excluding 2020 | Outcome |
|---|---:|---:|---:|---|
| [Weekly risk transfer](FINDINGS_PRECOMMIT.md) · `79a40cfe` | 22.70% | +0.174 | −0.239 | Lost too much return and failed the exclusion and interval tests |
| [Separate sector limits](RESERVE_PRECOMMIT.md) · `1a5071ac` | 27.86% | +0.142 | +0.183 | Below the +0.15 hurdle and too close to calendar alone |
| [Individual leg limits](LEG_PRECOMMIT.md) · `e50002e2` | 26.88% | +0.578 | +0.293 | Passed G0–G7, missed the nominal interval requirement |
| [Two residual allocations](DIVERSITY_PRECOMMIT.md) · `dbe2e00a` | 27.09% | +0.592 | +0.292 | Passed G0–G7 and nominal tests, inconclusive after adjustment |

Adding individual leg limits and the one-third floor together improved
Sharpe by 0.437 over the spread-only rule. The last adjustment added just
0.014, so the evidence for incremental value from the final change alone
is weak. With only the new floor the gain over the incumbent was 0.563.
With only the new reserve allocation it was 0.658. These are diagnostics.
We kept the declared fourth rule.

## How uncertain is the gain?

We sampled 10,000 paired circular blocks from the two realized daily paths
with seed 20261223, truncating the final block. Returns below are differences
in annualized compound return, expressed in percentage points. The last row
uses Bonferroni tails of 0.025/8 for four primary rules and two outcomes.
This adjustment does not cover earlier repository searches or adaptive
development. The resampling conditions on the realized allocations and
does not simulate future model selection.

| Interval | ΔSharpe | ΔReturn, pp |
|---|---:|---:|
| 95%, 5 rows | +0.097 to +0.882 | +0.06 to +4.93 |
| 95%, 21 rows, primary | +0.098 to +0.841 | +0.33 to +4.60 |
| 95%, 63 rows | +0.100 to +0.827 | +0.20 to +4.58 |
| Family adjustment, 21 rows | −0.008 to +0.929 | −0.81 to +5.38 |

The fourth rule passed the [original performance and cost checks](../REBALANCE_RULE_HUNT1/FINDINGS_PRECOMMIT.md)
with the control definitions specified for this study.

* All three designated stress windows improved by sums of daily net differences
  of 1.18, 0.36 and 0.52 percentage points in the original window order.
  Dropping individual evaluation years left Sharpe gains of +0.292 to +0.639.
* Calendar alone added 0.101. A half-year offset added 0.027. A daily shuffle
  lost 0.805, but it incurs heavy turnover. A harder supplementary control
  shifted the entire schedule in time, preserving runs. Only 1 of 200 offsets
  matched or exceeded the gain. Their median incremental cost was 21.24 bp
  per year on the evaluation dates, close to the observed 20.41 bp.
  The shifts measure timing sensitivity on the same history.
* Doubling the two books' outer fees left +0.559. Charging trades relative
  to drifted holdings and including opening inventory gave 4.247 versus
  3.663. Delaying sleeve NAVs by two or five rows in both books left +0.577
  and +0.564. **Using a 14-day price delay reduced the gain to +0.176**.

## Reproduction

Run at repository root with Python 3.12, NumPy 2.3.5, pandas 2.2.3, SciPy
1.17 and pytest. The daily panel is in [daily.csv](daily.csv). Columns C and
M are net returns for the incumbent and challenger. The two cost columns
are already subtracted. [diversity.json](diversity.json) has the year-by-year
results and controls. [audit.json](audit.json) covers the additional stresses.

```bash
for study in run reserve legs diversity; do
  python -m campaign.hunts.ENERGY_TRANSFER_1.$study || exit 1
done
python -m campaign.hunts.ENERGY_TRANSFER_1.audit --export "$(mktemp -d)"
python -m pytest -q campaign/bt/tests/test_energy_transfer.py \
  campaign/bt/tests/test_frontier_closure_manifest.py \
  campaign/work_backtest_oos/rotation/
```

The first four commands regenerate each study's JSON and the first training
grid. The audit prints JSON. To retain the CSVs, replace the temporary path
with a fresh directory. Each ledger records the sleeve weight, change,
cost, synthetic prior NAV and contribution on all 4,806 dates. The exporter
reads both ledgers back and verifies that contributions less costs reproduce
daily net returns within 1e−12. These are sleeve-level records only.

## Scope and data audit

* Reconstructed [the frozen book](../../scripts/rawew13v2_build.py) with the
  published weights and the original union calendar, missing marks set to
  zero, C5ngsum through 2026-08-24 and book through 2026-08-28. Maximum
  absolute daily discrepancy was 1.05e−16. Re-solving the original optimizer
  here differed by 1.38e−10 daily, so the primary comparison uses the
  committed weight file. A separate scalar replay of the fourth study
  agreed across 196 values within 1.14e−13.
* The old manifest expected earlier brwt7 and diescrack files. Commit
  `3b5b1af10b` appended 21 and 35 rows respectively. Both prior byte prefixes
  remain exact. Four new diescrack marks overlap the window and are all zero.
  The test now checks both original prefixes and both complete refreshed files.
* Sharpe uses the daily mean divided by sample standard deviation times
  √252, with no separate risk-free subtraction. Compound return uses exp(252
  times mean log growth) minus one. The default outer fee is 6.4 bp on the full
  absolute target change, with opening weights endowed. Internal costs and
  exposures are inherited. One unit of gross sleeve weight says little
  about actual instrument leverage, borrowing or execution capacity.
* The positive-price log calculation skips the negative WTI observation
  on 2020-04-20, spanning to the next positive quote. No benchmark return
  was removed. Archived spot quotes lack point-in-time publication records.
  Some sleeves date a forward return by the start of its holding period.
  The lag checks cannot establish actual fill timing. The data remain
  unsuitable for a live-trading claim.
* [V7.1](../../work_backtest_oos/rotation/README.md) has a different universe,
  leverage and scoring convention. Its separate rotation failed. This study
  changes neither frozen portfolio nor the cash-funded ETF protocol. Fresh
  dated quotes and matched paper fills are needed for confirmation.
