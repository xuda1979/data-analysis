# ETF validation protocol for PR #5

The first commit containing this protocol freezes the evaluation before the
reserved returns are inspected. Use the unchanged strategy at that commit
for the first comparison. Later rules require a new evaluation period.

## Frozen comparison

- The challenger is `signals(..., baseline=False)` in
  [champion_etf.py](scripts/champion_etf.py). Split the growth budget equally
  between SMH and QQQ, scaling each by its trend and the fraction of SMH, QQQ,
  XLP, XLV and XLE above their 200-session averages. Average 21-session
  volatility and the annualized root mean square of positive moves with
  symmetric variance scaling. Cap the growth weights, add the previous
  model's 21-day low signal, and allocate unused capacity to TLT when its
  63-session correlation to QQQ is negative, then GLD and trending UUP.
  Reserve 4% of the target budget. Ignore target changes below 16% in
  aggregate absolute traded weight.
- Use PR #5's ETF allocation from 21ab83e as the reference, with the short
  UNG position disabled for both feasibility and comparability. Keep the
  original 95% budget and daily rebalance. Both use the same cash account,
  dates, costs, distribution treatment and auction assumptions. Neither book
  uses physical gas, synthetic marks, short sales, borrowing or interest income.
- For both, start each replay in cash with $100,000. Fix whole-share quantities
  from the previous session. Buy with limit-on-close orders up to 3% above
  the prior mark. At or above the limit, assume no fill. Sell market-on-close.
  Include 7 bp per side on all fills and terminal liquidation, hold sale proceeds
  back for 4/3/2 sessions across the T+3/T+2/T+1 regimes and spend dividends
  only after payment. Recognize receivables on ex-dates. Prices are adjusted
  for splits. SMH order lots reflect its predecessor and the 2023 split.
- Report actual-day CAGR, raw period return, maximum daily drawdown from
  initial capital, and both zero-rate and excess Sharpe with 252 sessions and
  sample standard deviation. Use dated DGS3MO observations lagged two
  calendar days, multiplied by actual elapsed days / 365. The first row
  carries one day. A historical pass requires both Sharpes at least 2,
  strictly higher CAGR and strictly smaller maximum loss than the matched
  reference in the same window. Stress at 14 bp, one more signal session,
  $10,000 capital and zero distributions. Use paired circular block intervals.
- Development with price returns ends December 31, 2020. This includes
  thousands of exploratory comparisons. Report 2017 onward and January 2021
  through August 28, 2026 as retrospective tests. These dates influenced
  earlier work in the repository. Rolling forecasts only use earlier closes.
- For the one-time reserved comparison, start September 8, 2026, after the
  last ETF archive date and Labor Day. End December 24, 2026. The extension
  begins August 31 for signal continuity. No rule changes or repeated
  selection on these outcomes. This is a short historical holdout, not a
  live track record. For sustained confirmation require an independent
  post-freeze evaluation covering at least 252 sessions. Never select a
  passing subperiod or reclassify a failed experiment as confirmation.

## Fixed data inputs

The new normalized inputs were staged separately with dates and checksums
available during development. Model selection excluded the reserved returns.
The August overlap was checked against the archive. Keep raw provider data
out of Git. Use the following UTF-8, LF-terminated, comma-delimited inputs.

- Daily closing prices from ChartExchange historical tables, sorted by date.
  Columns `date,SMH,QQQ,GLD,TLT,UUP,XLP,XLV,XLE`, ISO dates, five decimals,
  82 sessions. SHA-256 `55b1fd65a0f976b804c2cd734aeaf474d13ac73a0409c9ae2e7eb62b65823afd`.
- Cash actions from Stock Analysis dividend tables supplemented by earlier
  DividendHistory.org entries. Columns `ex_date,pay_date,symbol,amount`,
  grouped by QQQ, SMH, UUP, TLT then ascending ex-date from 2017. Use
  seven-decimal USD amounts per split-adjusted unit. SHA-256
  `2e6e884f7b61a05ddf587682fce20954f7cf336b3f865b0084fa0df992d6c85d`.
- Without those inputs the command replays only the repository's historical
  price series. That run cannot establish the reserved outcome.

```bash
python campaign/scripts/champion_etf.py --extension extension.csv --distributions actions.csv --output etf-replay
```
