# Ridge allocation forecasts and international volume

**December 29, 2026 · Development only.** Compared with [Ridge Retest](RETEST.md), the strongest standard forecast added **1.834 percentage points of CAGR** and **0.1087 excess Sharpe**. Its maximum drawdown grew by **0.448 points** and turnover rose **10.07%**, exceeding the 10% increase allowed. None of 77 candidates qualified. All 22 additional controls are retained. No change to Retest, earlier registrations, the failed holdout or the matched long-only reference.

## Which improvements held up?

The first three rows below cover 2,509 US sessions from January 3, 2017 through December 24, 2026. The final row is the follow-up with the highest minimum excess Sharpe across all four execution settings on those same dates. Each fresh account starts with $100,000. Growth uses elapsed calendar days. Drawdown includes starting capital. Standard execution uses 7 bp per side, one session of delay and final liquidation.

| Portfolio | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe | Turnover per 252 sessions |
|---|---:|---:|---:|---:|---:|
| Matched ETF reference | 21.196% | 15.403% | 1.1376 | 1.3032 | 9.38× |
| Ridge Retest | 24.757% | 9.838% | 1.5955 | 1.7992 | 14.12× |
| Incremental forecast, difference_42_free | 26.591% | 10.286% | 1.7042 | 1.9072 | 15.54× |
| Conservative forecast, weakest_smooth | 25.895% | 10.208% | 1.6736 | 1.8783 | 14.65× |

Each cell in the next table gives **CAGR / max drawdown / excess Sharpe**. Orders are resimulated under each cost and delay. Both models improve growth, drawdown and excess Sharpe against the matched reference in every setting. Against Retest both improve growth and excess Sharpe, but fail the requirement for strictly smaller drawdown throughout. Equality also fails.

| Fee per side and execution lag | Matched reference | Retest | Incremental | Conservative |
|---|---|---|---|---|
| 7 bp, 1 session | 21.20% / 15.40% / 1.138 | 24.76% / 9.84% / 1.595 | 26.59% / 10.29% / 1.704 | 25.90% / 10.21% / 1.674 |
| 14 bp, 1 session | 20.40% / 15.55% / 1.096 | 23.42% / 10.62% / 1.510 | 25.27% / 10.62% / 1.622 | 24.48% / 10.62% / 1.584 |
| 7 bp, 2 sessions | 20.94% / 15.11% / 1.121 | 23.91% / 10.00% / 1.537 | 25.78% / 10.35% / 1.647 | 25.60% / 9.94% / 1.652 |
| 14 bp, 2 sessions | 20.14% / 15.27% / 1.080 | 22.76% / 10.40% / 1.464 | 24.40% / 10.75% / 1.559 | 24.30% / 10.40% / 1.569 |

The incremental rule also improved growth and excess Sharpe in [five additional stresses](results/TRANSFER_increment_stress.csv) covering $10,000 and $1 million, 21 bp, three sessions of delay and both together. At 21 bp and three sessions its excess Sharpe fell to 1.4125. These are simulated fills. There is no evidence here of live capacity or guaranteed execution.

## What the signal measures

Fit two pooled ridge regressions across SMH, QQQ, GLD, TLT and UUP. Both use past returns including earned income, volatility, downside performance and correlation with the incumbent portfolio. The larger model adds Retest's current targets, revisions and interactions with market moves. The incremental rule moves capital according to how much the larger model changes the forecast spread between a source holding and a destination. Unused capacity has a neutral score. Only part of each source can move.

The label averages net 42-session returns from purchases one or two sessions after the decision, with stress fees on entry and exit. Each label is scaled by volatility. The last exit must be known by the close before training. These labels inform forecasts only. The first 504 sessions use Retest unchanged. From January 4, 2019 the model refits every 21 sessions on up to 1,008 eligible historical dates. The conservative version repeats both fits after dropping each of four time blocks and overlapping label windows, takes the weakest spread, then smooths the change in targets over five days.

The incremental rule's largest standard decline ran from September 2 to September 23, 2020. Retest's ran from January 29 to February 5, 2026. The candidate's excess Sharpe was 1.636 in 2017–21 and 1.771 thereafter versus 1.602 and 1.590 for Retest. Removing any one year's log contribution left positive relative wealth, with a minimum advantage of 10.93% after excluding 2020. This is a sensitivity check on one fitted history.

## Is it just more exposure to semiconductors?

