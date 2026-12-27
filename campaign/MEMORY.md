# Ridge Memory

**December 27, 2026 · [0 of 252 prospective sessions](results/MEMORY_start.json)**

Memory adds a rule to [Ridge Rotation](ROTATION.md) that tracks how long a
large price move lasts. On the same 2,509 historical sessions, Memory
raised CAGR by 0.909 percentage points and reduced maximum drawdown by
0.830 points. Its excess Sharpe rose by 0.078. The uncertainty in these
differences remains large. There is no independent result yet.

## Development results

January 3, 2017 through December 24, 2026. All comparisons start at
$100,000 cash and include final liquidation. Fees apply on each side.
Delay means one more session between the signal and the closing auction.

| Portfolio | Fee | Delay | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe |
|---|---:|---|---:|---:|---:|---:|
| Matched ETF reference | 7 bp | Normal | 21.196% | 15.403% | 1.138 | 1.303 |
| Rotation | 7 bp | Normal | 23.264% | 10.981% | 1.419 | 1.610 |
| **Memory** | 7 bp | Normal | **24.172%** | **10.151%** | **1.497** | **1.692** |
| Rotation | 14 bp | Normal | 22.155% | 11.251% | 1.352 | 1.544 |
| Memory | 14 bp | Normal | 22.815% | 10.810% | 1.414 | 1.609 |
| Rotation | 7 bp | Extra | 21.999% | 11.069% | 1.339 | 1.530 |
| Memory | 7 bp | Extra | 23.467% | 10.389% | 1.442 | 1.635 |
| Rotation | 14 bp | Extra | 20.880% | 11.390% | 1.272 | 1.463 |
| Memory | 14 bp | Extra | 22.224% | 10.785% | 1.367 | 1.560 |

Memory led in seven of ten calendar years, counting the partial 2026
period. It trailed Rotation in 2017, 2019 and 2021. From 2017 through
2020 CAGR rose from 22.88% to 23.20%. From 2021 onward it rose from
23.57% to 24.88%. The later data influenced selection. The [original
77-session failure](ETF_RESULTS.md) remains recorded separately.

[Daily net returns](results/MEMORY_development.csv) ·
[Full metrics and audit](results/MEMORY_development.json) ·
[All 51 trials and controls](results/MEMORY_search.csv)

## What the signal measures

A sudden loss that disappears the next day and one that persists for
ten sessions can give very different information about sector leadership.
The [rule](scripts/ridge_memory/rule.py) tracks each move separately.
It uses the eight original ETFs and no additional price feed.

1. Begin with frozen Rotation. Count how often each close in the last
   21 sessions exceeded the highest of the **preceding** 63 closes. Compare
   GLD's count to UUP's. Divide the difference by five, clip to [0, 1]
   and average the last five scores. Transfer up to half of UUP to GLD
   in proportion to that average. Repeat with the lower of the SMH and
   QQQ counts versus UUP. Transfer up to a quarter of remaining UUP to SMH.
2. For SMH, QQQ, XLP, XLV and XLE, standardize each daily price return
   by the preceding 63 returns' sample standard deviation. Ignore the
   first standard deviation and retain the signed excess up to magnitude
   one. Track that move over the following ten closes, starting the next
   session. At each close multiply its score by the fraction of the move
   remaining, capped at one. Permanently remove it after the first close
   back at or through the pre-move price. Sum the surviving scores per ETF
   and average over five closes.
3. Subtract the mean growth score (SMH, QQQ) from the mean sector score
   (XLP, XLV, XLE). Clip to [0, 1] and halve it. Cut both growth allocations
   by this fraction. Shift the reduction to GLD only when its 63-session
   price change is positive. Otherwise keep cash.
4. Take the unused portion of Rotation's original 95% budget, limited to
   20 percentage points. Give each growth ETF half of that amount times
   its own score clipped to [0, 1]. Cash released in step 3 cannot fund
   this purchase. Only the five original traded ETFs can receive orders.

## Selection and uncertainty

The first 39 trials covered persistent moves, downside budgets, defensive
transfers and historical regressions of cross-asset participation.
Their results informed 12 combinations. Before evaluating those combinations
we chose to require higher CAGR, lower drawdown and higher excess Sharpe
than Rotation in all four execution settings, plus higher standard CAGR
and excess Sharpe from 2021 onward. Eight rules qualified. We selected
`mix_strong_confirm` for its highest minimum excess Sharpe across the
four settings. This was an adaptive development search.

[Paired 95% intervals](results/MEMORY_selection.json) use 5,000 circular
block draws with the same dates and Treasury deductions for every rule.
With 21-session blocks the conditional interval for Memory's excess Sharpe
is [0.971, 2.037]. Against Rotation, the CAGR gain spans −1.02 to +2.82
percentage points and the drawdown reduction spans −2.23 to +5.97 points.
The simultaneous interval for the Sharpe gain over Rotation spans **−0.140
to +0.296** using the largest absolute standardized centered deviation over
51 trials. With 63-session blocks it spans −0.118 to +0.274. These estimates
leave uncertainty from previous work and adaptive design unaccounted for.
They cannot establish a statistically significant gain over Rotation.

