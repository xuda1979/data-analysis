# Can the corrected champion earn more with less drawdown and Sharpe at least 2?

**Only the gas spot simulation met all three goals.** The ETF-only model improved
return and drawdown but its Sharpe fell to 1.13. The spot result relies on the
ability to trade across different physical delivery windows. Keep the archived
champion and the [withdrawal of its performance claim](CHAMPION_AUDIT.md) unchanged.

[ETF-only follow-up](ETF_RESULTS.md) includes whole-share execution, settlement, cash distributions and the separately reserved test.

## Comparison on the same 4,806 dates

March 31, 2008 through August 28, 2026. Returns compound on the audit's
252-row convention. Drawdowns are positive loss magnitudes, measured daily
from the previous peak including starting capital. Sharpe uses simple returns,
sample deviation, a zero benchmark and annualization by the square root of 252.

| Book | Annual return | Max drawdown | Sharpe | Annual from 2017 | Sharpe from 2017 |
|---|---:|---:|---:|---:|---:|
| Corrected eight-sleeve comparison, lag 1 | 14.61% | 26.96% | 1.53 | 20.25% | 1.60 |
| Lower-risk spot simulation | **19.21%** | **4.01%** | **2.75** | 23.57% | 2.98 |
| Standard spot simulation | **26.20%** | **5.33%** | **2.75** | 32.32% | 2.98 |
| Calendar gas alone | 19.99% | 6.40% | 2.52 | 23.93% | 2.63 |
| ETF-only model | 16.17% | 13.94% | 1.13 | 22.25% | 1.37 |
| Move the spot rule to UNG | 5.19% | 10.66% | 0.79 | 6.59% | 0.93 |
| Archived calculation, biased | 23.86% | 3.30% | 3.78 | 27.22% | 3.66 |

The standard simulation exceeds the archived return but has a deeper drawdown.
Using elapsed calendar years instead gives 15.17%, 19.96%, 27.26% and 16.80%
for the corrected comparison, lower-risk, standard and ETF-only books respectively.
The standard simulation's Sharpe is 2.09 on compounded monthly returns and
2.58 over the audit's lagged Treasury yield proxy.

![Monthly worst losses from the running daily high for four portfolios](results/ITER61_drawdown.svg)

## Which return depends on gas?

The earlier champion's drifting allocations left the book exposed to a winter
gas short. The new simulation rebuilds its summer weekday idea and replaces
the other sleeves with a separately testable cross-asset portfolio. The gas
position is flat from December through March. Thursday and Friday positions
account for 79.6% of summed gross gas contributions.

