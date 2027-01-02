# Does buying Treasury duration before month end improve Retest?

**January 2, 2027 · Rejected in development.** The [fixed proposal](https://github.com/xuda1979/data-analysis/commit/94f52b95891eb103d96c34570fa5a7091b6990ff) allocated up to ten percentage points of idle capacity to TLT on calendar days 21–27. It beat the ETF reference on growth, drawdown and excess Sharpe in every setting. Against Retest it lost on at least one measure in every setting. TLT itself contributed less net profit in all four. Neither the timing hypothesis nor the ineligible placebo advances.

## December 31 forward checkpoint

**Provisional.** The [Response replay](RESPONSE.md) advanced from the [verified December 29 predecessor](FUNDING.md) at 2027-01-02 02:55:25 UTC. Original cohort 4/252, Response 3/252. Both closing sources agreed on all 32 observations for December 28–31. The lagged [DGS3MO table](https://fred.stlouisfed.org/data/DGS3MO) covers all required weekdays through December 29 including the explicit December 25 dot. The pinned history remains unchanged despite six December 24 revisions. The [SMH distribution](https://www.vaneck.com/us/en/investments/exchange-traded-funds/equity/smh-vaneck-semiconductor-etf/) belongs only to carried shares. Payment on December 31 does not make it spendable that day.

The repeat run reproduced all six files. Independent signal, integer cash, settlement and cent checks across 148 account-days matched all 250 orders and fills, with maximum daily return discrepancy below 3.25 × 10⁻¹⁶. Resume with the complete private tree in Ridge-Forward-20261231.zip (SHA-256 `3d97924882869ccf795109f792d05e82e966ebf2199f7b4ba878505667969e2a`). Use response/checkpoint.json (SHA-256 `57e403c268afc9c953012bbc897542f5ec1d4cbbce6a9b6d73e96c3b557fe98c`) with both subdirectories. Preserve every vintage.

[Retest](RETEST.md) stopped before scoring. The December 28 XLV high, December 29 SMH high and December 31 SMH open each differ by one cent between the two sources. Keep all three warmup dates and the first scored date pending. Start from RETEST_start.json after documented resolution. No interim annualization, selection or changes to the original holdout, portfolios, endpoints or benchmark.

## Development comparison

January 3, 2017 through December 24, 2026 only. Each $100,000 account uses 2,509 identical sessions including liquidation. Each cell gives elapsed-day CAGR / maximum drawdown / excess Sharpe / zero-rate Sharpe. Costs apply per side. See [all 16 rows](results/CALENDAR_comparison.csv) and [every gate](results/CALENDAR_decision.json).

| Book | 7 bp, lag 1 | 14 bp, lag 1 | 7 bp, lag 2 | 14 bp, lag 2 |
|---|---|---|---|---|
| reference | 21.196% / 15.403% / 1.1376 / 1.3032 | 20.398% / 15.549% / 1.0957 / 1.2613 | 20.937% / 15.113% / 1.1214 / 1.2866 | 20.144% / 15.271% / 1.0795 / 1.2447 |
| retest | 24.757% / 9.838% / 1.5955 / 1.7992 | 23.419% / 10.619% / 1.5096 / 1.7131 | 23.914% / 10.000% / 1.5366 / 1.7395 | 22.764% / 10.404% / 1.4640 / 1.6670 |
| duration | 24.567% / 9.831% / 1.5880 / 1.7923 | 23.227% / 10.684% / 1.5037 / 1.7082 | 23.919% / 10.005% / 1.5418 / 1.7454 | 22.589% / 10.592% / 1.4564 / 1.6599 |
| placebo | 24.696% / 9.836% / 1.5961 / 1.8005 | 23.382% / 10.094% / 1.5121 / 1.7164 | 23.695% / 9.966% / 1.5239 / 1.7270 | 22.339% / 10.473% / 1.4370 / 1.6400 |

The standard excess Sharpe difference against Retest was −0.00754. Paired 95% intervals from 5,000 circular block draws were [−0.0314, +0.0165] at 21 sessions and [−0.0338, +0.0199] at 63. Both include zero. The proposal lost to the days 7–13 placebo and weakened the 2017–21 result. The later improvement cannot justify choosing that subperiod. These intervals condition on the current proposal and omit the wider adaptive search.

At standard costs the TLT contribution fell by $2,999 versus Retest. The other holdings lost another $10,734 in relative profit. Holding the 8% trading band fixed means even a cash-funded TLT request can change other trades. Under the extra delay alone the small increase in wealth came from $5,114 more elsewhere against $4,760 less from TLT. Attribution sums overnight position times price change plus accrued distributions less instrument fees, in cash dollars along each realized path. It includes the effects of different account sizes over time.

## Execution limits

The instrument is an existing US-listed USD fund, with no additional FX leg or direct bond trading. [iShares](https://www.ishares.com/us/products/239454/ishares-20-year-treasury-bond-etf) lists TLT on Nasdaq with daily volume above 55 million shares and a 0.01% 30-day median spread on December 31. That post-cutoff check concerns feasibility only. It establishes neither historical auction depth nor fill certainty. Use whole shares, [regular US hours](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) of 09:30–16:00 Eastern on full days and confirm [broker closing order deadlines](https://www.interactivebrokers.com/support/faq/content/could-not-cancel-modify-market-49256514) including early closes. No leverage or interest. The existing ledger adds a session beyond ordinary [settlement](https://www.finra.org/sites/default/files/2024-02/Regulatory_Notice_24-04.pdf).

[US stock permissions](https://www.interactivebrokers.com/support/faq/content/trading-permissions-need-trade-u-64162164), jurisdiction, product access and actual order routing require account-specific confirmation. [IBKR Pro fixed pricing](https://www.interactivebrokers.com/support/faq/content/much-charge-us-stocks-28238472) lists $0.005 per share and a $1 order minimum. Small trades can exceed the flat research allowance. Results are pre-tax. Confirm distribution character, realized gains, withholding and local treatment for the actual investor using [tax records](https://www.irs.gov/faqs/capital-gains-losses-and-sale-of-home/mutual-funds-costs-distributions-etc). No broker account was accessed.

## Reproduction

Use the original four private December 24 files in DATA, Python 3.12, NumPy 2.3.5 and pandas 2.2.3. OUT must be new. The original run stopped during interval aggregation because of pandas indexing. Converting the rates to an array fixed that step and all books were rerun unchanged.

```bash
export PYTHONPATH=campaign OPENBLAS_NUM_THREADS=1
python -m scripts.ridge_calendar.study "$DATA" "$OUT"
for f in CALENDAR_comparison.csv CALENDAR_decision.json; do
    cmp "$OUT/$f" "campaign/results/$f"
done
python -m pytest -q campaign/bt/tests/test_champion_calendar.py
```

The registered input checks include 4,988 historical sessions from March 2007 and the original dated actions. Both standard control paths reproduced exactly. Independent accounting reconciled 95,110 orders and 94,015 fills. Exact pennies changed 38 limits with no quantity or fill changes. Maximum daily return discrepancy was below 5.31 × 10⁻¹⁶. The [study](scripts/ridge_calendar/study.py) reads no evaluation inputs. Keep all earlier decisions including [Survival](SURVIVAL.md). Only a separately registered 252-session prospective comparison can establish the goal.
