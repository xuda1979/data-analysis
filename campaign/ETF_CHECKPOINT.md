# Two prospective ETF tests, both pending

December 25, 2026. **Zero of 252 sessions are available.** The [last checkpoint](results/ETF_checkpoint.json)
covers data through December 24. There is no forward return yet.
[The 77-session failure](ETF_RESULTS.md) stands. V2, its matched long-only
reference and the original evidence remain as at
[e0c904c](https://github.com/xuda1979/data-analysis/commit/e0c904c448d92f7d7e40737f12c729a6e9446a26).

The older “New Defensive” and “New Balanced” labels refer to the 75% and
100% [physical gas simulations](CHAMPION_DRAWDOWN.md). Their 2.75 zero-rate
Sharpes depend on treating successive delivery windows as interchangeable.
Using UNG in the standard simulation gave 0.79. Neither enters these tests.

## Registration before the first close

Keep V2 primary. Register **Dollar** as a separate secondary test in this commit.
Each starts from $100,000 cash on December 28, 2026 and uses its first 252
completed US equity sessions. Both use the same future dates, so successes
would be correlated. Report both outcomes, including failures. Do not select
a subperiod, change a model, pool the two results or count them as independent
replications. A later rule needs a separate future registration.

[Dollar](scripts/etf_dollar.py) addresses two problems with V2. It can miss a
rebound while waiting for a long trend to turn, and gold can weaken alongside
equities when the dollar strengthens.

1. Begin with V2. For SMH and QQQ divide the trailing 21-session close return
   by the sample standard deviation of 21 daily price returns times √21.
   Select the higher positive score, preferring SMH in a tie. If neither is
   positive choose neither. Scale the selected indicator by the smaller
   of one and 25% divided by annualized 21-session volatility. Average the
   last three scaled indicators per fund. Apply those fractions to the unused
   portion of V2's 95% budget.
2. Compute the same score for UUP. Clip each observation to [0, 2], average
   ten observations and divide by four. Transfer that fraction of SMH,
   QQQ and GLD to UUP. All calculations end at the previous close.
3. Use V2's 8% rebalance threshold. Keep the matched reference at zero.
   Keep [all other trading and scoring rules](ETF_VALIDATION.md) fixed,
   including cash settlement, whole shares, no cash yield or borrowing,
   distributions, 7 bp per side and final liquidation. Report 14 bp and
   an extra session of signal delay separately.

Only the complete test can pass. Require **both** zero-rate and excess
Sharpe ≥ 2, higher elapsed-day CAGR and smaller daily maximum drawdown
than the matched reference on the same dates. Keep individual conditional
95% intervals and identify the two comparisons when interpreting them.

## Development only

January 3, 2017 through December 24, 2026, 2,509 common sessions.

| Rule and stress | CAGR | Maximum drawdown | Excess Sharpe | Zero-rate Sharpe |
|---|---:|---:|---:|---:|
| Matched reference | 21.20% | 15.40% | 1.138 | 1.303 |
| V2 | 22.59% | 13.15% | 1.234 | 1.403 |
| Dollar | 22.68% | 12.46% | 1.332 | 1.515 |
| Matched reference, 14 bp | 20.40% | 15.55% | 1.096 | 1.261 |
| Dollar, 14 bp | 21.54% | 13.15% | 1.266 | 1.450 |
| Matched reference, extra delay | 20.94% | 15.11% | 1.121 | 1.287 |
| Dollar, extra delay | 21.57% | 12.40% | 1.266 | 1.450 |

[Search record](results/ETF_search_development.csv) contains 97 exploratory
specifications including overlaps. The groups cover leadership, unused cash,
dollar and bond signals, equity recovery, symmetric currency responses,
combined rules and downside controls. No excess Sharpe reached 2.
The selected combined row is `10_0.25_0.25` (averaging days, equity
volatility budget, currency coefficient). Shortening the average to three
days gave 1.335 excess Sharpe but higher annual turnover (14.75× versus
13.06×) and worse minimum stressed Sharpe. Selection used the full period.
Dollar trailed the reference on CAGR through 2020 and trailed V2 under
double fees. The base-case CAGR gain over V2 was just 0.096 percentage points.

5,000 paired circular resamples of 21-session blocks gave a conditional
95% excess Sharpe interval of [0.74, 1.92]. Relative to the reference,
the 252-session annualized return gain was between −1.75 and +4.92
percentage points and drawdown reduction between −1.58 and +10.21 points.
Both differences include zero. These intervals ignore model selection.

[Daily net returns](results/ETF_dollar_development.csv) · [Scores, cost totals and replay errors](results/ETF_dollar_development.json)

## Checks before registration

- Rebuilt the [two normalized inputs](ETF_VALIDATION.md) from the specified
  free providers. Both hashes matched. Both historical reports and the two
  original return files reproduced byte for byte. The eight series covered
  4,988 common sessions from March 1, 2007, including signal warmup.
- Of 1,320 overlapping ChartExchange and archive closes in 2026, one TLT
  price on March 18 differed by one cent. For the 400 Stock Analysis checks,
  six December 24 prices differed by over half a cent. The alternate marks
  left the initial whole-share target counts unchanged but could change buy
  limits. Retain the registered sources and cutoffs. The differences remain
  unresolved. Check any new discrepancies before scoring.
- Rebuilt 179 cash actions. All 18 traded-fund distributions in 2026 matched
  ChartExchange ex-dates and rounded amounts within $0.0005. Checked
  [VanEck distributions](https://www.vaneck.com/us/en/investments/semiconductor-etf-smh/),
  [SMH's May 2023 split](https://www.vaneck.com/us/en/press-releases/smh-vaneck-semiconductor-etf-share-split-press-release.pdf),
  [XLE's December 2025 split](https://www.ssga.com/library-content/products/fund-docs/etfs/us/information-schedules/ap-notice/notice-to-aps-stock-splits-11-21-25.pdf)
  and [UUP's 2024 payment](https://www.sec.gov/Archives/edgar/data/1371571/000119312526083557/uup-20251231.htm).
  No claim transfers from historical holdings into a fresh book.
- Rebuilt the [DGS3MO](https://fred.stlouisfed.org/data/DGS3MO) history
  from December 27, 2016 through December 22, 2026. All 2,509 lagged
  elapsed-day reference deductions agreed. No cash income is added.
- The [independent implementation](scripts/champion_reconcile.py) rebuilds
  signals from trailing slices and tracks physical shares and daily P&L.
  It checked all nine paths across three books and three execution scenarios.
  Dollar submitted 3,964 orders with 3,911 fills at 7 bp. The largest daily
  return discrepancy across all nine paths was below 5 × 10⁻¹⁶.
  The closing auction assumptions remain unverified in actual trading.

## Reproduction

Use the repository root. Store CSV inputs and working outputs outside Git.
In addition to the [normalized prices and actions](ETF_VALIDATION.md), use
a FRED CSV with header `observation_date,DGS3MO` from December 14 through
December 22, 2026 (two decimal places, LF). Use the original snapshots for
development. Do not truncate a forward file into a different training window.

```bash
python campaign/scripts/etf_checkpoint.py --extension extension.csv --distributions actions.csv \
  --rates rates-tail.csv --development --output development-check
python campaign/scripts/etf_checkpoint.py --extension extension.csv --distributions actions.csv \
  --rates rates-tail.csv --as-of 2026-12-25T00:00-05:00 --output initial-check
python -m pytest -q campaign/bt/tests/test_champion_{etf,checkpoint,reconcile}.py
```

Before each forward run verify [NYSE](https://www.nyse.com/trade/hours-calendars)
and [Nasdaq](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule)
sessions and special closures. The announced schedule gives December 28,
2027 as session 252. November 26, 2027 closes at 1 pm Eastern. If an exchange
changes the schedule, document the source and review the calendar before
resuming. Keep the count fixed. Do not skip an actual session.

Append observed closes and dated distributions through the last complete
session, preserving the original rows. Include FRED observations through the
two-calendar-day lag cutoff and any published holiday dots. Never fabricate
missing evidence. For each forward session include an independent review
row in `checks.csv` with columns
`date,SMH,QQQ,GLD,TLT,UUP,XLP,XLV,XLE,splits,cash_actions`.
Use separately observed closes, the count of new splits across the eight
symbols and confirmed traded-fund actions on that ex-date in
`symbol/YYYY-MM-DD/amount` format (payment date, separated by `|` for
multiple actions). Use `-` only for a verified no-action date. Check
sources for splits and issuer cash records even on days with no new
distributions. Halt for review on a new split, mismatch or gap.

```bash
python campaign/scripts/etf_checkpoint.py --extension updated.csv --distributions updated-actions.csv \
  --rates updated-rates.csv --checks checks.csv --previous campaign/results/ETF_checkpoint.json \
  --as-of "$OBSERVED_AT" --output "$FRESH_DIR"
```

Use the actual timestamp with UTC offset and last successfully verified
checkpoint. Preserve prior checkpoints when committing new evidence. The
[wrapper](scripts/etf_checkpoint.py) calls the frozen forward evaluator from
two sessions onward. On session one it audits opening fills and marks only,
since CAGR and sample Sharpe are undefined. Interim returns mark open holdings.
The frozen evaluator's provisional closing sale is separately reconciled
and never carried forward. Only session 252 liquidates the ongoing books and
publishes pass criteria. Keep future results separate from development.
