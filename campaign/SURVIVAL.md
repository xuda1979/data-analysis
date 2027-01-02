# Do persistent losses or intraday reversals improve Ridge?

**Development only · December 31, 2026 in Shanghai.** None of 58 new rules qualified. Retain the registered accounts. The best hourly signal reduced maximum drawdown by 0.383 percentage points versus the previous loss forecast while giving up 0.169 points of annual growth. Its excess Sharpe improved by only 0.00258. The 95% paired interval includes zero. Every proposal missed the requirement to reduce Retest drawdown across all four executions.

## Matched accounts

The common archive runs from January 3, 2017 through August 28, 2026, the same 2,427 US sessions as [Funding](FUNDING.md). Models can use earlier history for warmup. Simulation starts at $100,000, trades integer shares and charges 7 bp per side with one session of delay, including costs on final liquidation. Idle cash earns zero and borrowing is forbidden. Excess Sharpe subtracts lagged DGS3MO independently of what the cash earns. The second Sharpe uses a zero rate. All drawdowns are positive loss magnitudes including initial capital.

| Standard execution | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe | Turnover per 252 |
|---|---:|---:|---:|---:|---:|
| Original matched ETF reference | 23.089% | 13.644% | 1.247034 | 1.410175 | 9.30× |
| Registered Ridge Retest | 25.573% | 9.838% | 1.640851 | 1.838923 | 14.15× |
| Previous loss forecast | 28.240% | 10.099% | 1.798352 | 1.995759 | 16.13× |
| Five-fund market control | 28.591% | 10.151% | 1.797604 | 1.992397 | 16.13× |
| Three-day reversal | 28.072% | 9.716% | 1.800934 | 1.999859 | 16.30× |

The new research uses only the pinned [global](GLOBAL.md) and [commodity and digital](RESOURCES.md) inputs. The traded funds are SMH, QQQ, GLD, TLT, UUP, SLV and GSG. Ten country ETFs supplied regional observations. Two exchanges' unlevered BTC/USD and ETH/USD spot records supplied signals only. No inference about direct foreign-market execution, broker-specific fills or trading costs outside this model follows from this study.

## What changed

