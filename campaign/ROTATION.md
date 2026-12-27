# Ridge Rotation

**Registered December 27, 2026. [Zero of 252 sessions](results/ROTATION_start.json) have closed.**

Rotation is a secondary challenger to [Guard](RIDGE.md). On development
data it reduced maximum drawdown by 0.356 percentage points and increased
CAGR by 0.048 points. The return advantage reverses in the later years
and for a larger account. The evidence supports a prospective test.
No independent Sharpe of 2 has been established.

## Same dates, same account, same execution

January 3, 2017 through December 24, 2026. All 2,509 sessions are development
observations. The [original 77-session failure](ETF_RESULTS.md) stands.

| Portfolio and stress | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe | Annual turnover |
|---|---:|---:|---:|---:|---:|
| Matched long-only ETF reference | 21.196% | 15.403% | 1.138 | 1.303 | 9.38× |
| Ridge | 23.080% | 12.110% | 1.360 | 1.545 | 13.98× |
| Guard | 23.216% | 11.337% | 1.390 | 1.578 | 14.09× |
| **Rotation** | **23.264%** | **10.981%** | **1.419** | **1.610** | **13.62×** |
| Guard, 14 bp | 21.988% | 11.745% | 1.317 | 1.505 | 14.10× |
| Rotation, 14 bp | 22.155% | 11.251% | 1.352 | 1.544 | 13.59× |
| Guard, extra session | 21.754% | 11.266% | 1.302 | 1.489 | 14.16× |
| Rotation, extra session | 21.999% | 11.069% | 1.339 | 1.530 | 13.67× |
| Guard, both stresses | 20.583% | 12.021% | 1.232 | 1.419 | 14.18× |
| Rotation, both stresses | 20.880% | 11.390% | 1.272 | 1.463 | 13.68× |

Rotation earned more than Guard in four of ten calendar years, including
partial 2026 in the count. CAGR through 2020 was 22.88% versus 22.33%.
From 2021 onward it was 23.57% versus 23.86%. Daily returns had correlation
0.9983. The improvements are small relative to the shared risk.

[Development ledger summary](results/ROTATION_development.json) ·
[Daily net returns](results/ROTATION_development.csv) ·
[Account size checks](results/ROTATION_sizing.csv)

## What changes in the portfolio

Use the [frozen Guard weights](scripts/ridge/model.py) and apply three
transfers in order. Every statistic ends by the close before execution.
The new signals use split-adjusted closes. Guard's treatment of observed
cash distributions stays in place. XLP, XLV and XLE provide signals only.
The actual holdings can be SMH, QQQ, GLD, TLT, UUP and idle cash.

1. **Gold versus the dollar during growth losses.** For each of the last
   63 sessions take the positive part of minus the mean SMH and QQQ return.
   Compute the cosine similarity of this loss vector with GLD returns and
   separately with UUP returns. Multiply the gold advantage by three and
   clip to [0, 1]. Set the score to zero unless GLD has gained over 63
   sessions. Move half of the five-close mean score times UUP's weight to GLD.
2. **Broad sector rotation.** Scale each equity fund's daily return by its
   sample volatility over the prior 63 sessions, excluding that day. Score
   +1 if both SMH and QQQ trail all three sectors, −1 if both beat all
   three, otherwise zero. Multiply the 63-session mean by five and clip to
   [0, 1]. Cut both growth weights by a quarter of the five-close average.
   Reallocate to GLD only when its 63-session price change is positive.
   Leave the remainder idle.
3. **Growth concentration.** Sum the SMH minus QQQ return spread on days
   when their mean return was negative and subtract the spread on rising
   days. Divide by the spread's sample standard deviation times √63 over
   the same 63 sessions. Clip to [−1, 1] and average five scores. Positive
   scores shift up to 1/16 of QQQ into SMH. Negative scores shift up to
   1/16 of SMH into QQQ. This equals averaging the prior step and the
   exploratory 12.5% tilt in target weights before any orders are sized.

[Executable rule](scripts/ridge_rotation/rule.py) ·
[Independent reconstruction](scripts/ridge_rotation/verify.py) ·
[Code hashes](scripts/ridge_rotation/LOCK.sha256)

## Selection and uncertainty

We tested [60 extensions](scripts/ridge_rotation/experiments.py) in three
rounds. The first 32 examined defensive transfers, sector comparisons,
turnover and relative gains during rising and falling markets. We combined
those ideas in 13 additional rules, then tested 12 concentration controls
and three portfolio blends. Later designs used earlier development results.
[All 248 rows](results/ROTATION_search.csv) include two controls and four
execution scenarios per book.

Rotation (`half_tilt`) was the only rule to improve CAGR, maximum drawdown
and excess Sharpe over Guard under all four execution scenarios. The rule
with the highest standard excess Sharpe (`pair_budget_63`, 1.463) reduced
CAGR to 21.451%. With just the first two transfers (`refuge_rotation`),
CAGR rose to 23.594% but delayed drawdown exceeded Guard's. Selection used
the entire development window.

[Paired circular bootstrap](results/ROTATION_intervals.json) used 5,000
resamples with identical draws of dates, returns and Treasury deductions.
For 21-session blocks the conditional 95% excess Sharpe interval was
[0.873, 1.981]. Against Guard, CAGR gain ranged from −0.49 to +0.56
percentage points and drawdown reduction from −0.10 to +1.44 points.
The unadjusted interval for the Sharpe gain was [0.002, 0.058]. Using
the largest absolute standardized centered difference over all 60 rules
widened this to **[−0.018, 0.075]**. Using 63-session blocks gave
[−0.016, 0.073]. These comparisons omit earlier searches and cannot
remove the effects of adaptive design.

