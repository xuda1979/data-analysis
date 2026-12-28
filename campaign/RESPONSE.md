# Ridge Response

**December 28, 2026 · [0 of 252 scored sessions](results/RESPONSE_start.json)**

Response reallocates within two pairs of ETFs when other markets are under
stress. It keeps Ridge Memory's total growth, defensive, bond and cash
targets. On development data it raised CAGR by 0.240 percentage points,
reduced maximum drawdown by 0.122 points and reduced turnover by 4.85%.
The excess Sharpe gain of 0.016 is small relative to its uncertainty.

**The wealth advantage depends on 2026.** Response trailed Memory in
each year from 2022 to 2025. Through 2025 its marked wealth was 0.58%
lower. After including 2026 through December 24 and liquidating both
portfolios, it was 1.94% higher. No independent performance claim follows.

## Matched development results

January 3, 2017 to December 24, 2026, 2,509 sessions. Each book starts with
$100,000 in cash. Costs are per side, including final liquidation.
The extra delay uses targets one session older under the same order rules.

| Portfolio | Fee | Extra delay | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe |
|---|---:|---|---:|---:|---:|---:|
| Matched reference | 7 bp | No | 21.196% | 15.403% | 1.138 | 1.303 |
| Memory | 7 bp | No | 24.172% | 10.151% | 1.497 | 1.692 |
| **Response** | **7 bp** | **No** | **24.412%** | **10.029%** | **1.512** | **1.708** |
| Memory | 14 bp | No | 22.815% | 10.810% | 1.414 | 1.609 |
| Response | 14 bp | No | 23.118% | 10.638% | 1.434 | 1.629 |
| Memory | 7 bp | Yes | 23.467% | 10.389% | 1.442 | 1.635 |
| Response | 7 bp | Yes | 23.792% | 10.282% | 1.463 | 1.656 |
| Memory | 14 bp | Yes | 22.224% | 10.785% | 1.367 | 1.560 |
| Response | 14 bp | Yes | 22.514% | 10.545% | 1.386 | 1.579 |

[Daily returns](results/RESPONSE_development.csv) ·
[Metrics and reconciliation](results/RESPONSE_development.json) ·
[Year contributions and revisions](results/RESPONSE_diagnostics.json)

## What changes

The [registered rule](scripts/ridge_review/rule.py) starts with the frozen
[Memory](MEMORY.md) weights. It asks which asset in each pair has held up
better on days when a separate group was under pressure.

1. Standardize each one-day price return by the sample standard deviation of
   the preceding 63 returns. Cap each standardized return at ±3.
2. For GLD versus UUP, measure stress by the negative mean of SMH and QQQ.
   For SMH versus QQQ, use the negative median of XLP, XLV and XLE. Subtract
   half a standard deviation from each stress score and clip to [0, 1].
3. In each pair, cap each standardized return at ±1 before subtracting the
   second from the first. Sum the differences weighted by same-day stress
   over the last 63 sessions. Divide by the total stress weight plus four,
   shrinking the score toward zero when stress has been rare.
4. Average five consecutive scores. Transfer a fraction of the weaker
   asset's existing target to the stronger asset. Use the absolute score
   capped at 50% within GLD/UUP and 25% within SMH/QQQ. Leave TLT alone.

Only observations through the preceding close can affect an order.
No new instruments, external forecasts or fitted parameters are required.

## Discovery and limitations

The [search](results/RESPONSE_search.csv) retained all 48 candidates and
two controls under four execution scenarios. The initial 32 rules tested
six filters for accumulated allocation changes, eight responses to stress,
ten drawdown recovery rules and eight ways to smooth targets. Early stress
results motivated 16 joint variants. The whole period informed selection.

Before scoring, we required strictly higher CAGR and excess Sharpe and
strictly smaller drawdown than Memory under all four settings, lower
standard annual turnover, and a higher standard excess Sharpe both through
2020 and from 2021 onward. Four rules qualified. The largest minimum
excess Sharpe across execution settings selected `joint_50_25_0`. Its
final zero means no transfer from UUP into SMH. The 2021 onward excess
Sharpe gain was only 0.0015 and CAGR fell from 24.88% to 24.71%.

[Paired resampling](results/RESPONSE_selection.json) used 5,000 circular
block draws. The simultaneous 95% interval for the excess Sharpe difference
versus Memory was **[−0.101, +0.132]** for 21-session blocks and
[−0.102, +0.133] for 63-session blocks. The adjustment covers this family
of 48 rules. Earlier searches and adaptive design add further uncertainty.
With 21-session blocks the conditional CAGR difference spans −0.99 to
+1.42 points and drawdown reduction spans −1.57 to +1.44 points.
No rule reached an excess Sharpe of 2.

- Standard turnover declined from 15.57× to 14.82× per 252 sessions.
  Simulated fees fell from $34,705.56 to $33,137.69. Minimum available
  cash was $9.58. Market impact and actual closing fills remain unknown.