[Linked contributions](results/TRANSFER_attribution.csv) assign 162.51 of the 183.38 additional annual basis points to SMH. QQQ contributed −30.54, GLD +32.94, TLT +2.52, UUP +28.44 and fees −12.48 bp. For each account, divide each holding's daily profit including ex-date income and the separate fee term by prior equity. Multiply by log(1+r)/r, using one at zero return. Scale the differences to the observed CAGR gap. This accounting sums exactly before rounding. It does not isolate the effect of changing a single target.

The [four explanatory controls](scripts/ridge_transfer/DIAGNOSTICS.md) were defined after that result and [rerun as separate portfolios](results/TRANSFER_diagnostics.csv). The first column of figures is the average **target** since the first forecast, including days when the account did not trade. Performance uses the full window.

| Change against Retest | Mean SMH target | CAGR | Drawdown | Excess Sharpe |
|---|---:|---:|---:|---:|
| None | 29.22% | 24.757% | 9.838% | 1.5955 |
| Fixed tilt of 5% of the remaining budget into SMH | 32.51% | 24.913% | 9.775% | 1.5561 |
| Prior 63-session average SMH tilt | 29.31% | 24.749% | 9.841% | 1.5968 |
| Change only SMH, scaling the rest proportionally | 29.17% | 25.613% | 10.009% | 1.6362 |
| Keep Retest's SMH, change the rest | 29.22% | 24.974% | 9.933% | 1.6231 |
| Full incremental rule | 29.17% | 26.591% | 10.286% | 1.7042 |

A persistent overweight explains little. Timing, the other holdings and which orders can be funded appear to matter together. Rebalancing, the threshold for trading and settlement make these portfolio changes nonadditive. No diagnostic could be selected.

## Record of the search

The [first plan](scripts/ridge_transfer/PLAN.md) requires improvements over Retest as well as the matched reference. The later stages used earlier findings, so these are adaptive comparisons. No evaluation returns were used. Each design below was committed before scoring its candidates.

