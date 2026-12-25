# Ridge and Guard on actual ETFs

**December 25, 2026 · [0 of 252 sessions](results/RIDGE_start.json) · no forward score**

Guard had a smaller historical drawdown than Ridge and earned an extra
0.14 percentage points a year. The gain is uncertain and the highest excess
Sharpe across this entire search was 1.392. The [failed 77-session test](ETF_RESULTS.md)
remains a failure. All dates through December 24, 2026 count as development
for this research, including those previously inspected in other experiments.

## Development results

January 3, 2017 through December 24, 2026. Each simulation starts with
$100,000 cash and ends with liquidation on the same session. Delay adds
one full session to the signal lag. Fees apply to each side.

| Book | Cost | Delay | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| Matched ETF reference | 7 bp | Normal | 21.196% | 15.403% | 1.138 | 1.303 |
| Ridge | 7 bp | Normal | 23.080% | 12.110% | 1.360 | 1.545 |
| Guard | 7 bp | Normal | 23.216% | 11.337% | 1.390 | 1.578 |
| Ridge | 14 bp | Normal | 21.866% | 12.866% | 1.291 | 1.475 |
| Guard | 14 bp | Normal | 21.988% | 11.745% | 1.317 | 1.505 |
| Ridge | 7 bp | Extra | 21.718% | 11.906% | 1.282 | 1.466 |
| Guard | 7 bp | Extra | 21.754% | 11.266% | 1.302 | 1.489 |
| Ridge | 14 bp | Extra | 20.542% | 12.407% | 1.214 | 1.398 |
| Guard | 14 bp | Extra | 20.583% | 12.021% | 1.232 | 1.419 |

Guard's CAGR led Ridge from 2017 through 2020 (22.33% versus 21.91%).
From 2021 onward Guard trailed slightly (23.86% versus 23.92%). Its
later excess Sharpe was 1.317 versus 1.311 and its drawdown was 11.34%
versus 11.46%. These are slices of the same continuous development books.

[Net returns](results/RIDGE_development.csv) · [Full metrics, costs and audits](results/RIDGE_development.json) · [All trials](results/RIDGE_search.csv) · [Uncertainty](results/RIDGE_intervals.json)

## Selection and uncertainty

We examined 51 extensions of Ridge plus three controls under standard
costs, doubled costs and extra delay. The [search](scripts/ridge/screen.py)
includes relative income, isolated reversals, path shape, overnight versus
intraday returns, closing location and combinations informed by earlier
trials. Five rules beat Ridge on CAGR, maximum drawdown and excess Sharpe
in all three scenarios. We selected Guard (`guard_cash_combo`) for the
smallest double-fee drawdown among those five. It uses only closes and
dated distributions. The combined stress in the table is an additional
diagnostic. This choice was retrospective.

[Paired circular bootstrap](scripts/ridge/inference.py) results use 5,000
draws and the same sampled dates for every strategy and the Treasury rate.
With 21-session blocks, Guard's conditional 95% excess Sharpe interval
is [0.811, 1.963]. Versus the matched reference, elapsed-day CAGR gain
ranges from −1.62 to +5.71 percentage points and drawdown reduction
from −1.11 to +11.95 points. Both include zero.

Guard's excess Sharpe gain over Ridge was 0.030. The simultaneous 95%
interval using the largest absolute standardized, centered difference
over these 51 alternatives is [−0.046, +0.105] with 21-session blocks
and [−0.051, +0.110] with 63-session blocks. This adjustment covers
the recorded family only. The adaptive design, previous research and
reuse of historical dates still affect the estimates.

## Rules frozen before evaluation

The [executable rules](scripts/ridge/model.py) and [registration hashes](scripts/ridge/LOCK.sha256)
extend the [merged ETF checkpoint](ETF_CHECKPOINT.md). V2 remains primary.
Dollar, Ridge and Guard are secondary comparisons. Use separate portfolios
and report every outcome. They share market observations and cannot serve
as independent replications of each other.