- In [26 additional checks](results/RESPONSE_stress.csv), Response led on
  all three metrics at $10,000 and $1 million and at 21 bp per side.
  With two extra sessions of delay at 7 bp, drawdown **rose** from
  10.13% to 10.37%. Twelve individual parameter changes yielded excess
  Sharpes from 1.498 to 1.519. Removing the growth transfer reduced CAGR
  to 24.13%. No diagnostic changed the selection.
- A separate [calculation](scripts/ridge_review/independent.py) using
  direct price slices agreed on 2,511 target dates to within 2 × 10⁻¹⁵.
  Independent accounting reconciled every order and day, including 5,113
  standard orders and 5,062 fills. Maximum daily return error in the four
  settings was below 5 × 10⁻¹⁶. Exact-cent arithmetic changed three
  standard buy limits and no quantities or fills.
- The 4,988 historical sessions from March 2007, split conventions,
  179 dated distributions and lagged Treasury observations retain their
  frozen hashes. The later December 27 snapshot agreed on all 400 paired
  closing observations with the second source. Substituting its six
  December 24 revisions for sensitivity analysis changed Response's
  final return by +1.636 bp and left every earlier return unchanged.
  The original observations remain in force.

## Two fixed prospective comparisons

The [new runner](scripts/ridge_review/replay.py) calls the unchanged
Memory runner, which includes [Rotation](ROTATION.md), [Ridge and Guard](RIDGE.md)
and the registered [champion_forward.py](scripts/champion_forward.py)
from session two. Keep V2 primary, preserve the [failed holdout](ETF_RESULTS.md)
and use the [original matched long-only reference](ETF_VALIDATION.md).

| Cohort | First session | Scheduled session 252 | Output |
|---|---|---|---|
| Original through Memory | Dec 28, 2026 | Dec 28, 2027 | `memory/` and `memory/rotation/` |
| Fresh reference, Memory and Response | Dec 29, 2026 | Dec 29, 2027 | Top level |

December 28 is a required warmup observation for the second cohort.
All three new accounts independently start with $100,000 on December 29.
No opening holdings, receivables or unsettled proceeds carry over.
Use whole shares, prior-close sizing, limit-on-close buys with a 3%
premium, market-on-close sales, delayed settlement and actual cash events.
Preserve the 8% rebalance threshold for Memory and Response and zero
for the reference. No leverage or cash yield. Charge 7 bp per side and
report all three stresses. Only session 252 liquidates each cohort and
evaluates both Sharpes ≥ 2, strictly higher elapsed-day CAGR and lower
maximum drawdown than that cohort's reference. Use paired 21-session
intervals. Treat overlapping results as correlated. Never tune on these
returns or select an endpoint. Interim checkpoints are provisional.

## Reproduction

From the repository root, use the private normalized inputs specified in
[ETF_VALIDATION.md](ETF_VALIDATION.md) and [ETF_CHECKPOINT.md](ETF_CHECKPOINT.md).
Keep source tables outside Git. The two December 27 snapshots are only
needed for the last diagnostic command.

```bash
export PYTHONPATH=campaign
data=(--extension "$EXT" --distributions "$ACTIONS" --rates "$RATES")
python -m scripts.ridge_review.replay "${data[@]}" --development --output "$DEV"
cmp "$DEV/net.csv" campaign/results/RESPONSE_development.csv
python -m scripts.ridge_review.search "${data[@]}" --output "$SEARCH"
python -m scripts.ridge_review.stress "${data[@]}" --output "$STRESS"
python -m scripts.ridge_review.diagnostics "${data[@]}" --revision "$REVISED" --overlap "$OVERLAP"
python -m pytest -q campaign/bt/tests/test_champion_{canonical,response}.py
```

For the first run after a complete close use
`campaign/results/RESPONSE_start.json` as `PREVIOUS`. On every subsequent
run use the last verified top-level `checkpoint.json`. Preserve each entire
output directory, including both nested checkpoints and all daily files.

```bash
python -m scripts.ridge_review.replay --extension "$UPDATED_EXT" \
  --distributions "$UPDATED_ACTIONS" --rates "$UPDATED_RATES" --checks "$CHECKS" \
  --previous "$PREVIOUS" --as-of "$OBSERVED_AT" --output "$FRESH"
```

Verify exchange notices, every closing price with an independent source,
splits, issuer distributions and Treasury observations before appending data.
Use the actual observation timestamp including UTC offset. Stop on missing
evidence or a conflict. Check [NYSE](https://www.nyse.com/trade/hours-calendars)
and [Nasdaq](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule)
for calendar changes before advancing.

The [preflight](scripts/ridge_review/canonical.py) addresses two gaps.
The original byte-level prefix check can omit an unpadded date accepted by
the CSV parser. It now runs only after validation of ISO dates, LF endings,
cutoffs and full-file coverage. An exchange holiday can also have a
Treasury observation. Supply each weekday through the two-day lag cutoff
using [FRED DGS3MO](https://fred.stlouisfed.org/data/DGS3MO), including
only provider-published dots for missing releases. Wait for evidence
at the right edge. Do not manufacture rows. The [lock](scripts/ridge_review/LOCK.sha256)
pins the new checks and links the prior registration.