| Design and implementation checkpoint | Candidates + controls | All scenarios and decisions | Outcome |
|---|---:|---|---|
| [Pooled forecasts and execution](https://github.com/xuda1979/data-analysis/commit/2e51b226bca86d2b32b6cd7bf69acbc02d0ab6b9) | 19 + 2 | [Grid](results/TRANSFER_full_grid.csv) · [Decisions](results/TRANSFER_full_decision.json) | Highest growth reached 26.715% with 10.430% drawdown. Combining both [order changes](scripts/ridge_transfer/ORDERS.md) reduced turnover to 12.45× and growth to 23.996%. |
| [International volume](scripts/ridge_transfer/VOLUME.md) in the same first commit | 8 + 16 | [Grid](results/TRANSFER_volume_grid.csv) · [Decisions](results/TRANSFER_volume_decision.json) | All eight reduced growth on their own shorter window. |
| [Concentrated losses](https://github.com/xuda1979/data-analysis/commit/74fad329acb3a80cadef3359465294be0ce972c2) | 32 + 0 | [Grid](results/TRANSFER_tail_grid.csv) · [Decisions](results/TRANSFER_tail_decision.json) | Cutting large contributors to losses reduced growth in every case. Best CAGR was 22.512%. |
| [Incremental information](https://github.com/xuda1979/data-analysis/commit/3878c127c5faea179eb7b5b3b898c5ecad8a51c9) | 12 + 0 | [Grid](results/TRANSFER_increment_grid.csv) · [Decisions](results/TRANSFER_increment_decision.json) | The 42-session forecast led. Capping only extra downside risk left 24.802% growth and 10.212% drawdown. |
| [SMH diagnostics](https://github.com/xuda1979/data-analysis/commit/681eb14d63c9073d6d5b871d46108f7c5a2340e0) | 0 + 4 | [Controls](results/TRANSFER_diagnostics.csv) | None reproduced the full gain. |
| [Training block sensitivity](https://github.com/xuda1979/data-analysis/commit/da61104f6fdfef70a8f08745125b46f09fef760a) | 6 + 0 | [Grid](results/TRANSFER_stability_grid.csv) · [Decisions](results/TRANSFER_stability_decision.json) | All six met the turnover limit. Two failed only the Retest drawdown test. |

**International window.** Use only the 2,427 common US sessions from January 3, 2017 to August 28, 2026. Ten US-listed country ETFs supply prior observations of unusual dollar volume after accounting for price moves and month boundaries. The five original ETFs are the only holdings. The highest standard excess Sharpe among volume signals was 1.6444 with CAGR 25.442% and drawdown 9.839%. Matched-window Retest earned 1.6409, 25.573% and 9.838%. The corresponding reversed signal earned 1.6485, 25.504% and 9.701%. The evidence does not support trading on this volume effect. It says nothing about direct access to foreign exchanges.

## Uncertainty and verification

For the full-window maximum, [5,000 paired circular bootstrap draws](results/TRANSFER_review.json) with 21-session blocks give a nominal 95% interval of 1.164–2.253 for excess Sharpe and +0.136 to +3.580 percentage points for the CAGR change versus Retest. After simultaneous adjustment across all 75 same-window comparisons, the 95% interval for the excess Sharpe gain spans **−0.066 to +0.283**. With 63-session blocks it spans **−0.055 to +0.272**. These intervals condition on the designs and cannot account for all earlier research or selection. A positive gain remains uncertain.

- The [Retest](RETEST.md) and [Global](GLOBAL.md) inputs enforce the original historical warmup from 2007, exchange sessions, prices, splits, dated distributions and lagged Treasury reference. The five holdings have 179 distribution entries. Reinvestable cash excludes receivables through payment day and unsettled sales. Cash earns zero. The Treasury series is used for measuring excess Sharpe only.
- Trade whole shares with no borrowing, shorting or leverage. The target ceiling is 95%. At the prior close size from prior equity, require the 8% turnover threshold except for the matched reference, reserve fees and limit purchases to 103% of prior physical price rounded down to cents. A buy fills only strictly below its limit. The final day liquidates. See [execution rules](scripts/ridge_transfer/ORDERS.md) for settlement and the two experiments that change orders.
- The Python ledger in adjusted units and the C++ physical-share ledger agreed on 2,511,496 submitted orders and 2,485,004 fills across 444 main scenario rows including repeated controls and the explanatory portfolios. Maximum daily return discrepancy was below 7.70 × 10⁻¹⁶. Independently reconstructing the final six target series across 960 regressions gave a maximum absolute weight discrepancy below 2.64 × 10⁻¹⁵. The code also checks signals on truncated histories.
- The original simulator independently reproduced both Retest and the full incremental comparison. Exact decimal cent rounding changed 1, 1, 4 and 4 Retest limits, and 2, 2, 3 and 4 candidate limits, respectively in the four scenarios above. No fill or quantity changed. All prices and cash evidence remain outside this change.

## Independent evaluation

Zero new sessions scored. On December 29 the last completed US session was December 28. [FRED](https://fred.stlouisfed.org/data/DGS3MO) still ended at December 24. The registered cutoff requires an explicit December 25 entry. For Retest only, the December 28 XLV high also differed by one cent between [ChartExchange](https://chartexchange.com/symbol/nyse-xlv/historical/) and [Stock Analysis](https://stockanalysis.com/etf/xlv/history/). Keep all vintages and original clocks. Never fill the gaps or skip sessions. Only each registered strategy's first 252 untouched sessions can confirm both Sharpe measures at least 2, higher CAGR and lower maximum drawdown than its matched ETF reference.

## Reproduce

Use a full checkout on Linux with Python 3.12.16, pandas 2.2.3, NumPy 2.3.5 and g++ with C++17. Use the unchanged private December 24 directory for CORE as described in [Retest](RETEST.md). Rebuild and compare the private international evidence following [Global](GLOBAL.md). The commands need fresh output paths and the same numeric environment. Later stages check the published files byte for byte. Keep all inputs private. The grids, standard return series for reported accounts, stress tests and decisions are in [results](results/).

```sh
export PYTHONPATH=campaign OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
CASH="$EVIDENCE/data/international.csv"
python -m scripts.ridge_transfer.study "$CORE" full
python -m scripts.ridge_transfer.study "$CORE" volume --international "$CASH"
python -m scripts.ridge_transfer.follow "$CORE" full tail
python -m scripts.ridge_transfer.contrast "$CORE" full tail increment
python -m scripts.ridge_transfer.attribution "$CORE" increment attribution.csv
python -m scripts.ridge_transfer.diagnostics "$CORE" diagnostics.csv
python -m scripts.ridge_transfer.robust "$CORE" full tail increment stability
python -m scripts.ridge_transfer.review "$CORE" full tail increment stability review.json
for group in full volume tail increment stability; do
  for file in grid.csv daily.csv stress.csv decision.json; do
    cmp "$group/$file" "campaign/results/TRANSFER_${group}_$file" || exit 1
  done
done
cmp review.json campaign/results/TRANSFER_review.json
cmp attribution.csv campaign/results/TRANSFER_attribution.csv
cmp diagnostics.csv campaign/results/TRANSFER_diagnostics.csv
python -m pytest -q campaign/bt/tests/test_champion*.py
```