**Ridge** reproduces the December 25 private registration
`defensive_bonds`. The original daily return file has SHA-256
`82ce50473f71b4076f78d16a72ec00606417a904108b38e78d4d099965f5e1d2`.
The [tests](bt/tests/test_champion_ridge.py) recover those exact bytes.

1. Use SMH, QQQ, GLD, TLT, UUP, XLP, XLV and XLE in that order. For each
   fund compute 5-, 21- and 126-session price changes scaled by 63-session
   volatility and the square root of the horizon, clipped to ±3. Add the
   log ratio of 10- to 63-session volatility clipped to ±2.
2. For SMH, QQQ, GLD and UUP predict volatility-scaled 5- and 21-session
   changes from the next close, clipped at ±4 for training. Fit on the
   last 1,260 examples with exits through the prior close. Standardize
   the 32 inputs, center labels and apply a ridge penalty of 1,260 to the
   unnormalized sum of squares. Fit after 1,500 warmup rows and quarterly
   in development. **Freeze the October 2026 coefficients, centers and scales
   throughout the forward test.** Only trailing inputs update.
3. Smooth over five closes, average horizons and clip to ±0.5. Multiply
   Dollar's four weights by one plus the forecast and restore their total.
   Reduce growth exposure when XLP and XLV lead growth and both beat XLE.
   Transfer up to half of UUP to TLT when the defensive spread and TLT's
   63-session return are positive, scaling down above 12% annual volatility.

**Guard** starts with Ridge and adds three rules.

1. Compare SMH and QQQ three-day sums of simple returns with the movement
   implied by an equal mix of XLP, XLV and XLE. Estimate slopes and residual
   volatility over 126 sessions ending before the three-day move. For a
   falling fund above its 200-session mean, scale a purchase linearly from
   one to two residual standard deviations below the implied move. Average
   the last three scores. Each fund can use half of the remaining 95% target
   budget, with a maximum addition of five percentage points per fund.
2. A broad decline occurs when at least three of these five equity funds
   fall more than one three-day standard deviation. Suppress that day's
   new purchase score. Reduce both growth weights by 25% times the fraction
   of the last three days under this condition. Allocate the reduction to
   GLD only if its 63-session price change is positive. Otherwise hold cash.
3. Keep the combined TLT and UUP weight. Compare 63-session price gains
   plus cash earned per share on ex-dates, without reinvesting. When TLT's
   return is positive, scale its lead by the 63-session spread volatility,
   clip to [0, 1] and reduce above 12% annualized 21-day TLT volatility.
   Use half the five-day mean as TLT's share. Retain Ridge's split until
   a complete dated income window exists. Cash becomes available only
   after payment under the original settlement rules.

## Audit and data revisions

- The [protocol](ETF_VALIDATION.md) and [checkpoint](ETF_CHECKPOINT.md)
  specify sources, column order, split handling, calendar and Treasury
  lags. The pinned history has 4,988 sessions from March 1, 2007,
  including warmup, and 179 dated actions. The action and Treasury
  rebuilds reproduced the original hashes.
- A fresh ChartExchange retrieval matched 654 of 656 extension closes.
  On December 24, QQQ changed from 679.39 to 680.84 and GLD from
  332.42 to 332.44. Of 400 overlapping Stock Analysis closes, 396
  now agree within half a cent. SMH, TLT, XLP and XLE on that date
  still differ. The original snapshot remains authoritative for the test.
- The [separate revision check](scripts/ridge/revisions.py) leaves the
  first 2,508 Guard returns identical. The final return moves by +1.721 bp,
  CAGR from 23.21591% to 23.21804%, and excess Sharpe from 1.390114 to
  1.390242. Drawdown stays unchanged. The aggregate absolute difference in
  desired opening quantities is one share. No future fill is assumed.
- The [independent calculation](scripts/ridge/independent.py) reconstructs
  training exits and solves augmented least squares at 56 fits per horizon.
  It checks 2,511 target dates including the two lag dates. Maximum absolute
  forecast error was below 4 × 10⁻¹⁴ and weight error below 6 × 10⁻¹⁵.
  The [separate ledger](scripts/champion_reconcile.py) verified every order
  and daily return in the two books across four execution scenarios.
  The largest daily error was below 5 × 10⁻¹⁶.