1. **A description error in Funding.** The reduced model used earned distributions and lagged Retest allocations in downside and correlation. Replacing Retest weights with the reference changed 10,139 and 11,505 cells respectively. The five other baseline features remained identical. The [corrected report](FUNDING.md) preserves all 94 prior results. The new five-fund and regional baselines both showed zero changed cells. The full models still use the strategy's weights deliberately.
2. **Persistent losses and conditional forecasts.** The [first plan](scripts/ridge_survival/PLAN.md) and [rule](https://github.com/xuda1979/data-analysis/commit/86f25ba908283bcc8010c23522845b96dbe70006) preceded scoring. We tested whether losses that persisted over every close of a ten-session window mattered more than a brief trough. We also isolated allocation information by regressing those inputs on the seven baseline features within each training window. The best persistent-loss excess Sharpe was 1.77433 and the best regional-control result was 1.78439. The five-fund spread on the original loss label led all 34 new rules on standard Sharpe and growth. The residual version had the highest minimum excess Sharpe across all costs and lags at 1.64255.
3. **Synchronized shocks.** After observing the first result, we locked [a second plan](scripts/ridge_survival/HOURS.md) and [24 rules](https://github.com/xuda1979/data-analysis/commit/562816e32547d969a8cf925d9b74c1174309963d). A missing pandas import was fixed before scoring. Each hourly return required agreement checks at both ends on both exchanges. The reversal signal compares the balance of positive and negative moves in the last two twelve-hour periods. If they have opposite signs, the weaker magnitude sets the size and the later sign sets direction. A three-day average adjusting SMH and QQQ led standard Sharpe. The seven-day version led minimum Sharpe at 1.64901, below the previous loss forecast's 1.64936.

The five-fund ranking agreed on 10,344 of 18,790 realized fund pairs, including 262 ties in the denominator. With +1 for agreement, −1 for disagreement and zero for ties the mean was 0.115, with a 63-session block interval of [0.053, 0.174]. This diagnostic uses 1,879 mature dates after the first fit. The label horizons overlap, and useful ranking by itself did not yield better risk-adjusted performance.

## Attempts to falsify the reversal result

| Fee per side | Delay | CAGR | Max drawdown | Retest drawdown | Excess Sharpe | Zero-rate Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| 7 bp | 1 session | 28.072% | 9.716% | 9.838% | 1.800934 | 1.999859 |
| 14 bp | 1 session | 26.607% | 10.277% | 10.619% | 1.709949 | 1.908794 |
| 7 bp | 2 sessions | 27.035% | 10.626% | 10.000% | 1.729769 | 1.927748 |
| 14 bp | 2 sessions | 25.575% | 10.778% | 10.404% | 1.640524 | 1.838653 |

- With an extra session of delay the reversal lost its drawdown advantage over Retest at both costs. Standard turnover exceeded the 15.56× allowance. The reversal incurred $39,646.42 in cumulative fees on a growing account. The severe 21 bp, three-session stress gave 23.392% CAGR and 1.4964 excess Sharpe.
- Holding everything else fixed, shifting just the hourly signal back by 5, 21, 63 and 126 US sessions gave excess Sharpes of 1.7970, 1.8030, 1.7850 and 1.7946. A stale observation beat the fresh one. These [timing controls](results/SURVIVAL_intraday_timing.csv) were excluded from selection. No convincing timing advantage emerged.
- The previous model's largest loss ran from April 24 through May 20, 2019. Both new leaders reached their worst drawdown from February 12 through May 12, 2021. Across the full period, terminal wealth relative to the previous model was +2.672% for the five-fund control and −1.261% for the reversal. The latter beat its parent in five of ten calendar segments, including partial 2026 in the ten. [All calendar segments and omissions](results/SURVIVAL_episodes.json) are descriptive, with no refitting.
- Relative to the earlier daily event model, SMH supplied +65.15 bp of the reversal's +36.28 bp CAGR difference. QQQ contributed −32.10 bp. This remains a concentrated exposure. The attribution covers the entire chain from the daily event account, including the loss forecast.

## Uncertainty and eligibility

Paired circular resampling used 5,000 draws at each of 21 and 63 sessions. With 63-session blocks the reversal's nominal 95% excess Sharpe interval was [1.2874, 2.3124]. Relative to the previous loss forecast the intervals were [−0.01558, +0.02013] for the Sharpe change, [−0.491, +0.122] percentage points for annual growth change and [−0.051, +0.601] points for drawdown reduction. For the five-fund control the corresponding intervals were [−0.02823, +0.03141], [−0.122, +0.917] and [−0.378, +0.258].

Simultaneous intervals for the reversal's excess Sharpe gain over Retest were [−0.03769, +0.35785] at 21 and [−0.01711, +0.33727] at 63 sessions. The first study accounted for 131 comparisons and the second for 155, including 94 prior proposals and three additional controls. Two exact replications were counted once. This adjustment is conditional on the recorded family. Earlier work, adaptive follow-ups and the choice of trading universe limit interpretation. Neither the maximum nor the interval confirms an independent Sharpe of 2.

## Independent checks

- The [chronology audit](results/SURVIVAL_chronology.json) removed future inputs and rebuilt 42 target histories at nine cutoffs. At each of 92 refits both labels were rebuilt without even the refit day's close. The last training origin preceded the decision by 45 sessions and its last exit by one. All comparisons were exact. Eight additional 16:00 UTC cutoffs left all 24 hourly target histories unchanged up to each cutoff.
- Independent implementations reconstructed the 36 first-stage targets including two replications, 552 paired refits, 552 partial refits and all 24 hourly targets. Maximum weight discrepancies were 6.78 × 10⁻¹⁵ or smaller. The two replications also matched every stored standard daily return exactly.
- Two minute extraction methods agreed on all 308,320 cells including missing values. Of 77,080 UTC hour ends, 70,485 had all four prices. After venue and endpoint checks 66,778 one-hour intervals qualified. On 1,872 of 2,209 US dates within the signal archive both halves had sufficient observations. Missing minutes were never filled. The source was unavailable after June 2, 2026 and the overlay then stayed off.
- The existing split-adjusted Python and physical-share C++ replays were checked against a [third ledger](scripts/ridge_survival/exact.py) using integer cash units of $10⁻¹¹, separate Treasury parsing and 450 dated distributions. Across 65 accounts × four settings × 2,427 sessions, all 1,768,388 orders and 1,744,120 fills agreed. Maximum absolute daily return difference was below 6.88 × 10⁻¹⁶ and settled cash difference below $0.000000002. There were 46 rejected orders at exactly the buy limit. These are simulated account counts, not independent market observations.
- A separate numerical sensitivity check measured the effect of expressing observed physical marks in cents. The largest source residual was $0.00003. No cent limit moved, but whole-share rounding changed quantities on 36 of 260 runs. The largest CAGR difference was 2.41 bp or less. Standard reversal orders were unchanged. The archive and all scored paths retain full original precision. The [account-level audit](results/SURVIVAL_exact.json) reports both calculations and the first difference for every affected simulation.

## Evidence and reproduction

| Stage | Full grid | Decisions and intervals | Extra stresses | Daily net returns | Contributions |
|---|---|---|---|---|---|
| First | [34 new](results/SURVIVAL_core_grid.csv) | [Checks](results/SURVIVAL_core_decision.json) | [Stress](results/SURVIVAL_core_stress.csv) | [Daily](results/SURVIVAL_core_daily.csv) | [Funds](results/SURVIVAL_core_attribution.csv) |
| Hourly | [24 new](results/SURVIVAL_intraday_grid.csv) | [Checks](results/SURVIVAL_intraday_decision.json) | [Stress](results/SURVIVAL_intraday_stress.csv) | [Daily](results/SURVIVAL_intraday_daily.csv) | [Funds](results/SURVIVAL_intraday_attribution.csv) |

See also [predictive diagnostics](results/SURVIVAL_core_predictive.csv) and [first-stage paired comparisons](results/SURVIVAL_core_versus.json). Use [Funding's reproduction steps](FUNDING.md) first to rebuild the three prior directories using the same pinned public-source inputs. Keep them outside Git. The commands below run from the repository root. They require the same versions, including pandas 2.2.3 and PyArrow 25.0.1, for byte comparisons.

```bash
set -e
export PYTHONPATH=campaign OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
base=("$CORE" "$CASH" "$DIGITAL" "$WORK/first" "$WORK/paths" "$WORK/joint")
python -m scripts.ridge_survival.study "${base[@]}" "$WORK/core"
python -m scripts.ridge_survival.intraday "${base[@]}" "$WORK/core" "$WORK/intraday"
python -m scripts.ridge_survival.audit "${base[@]}" "$WORK/core" "$WORK/intraday" "$WORK/audit"
for stage in core intraday; do
    for f in grid.csv decision.json daily.csv attribution.csv stress.csv; do
        cmp "$WORK/$stage/$f" "campaign/results/SURVIVAL_${stage}_$f"
    done
done
for f in predictive.csv versus.json; do
    cmp "$WORK/core/$f" "campaign/results/SURVIVAL_core_$f"
done
cmp "$WORK/intraday/timing.csv" campaign/results/SURVIVAL_intraday_timing.csv
cmp "$WORK/audit/exact.json" campaign/results/SURVIVAL_exact.json
cmp "$WORK/audit/chronology.json" campaign/results/SURVIVAL_chronology.json
python -m scripts.ridge_survival.episodes > "$WORK/episodes.json"
cmp "$WORK/episodes.json" campaign/results/SURVIVAL_episodes.json
python -m pytest -q campaign/bt/tests/test_champion*.py
python -m unittest discover -v
```

**Prospective status remains provisional.** Continue at the [December 29 checkpoint](FUNDING.md#independent-checkpoint-through-december-29-2026). The original cohort has 2 of 252 sessions, Response has 1, and Retest has 0 pending conflicting warmup highs. There was no additional completed US session at this review. No evaluation return entered either experiment. Frozen V2, the matched reference, prior registrations, the failed holdout and the first 252-session decision rule remain unchanged.
