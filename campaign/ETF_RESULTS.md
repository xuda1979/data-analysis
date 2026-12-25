# ETF-only results for PR #5

**The first challenger failed its reserved test.** The revised model (V2)
improves historical return and drawdown. Neither model has verified an
out-of-sample Sharpe of 2. Keep the champion designation unchanged.

## One-time test

[Commit 9459f50](https://github.com/xuda1979/data-analysis/commit/9459f50bc7ab0397be2c08739ccee0a28fdb20e8)
froze the first challenger, the [protocol](ETF_VALIDATION.md), and input
checksums before scoring the reserved returns. The first five extension
sessions fill the gap after the August cutoff. The test starts September 8
and ends December 24, 2026. Each book starts with $100,000 in cash and
liquidates at the end. This short historical holdout contains 77 sessions.

| Book | Period return | Max drawdown | Excess Sharpe | Zero-rate Sharpe |
|---|---:|---:|---:|---:|
| Matched reference | −9.45% | 15.27% | −1.91 | −1.68 |
| Frozen breadth rule | −10.52% | 16.00% | −1.94 | −1.73 |
| V2, retested after seeing losses | −3.90% | 10.80% | −1.15 | −0.86 |

The reference uses PR #5's original ETF signal with short UNG disabled.
The cash ledger, whole shares, delayed fills and distributions apply equally
to both sides. The earlier 16.17% simulation included a short, fractional
shares and price returns on a different calendar. The physical gas simulations
were excluded from this work.

SMH, QQQ and GLD contributed losses of $4,238, $3,783 and $2,860 to the
frozen book before income and fees. Its peak and trough were October 6 and
November 20. A second implementation matched every order and holding.
The ten-session paired bootstrap gives a conditional 95% excess Sharpe
interval of [−4.63, 1.15]. This is a test of a single rule over a short
market regime. The outcome does not establish long-term expected performance.

[Net returns](results/ETF_reserved.csv) · [Full results and costs](results/ETF_validation.json)

## What changed for V2

The first model assigned capital to a declining gold fund and Treasuries
even when the stocks it held were also falling. V2 removes Treasuries and
checks each remaining position against its own price history.

- Split growth exposure 75% SMH and 25% QQQ. For each, use the prior
  model's 200-session trend and volatility adjustment. Add 60% times the
  fraction of the last three sessions that hit 21-day lows, reduced when
  annualized volatility exceeds 25%.
- Reduce a position when its price is below the 50-day average and also
  either below its 200-day average or down from the 42-day high by more
  than 12% for stocks or 4% for gold. Average the last three flags. Three
  consecutive flags reduce exposure by 75%.
- Allocate up to 60% of the portfolio to GLD from remaining capital, reduced
  for volatility and the same weakness rule. Allocate up to 60% to UUP from
  what remains when it trades above its 200-day average. Keep other cash idle.
- Normalize gross weights to at most one and scale by 95%. Skip trades if
  the sum of absolute order values is below 8% of NAV. Liquidation always runs.

These choices followed extensive searches over ETF allocations, trend
filters, lookbacks, volatility estimates and trading thresholds. V2 used
the first test's failure to redesign exposure. **All V2 results through
December 24 are development results**, including the table above.

## Historical comparison

January 3, 2017 to December 24, 2026, 2,509 common US equity sessions.
CAGR uses elapsed days. Sharpe uses sample standard deviation and a
lagged Treasury benchmark. Drawdown includes opening capital.

| Scenario | CAGR | Max drawdown | Excess Sharpe |
|---|---:|---:|---:|
| Matched reference | 21.20% | 15.40% | 1.14 |
| V2 | 22.59% | 13.15% | 1.23 |
| V2, double fees to 14 bp | 21.73% | 14.02% | 1.19 |
| V2, one extra session of signal delay | 21.47% | 13.61% | 1.17 |
| V2, $10,000 starting capital | 22.27% | 13.15% | 1.23 |
| V2, no distributions | 21.72% | 13.24% | 1.19 |

With no risk-free subtraction the matched Sharpe rises from 1.30 to 1.40.
V2's peak exposure was 95.78%. Turnover rose from 9.38 to 10.83 times NAV
per year. An independent replay matched all 2,524 orders, including 2,476
fills, with daily return differences below 6 × 10⁻¹⁶. The 5,000 paired
21-session block resamples give 95% intervals of [−0.85, 3.73] percentage
points for the 252-session annualized return gain and [−2.57, 6.06] points
for drawdown reduction. Both include zero. The conditional V2 excess Sharpe
interval is [0.65, 1.81]. Selection bias makes these diagnostics optimistic.

On the original January 2017–August 2026 comparison window, V2 earned
23.80% CAGR with 13.15% drawdown against 23.09% and 13.64%. On the later
January 2021–August 2026 window it earned 26.29% with 11.78% drawdown
against 24.36% and 13.07%. The first challenger on that later window
earned only 17.84% with a 24.40% drawdown.

[Development returns](results/ETF_development.csv) · [Annual results, input hashes and paired intervals](results/ETF_forward_development.json)

## Execution and audit trail

All orders use prior data. The ledger models sell orders at the closing
auction and a 3% limit above the prior mark for buys. It reserves enough
cash at the limit, holds back sale proceeds and charges 7 bp on actual
traded value. No leverage, unverified borrow, gas quotes or cash yield.
Actual priority, liquidity at the close, taxes and order acceptance remain
unverified. The historical SMH series includes a predecessor with
[100-share lots](https://www.sec.gov/Archives/edgar/data/728612/000094787107001093/posam_081207-semiconductor.htm).
The ledger handles those lots, the [2011 exchange](https://www.vaneck.com/distributions/etfs/smh-holdrs-transaction-tax-information-Dec2011-pdf/)
and May 2023 split. The earlier price-only run is a development diagnostic.

- The 2026 extension uses ChartExchange historical tables for
  [SMH](https://chartexchange.com/symbol/nasdaq-smh/historical/),
  [QQQ](https://chartexchange.com/symbol/nasdaq-qqq/historical/),
  [GLD](https://chartexchange.com/symbol/nyse-gld/historical/),
  [TLT](https://chartexchange.com/symbol/nasdaq-tlt/historical/),
  [UUP](https://chartexchange.com/symbol/nyse-uup/historical/),
  [XLP](https://chartexchange.com/symbol/nyse-xlp/historical/),
  [XLV](https://chartexchange.com/symbol/nyse-xlv/historical/) and
  [XLE](https://chartexchange.com/symbol/nyse-xle/historical/).
  The [NYSE calendar](https://www.nyse.com/trade/hours-calendars)
  governs sessions. A cross-check against Stock Analysis matched 394
  of 400 closing marks to half a cent. All six differences were December 24.
  Substituting that day's alternate marks changed the frozen return from
  −10.524% to −10.503% and the reference from −9.453% to −9.451%.
- Use the most recent Stock Analysis distribution tables for
  [QQQ](https://stockanalysis.com/etf/qqq/dividend/),
  [SMH](https://stockanalysis.com/etf/smh/dividend/),
  [TLT](https://stockanalysis.com/etf/tlt/dividend/) and
  [UUP](https://stockanalysis.com/etf/uup/dividend/), supplemented by
  [Dividend History](https://dividendhistory.org/payout/TLT/) for older
  records. Divide earlier SMH cash amounts by two when quoted per old
  share. Use the split-adjusted amount only once. The simulation credits
  distributions on ex-dates, retaining unpaid claims in NAV. The frozen
  book had $488.50 in receivables at liquidation. Use
  [DGS3MO](https://fred.stlouisfed.org/data/DGS3MO) for excess returns.
- The public snapshots can be revised. The [input specification](ETF_VALIDATION.md)
  includes the original hashes. The committed files contain derived returns.
  The tests recompute return, drawdown and
  Sharpe from those files without a network connection. Rebuilding trades
  and holdings requires the historical inputs.

## Run and evaluate future observations

```bash
python -m pytest -q campaign/bt/tests/test_champion_etf.py
python campaign/scripts/champion_etf.py --extension extension.csv --distributions actions.csv --output first-run
python campaign/scripts/champion_forward.py --extension extension.csv --distributions actions.csv --output development
python campaign/scripts/etf_evidence.py first-run development campaign/results
```

V2's first independent window begins December 28, 2026. Keep its first
252 market sessions, including every loss. Append normalized quotes through
the latest complete session, reconcile splits and distributions, and supply
the official calendar starting December 28 and updated Treasury observations.
The calendar must include at least 252 dates. Treat interim results as
diagnostics. Each run replays from initial cash. At the end, require higher
CAGR and lower maximum drawdown than the matched reference and both
measures of Sharpe at least 2. Report uncertainty and execution sensitivity
alongside any pass. Any subsequent revision starts a separate future window.

```bash
python campaign/scripts/champion_forward.py --extension updated.csv --distributions updated-actions.csv \
  --rates DGS3MO.csv --calendar sessions.csv --output forward-check
```