- Standard Guard had 4,751 simulated orders, 4,699 fills, $29,671.90
  total fees and 14.09× annual turnover. Minimum available cash was $3.61.
  Marked exposure peaked at 95.48% as holdings drifted between orders.
  Actual closing-auction fills, market impact and capacity remain unverified.

## Fixed forward test

Use the first 252 completed US sessions beginning December 28, 2026.
The announced calendar ends that window on December 28, 2027. Check
exchange notices before each run. Preserve the matched long-only reference,
$100,000 initial cash per book, whole shares, settlement delays, dated
distributions, 3% limit-on-close buy premium and market-on-close sales.
Apply the original 8% rebalance band for Ridge and Guard and zero for
the reference. No borrowing or interest income. Charge 7 bp per side
including final liquidation. Report 14 bp and one extra signal session
separately. Use the lagged DGS3MO reference for excess returns.

Require both Sharpe measures ≥ 2, strictly higher elapsed-day CAGR and
strictly smaller maximum daily drawdown than the matched reference on
the same dates at 7 bp. Report the 5,000 paired 21-session block intervals.
Only the complete window can pass. Interim marks are provisional. Never
select a subperiod or use evaluation returns for model design. A later
candidate requires a separate registration and fresh future observations.

## Reproduction

From the repository root, keep source files and working directories
outside Git. Supply the exact frozen normalized snapshots as described
in [ETF_VALIDATION.md](ETF_VALIDATION.md) and [ETF_CHECKPOINT.md](ETF_CHECKPOINT.md).
Later downloads may differ. A missing snapshot or a failed hash blocks
reproduction. Do not repair missing evidence with estimates.

```bash
export PYTHONPATH=campaign
python -m scripts.ridge.replay --extension "$EXT" --distributions "$ACTIONS" \
  --rates "$RATES" --development --output "$DEV_DIR"
cmp "$DEV_DIR/net.csv" campaign/results/RIDGE_development.csv
python -m pytest -q campaign/bt/tests/test_champion_ridge.py
```

To reproduce the optional search, supply ChartExchange open, high, low
and close data for SMH, XLV and XLP, in that symbol order. Use the same
82 dates, five decimals and LF line endings. Begin with `date`, then
`SMH_open,SMH_high,SMH_low,SMH_close` and the same fields for XLV and XLP.
All 246 closes match the pinned panel. Only rejected alternatives use
these additional bars. The optional sensitivity check takes the separately
observed revised extension with the hash in `revisions.py`.

```bash
python -m scripts.ridge.screen --extension "$EXT" --distributions "$ACTIONS" \
  --rates "$RATES" --bars "$BARS" --output "$SEARCH_DIR"
python -m scripts.ridge.revisions --extension "$EXT" --distributions "$ACTIONS" \
  --rates "$RATES" --revision "$REVISED_EXT"
```

For the first available session use `campaign/results/RIDGE_start.json`
as `PREVIOUS`. Append verified new observations to working copies of the
three original inputs. Follow the [independent checks format](ETF_CHECKPOINT.md)
for every forward close, split and ex-date. Stop on discrepancies or gaps.

```bash
python -m scripts.ridge.replay --extension "$UPDATED_EXT" --distributions "$UPDATED_ACTIONS" \
  --rates "$UPDATED_RATES" --checks "$CHECKS" --previous "$PREVIOUS" \
  --as-of "$OBSERVED_AT" --output "$FRESH_DIR"
```

Use the actual timestamp with UTC offset. The [runner](scripts/ridge/replay.py)
uses the original checkpoint comparison and calls
[champion_forward.py](scripts/champion_forward.py) from session two.
Session one audits orders and marks only. The continuing books liquidate
once on day 252. Preserve each new `checkpoint.json` beside its `net.csv`
and use the latest verified checkpoint on the next run. The runner checks
the prior input hashes and requires the earlier daily returns to match exactly.