[Platts' delivery conventions, page 4](https://www.spglobal.com/content/dam/spglobal/ci/en/documents/platts/en/our-methodology/methodology-specifications/natural-gas/us-canada-natural-gas-methodology.pdf)
explain why this matters. Friday gas normally covers multiple days of delivery.
Buying one delivery package and selling the next requires an inventory,
transport and settlement model. The simulation treats DHHNGSP quotes as if a
holding could be sold at the next mark. [UNG](https://www.uscfinvestments.com/ung)
uses futures, so its substitution is a test of whether the rule transfers.

| Change to standard simulation | Annual return | Max drawdown | Sharpe |
|---|---:|---:|---:|
| Double one-way cost to 14 bp and raise borrow to 10% | 23.25% | 5.71% | 2.47 |
| Reference gas prices and NAV ten observations back | 25.86% | 5.60% | 2.74 |
| Remove UNG volatility scaling | 26.13% | 5.42% | 2.68 |
| Add $0.005 per MMBtu traded | 21.11% | 6.19% | 2.27 |
| Add $0.01 per MMBtu traded | 16.21% | 10.29% | 1.79 |
| No gas positions on Thursday or Friday | 8.63% | 7.54% | 1.53 |
| Delay gas execution by one observation | 1.97% | 19.35% | 0.27 |
| Combine 14 bp, 10% borrow, $0.01, ten-mark reference and both execution delays | −8.75% | 83.56% | −1.00 |

I used hypothetical spreads to test execution sensitivity. The ETF-only book
has no DHHNGSP exposure. At 14 bp and 10% borrow it earns 14.85% with a
15.22% drawdown. At 21 bp and 10% borrow it falls to 13.67%. Disabling
shorts gives 14.73% and a 15.69% drawdown. Removing UUP increases annual
return by 0.22 percentage points and deepens drawdown by 3.76 points.

## How much risk to take in the simulation

I screened multiples of the two budgets together, in five-point steps from
60% through 125%. A multiple passes if it earns more than the corrected
comparison, has a shallower drawdown and reaches Sharpe 2 over both the full
period and 2017 onward, at both cost levels. The original comparison retains
its audited cost treatment. The 75% setting has the smallest drawdown among
the passing multiples. The 70% setting earns 19.99% from 2017 under stress,
just below the 20.25% comparison. These are historical choices.

| Budget | Annual return | Max drawdown | Annual at 14 bp and 10% borrow | Max drawdown at higher cost |
|---|---:|---:|---:|---:|
| 60% | 15.15% | 3.21% | 13.52% | 3.45% |
| 70% | 17.84% | 3.75% | 15.90% | 4.01% |
| 75% | 19.21% | 4.01% | 17.10% | 4.30% |
| 100% | 26.20% | 5.33% | 23.25% | 5.71% |
| 105% | 27.64% | 5.59% | 24.51% | 5.99% |
| 125% | 33.51% | 6.64% | 29.62% | 7.10% |

Budget multiples scale orders. The daily ledger rejects any closing gross
exposure above 100% of capital. The highest gross exposures observed at
75%, 100% and in the independent ETF book were 42.43%, 56.19% and 97.64%.
Their annual one-way turnovers were 22.99, 30.63 and 14.77 times capital.

## Rules and timing

- Gas weights at the 100% budget are +10%, +10%, −10%, −20% and +20% for
  Monday through Friday entries in April–September, halved in October–November.
  Multiply by the smaller of 1.25 and 3% divided by the most recent strictly
  prior 21-session standard deviation of daily UNG returns.
- Use 25% of the ETF basket in April–September and 35% otherwise. The
  ETF-only comparison uses 95% throughout. For the transfer test, net the
  calendar orders against UNG on its own trading dates.
- Split equity risk 2 to 1 across SMH and QQQ. Above each 200-day average,
  the fraction is its split times the smaller of 80% and 20% divided by its
  21-session annualized volatility. Fill unused capacity with GLD up to 60%,
  scaled down when its volatility exceeds 16%. Add up to 40% UUP from residual
  capacity above its 200-day average.
- From November through March on signal dates, short UNG when it is at or
  below its 126-day average and XLE is at or below its 200-day average. Size at
  6% divided by annualized volatility, capped at 15%. Scale longs to fit.
  For each equity, add its split times 40% times the share of the last three
  sessions at a 21-day low, scaled down above 25% volatility. Normalize gross
  to at most one before applying the budget.
- Compute ETF signals and fractional order quantities before the fill.
  Reference the previous ETF close and, for gas, the fifth previous observed
  price. For mixed books use portfolio value through that earlier gas date.
  Mark old units, fill on actual observation dates, charge 7 bp per side
  including entry, flips and liquidation, and debit 3% short borrow ACT/365.
  Hold units between marks. No cash yield, margin borrowing or future sizing.
  Gas liquidates August 25 and ETFs August 28. The simulated fills assume
  access to those marks, fractional units, available shorts and no market impact.

## What the history can support

The simulation rules were chosen after examining both periods. Exploratory
screens included over 58,000 gas and diversification combinations and thousands
of ETF configurations. There is no untouched holdout. Reinitializing in 2017
yields 32.29% for the standard simulation and 22.19% for ETFs. Through 2022
the full-history paths earned only 20.11% and 11.70% respectively. The
standard, lower-risk and ETF books beat the comparison in 14, 11 and 9 of
17 complete calendar years. In 2022 the ETF book lost 11.28% while the
comparison gained 9.66%.

Across 5,000 paired circular resamples of 63 rows per block, the standard
simulation's conditional Sharpe interval is 2.27–3.22. For the ETF book it
is 0.75–1.52. The ETFs improved both annual return and drawdown in 44.66%
of resamples and passed all three full-period tests in none. The intervals
ignore strategy selection, market feasibility and changes in regime. The
[full results](results/ITER61_drawdown.json) also report 252-row blocks,
calendar years, input hashes, fresh starts, timing tests and all budget steps.

The ETF archives are price-only snapshots without a complete distribution
ledger. For example, [UUP paid a December 2024 distribution](https://www.sec.gov/Archives/edgar/data/1371571/000119312526083557/uup-20251231.htm).
[SMH changed structure in December 2011](https://www.vaneck.com/distributions/etfs/smh-holdrs-transaction-tax-information-Dec2011-pdf/).
A fresh start on October 5, 2012, after a new 200-session history, gives
17.90% annualized, 13.94% drawdown and 1.22 Sharpe for the ETF book.
A tradable result would require executable contract or fund prices with
distributions and borrow, plus evaluation after the rules were frozen.

## Reproduce from the repository root

Use the [audit environment](CHAMPION_AUDIT.md#reproduce-offline). Matplotlib
is needed only for the optional chart.

```bash
python campaign/scripts/champion_drawdown.py --output drawdown-replay
python campaign/scripts/champion_drawdown_chart.py drawdown-replay
python -m pytest -q campaign/bt/tests/test_champion_drawdown.py
```

The first command writes the JSON, daily returns, detailed holdings and
compressed instrument ledgers for the standard, defensive, gas-only, ETF
and transfer books. The ledgers label physical marks `SPOT_PROXY`. A trade
records the assumed fill. A mark or borrow row records the previous quote
with both endpoints available separately. Rows report costs, turnover and
gross contributions as fractions of opening capital. Reading the ledgers
back reproduces the daily portfolio returns within 6 × 10⁻¹⁶. The runner
rejects discrepancies of 10⁻¹² or larger and refuses to reuse an output directory.