At $10,000, Rotation earned 23.050% versus Guard's 23.013%. At $1 million
it earned 23.236% versus 23.256%. It reduced drawdown at both sizes.
Closing auctions, market impact and available capacity remain modeling
assumptions. No live orders were placed.

## Verification and revisions

- The frozen price history covers 4,988 exchange sessions from March 1,
  2007 with the original warmup and split conventions. The normalized
  rebuild of all 179 dated distributions and the DGS3MO supplement matched
  their registered hashes. All 2,509 lagged, elapsed-day Treasury deductions
  matched the [FRED series](https://fred.stlouisfed.org/data/DGS3MO).
- On December 27, [ChartExchange](https://chartexchange.com/symbol/nasdaq-qqq/historical/)
  matched 650 of the 656 frozen extension closes. The six changes were all
  on December 24. All 400 overlapping [Stock Analysis](https://stockanalysis.com/etf/qqq/history/)
  closes now agreed within half a cent. The [separate revision check](results/ROTATION_revisions.json)
  left 2,508 prior returns intact. Rotation's final return rose 1.714 bp,
  its CAGR rose 0.0021 percentage points, and drawdown and indicative
  opening share counts stayed unchanged. Keep the original data vintage.
- The independent implementation checked 2,511 target dates, including two
  lag dates, within 3.4 × 10⁻¹⁶. The independent share ledger verified all
  six books in four scenarios, with daily errors below 5 × 10⁻¹⁶.
  Standard Rotation incurred $29,089.98 in simulated fees on 4,641 fills
  from 4,696 orders. Cash stayed above $9.16 and gross exposure reached
  95.43% as prices moved between rebalances.
- Binary floating-point flooring can move a 3% buy limit down one cent.
  The [decimal audit](scripts/ridge_rotation/cents.py) found 40 such
  submitted limits across the 24 paths, including one for standard Rotation.
  All submitted quantities, fills, cash and holdings matched. Keep the
  original auction rule for comparability. Stop if exact penny arithmetic
  changes a quantity or fill.

## Prospective registration

Preserve the [original protocol](ETF_VALIDATION.md), [V2 and Dollar](ETF_CHECKPOINT.md)
and [Ridge and Guard](RIDGE.md), including the October 2026 fit.
V2 remains primary. Rotation is a separate secondary comparison. Report
every book and failure. They share dates and do not constitute independent
replications. The registered test covers the first 252 completed US equity
sessions starting December 28, 2026. Check the [exchange calendar](https://www.nyse.com/trade/hours-calendars)
and any special closures before each update. No endpoint selection,
refitting or development using prospective returns.

Use the matched long-only benchmark over identical dates. Start each
book with $100,000 cash, use whole shares and the original settlement,
dividend, limit-on-close purchase and market-on-close sale conventions.
Retain the 8% threshold for Rotation and zero for the reference. No
borrowing or cash yield. Charge 7 bp per side including liquidation.
Report 14 bp, one additional signal session and their combination.

Only the full test can pass. Require excess and zero-rate Sharpe ≥ 2,
strictly higher elapsed-day CAGR and strictly lower daily maximum drawdown
than the matched reference under standard costs. Report 5,000 paired
21-session block intervals. All interim observations are provisional.

## Reproduction

From the repository root use separate working directories outside Git.
Supply the exact original inputs using the columns, precision and date
ranges in [ETF_VALIDATION.md](ETF_VALIDATION.md) and [ETF_CHECKPOINT.md](ETF_CHECKPOINT.md).
The current provider vintage fails the frozen hash by design. Use it only
for the optional revision diagnostic. Keep provider tables private.

```bash
export PYTHONPATH=campaign
inputs=(--extension "$EXT" --distributions "$ACTIONS" --rates "$RATES")
python -m scripts.ridge_rotation.replay "${inputs[@]}" --development --output "$DEV"
cmp "$DEV/net.csv" campaign/results/ROTATION_development.csv
python -m scripts.ridge_rotation.screen "${inputs[@]}" --output "$SEARCH" --jobs 4
python -m scripts.ridge_rotation.intervals "$SEARCH/family.csv"
python -m scripts.ridge_rotation.sizing "${inputs[@]}"
python -m scripts.ridge_rotation.revisions "${inputs[@]}" --revision "$REVISED_EXT"
python -m pytest -q campaign/bt/tests/test_champion_rotation.py
```

For the first forward run, set `PREVIOUS` to
`campaign/results/ROTATION_start.json`. Append new verified observations
to working copies. Follow the [review file specification](ETF_CHECKPOINT.md)
for independent closes, splits and dated distributions. Check FRED on
each weekday through the lag cutoff, even on stock exchange holidays.
Preserve official missing-value markers. Stop on unresolved discrepancies
or missing evidence. Use an actual observation time with UTC offset.

```bash
python -m scripts.ridge_rotation.replay --extension "$UPDATED_EXT" \
  --distributions "$UPDATED_ACTIONS" --rates "$UPDATED_RATES" --checks "$CHECKS" \
  --previous "$PREVIOUS" --as-of "$OBSERVED_AT" --output "$FRESH"
```

The [runner](scripts/ridge_rotation/replay.py) calls the original Ridge
evaluation, including [champion_forward.py](scripts/champion_forward.py)
from session two. The first session checks opening orders and marks only.
The ongoing portfolios liquidate on session 252. Retain every new
`checkpoint.json` with its `net.csv`. Advance from the latest verified
checkpoint and preserve every previous input digest and daily return.