## Robustness and execution

- Annual turnover rose from 13.62× to 15.57×. Cumulative simulated fees
  rose from $29,089.98 to $34,705.56. Memory submitted 5,191 orders, with
  5,137 fills. Minimum available cash was $11.89 and marked exposure
  peaked at 95.42% as prices drifted. Closing-auction capacity, market
  impact and live fills remain unverified.
- A separate [implementation](scripts/ridge_memory/independent.py) keeps
  a queue of surviving moves and rebuilds record counts from slices. Across
  2,511 target dates, maximum absolute weight error was below 2 × 10⁻¹⁴.
  Independent share and cash accounting verified each order and daily
  return in all four scenarios. Maximum return error was below 6 × 10⁻¹⁶.
  Decimal rounding changed two submitted buy limits per scenario, with
  no change to quantities or fills.
- In [post-selection checks](results/MEMORY_stress.csv), Memory beat Rotation
  on all three measures at $10,000 and $1 million, at 21 bp per side and
  with two additional sessions of delay. Ten one-at-a-time changes to
  shock age, threshold, smoothing, cut size or idle budget gave excess
  Sharpes from 1.481 to 1.511. None replaced the chosen parameters.
- Removing the growth cut increased CAGR to 24.356% but raised drawdown
  to 10.894% and reduced excess Sharpe to 1.440. Removing the idle
  allocation lowered CAGR to 23.832%. These ablations hold the other
  transfers fixed.
- The original 4,988-session history, 179 cash distributions, split
  conventions and lagged DGS3MO reference remain pinned. Using the six
  [revised December 24 prices](results/MEMORY_revision.json) from the
  December 27 review changed the final net return by +1.698 bp. Prior
  returns, drawdown and desired opening share counts were unchanged.
  The revision is a sensitivity check only.

## Frozen prospective comparison

The [code lock](scripts/ridge_memory/LOCK.sha256) links Memory to the
original Rotation checkpoint. Preserve all [PR #5 rules](ETF_VALIDATION.md),
[Ridge and Guard](RIDGE.md) and [Rotation](ROTATION.md). V2 remains primary.
Memory is one additional secondary rule on the same dates. Report every
result and treat them as correlated. Do not select endpoints, tune on
future returns or count these books as independent replications.

Start December 28, 2026 and assess only the first 252 complete US sessions.
Use the original $100,000 cash account, whole-share orders sized from
prior closes, 8% rebalance threshold for Memory, 3% limit-on-close buy
premium, market-on-close sales, settlement delays, ex-date receivables
and actual payment dates. No borrowing or cash yield. Use 7 bp per side
including final liquidation and report the three additional stress cases.
At the fixed end require both Sharpes ≥ 2 and strictly higher elapsed-day
CAGR and smaller maximum daily drawdown than the matched long-only ETF
reference. Report 5,000 paired 21-session block intervals. Interim marks
remain provisional.

## Reproduction and checkpoints

From the repository root, supply the unmodified normalized inputs in
[ETF_VALIDATION.md](ETF_VALIDATION.md) and [ETF_CHECKPOINT.md](ETF_CHECKPOINT.md).
Keep provider tables and working directories outside Git. An optional
`--revision` file is the separate December 27 vintage used by Rotation.

```bash
export PYTHONPATH=campaign
inputs=(--extension "$EXT" --distributions "$ACTIONS" --rates "$RATES")
python -m scripts.ridge_memory.replay "${inputs[@]}" --development --output "$DEV"
cmp "$DEV/net.csv" campaign/results/MEMORY_development.csv
cmp "$DEV/rotation/net.csv" campaign/results/ROTATION_development.csv
python -m scripts.ridge_memory.research.screen "${inputs[@]}" --jobs 4 --output "$SEARCH"
python -m scripts.ridge_memory.research.stress "${inputs[@]}" --output "$STRESS" --revision "$REVISED_EXT"
python -m pytest -q campaign/bt/tests/test_champion_memory.py
```

For the first actual session use `campaign/results/MEMORY_start.json`
as `PREVIOUS`. Check official exchange notices, every new close against a
second source, all splits and issuer distributions, and Treasury releases
through the lag cutoff. Append verified observations to copies of the
original inputs. Use the [independent checks file](ETF_CHECKPOINT.md)
and actual timestamp with offset. Stop for missing or conflicting evidence.

```bash
python -m scripts.ridge_memory.replay --extension "$UPDATED_EXT" \
  --distributions "$UPDATED_ACTIONS" --rates "$UPDATED_RATES" --checks "$CHECKS" \
  --previous "$PREVIOUS" --as-of "$OBSERVED_AT" --output "$FRESH"
```

The [runner](scripts/ridge_memory/replay.py) runs the unchanged Rotation
evaluator, including the registered [champion_forward.py](scripts/champion_forward.py)
from session two. It verifies previous returns and writes both books
together only after all checks succeed. Preserve the entire output tree,
including `rotation/checkpoint.json` and both daily files. On the next run
use the top-level `checkpoint.json` from the last verified output.
