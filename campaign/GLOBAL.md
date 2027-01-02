# International holdings in Ridge

**December 29, 2026 · Development only. Keep Ridge Retest frozen.** None of 64 proposals qualified for a new forward trial. The highest excess Sharpe was 1.6604. Direct trading on foreign exchanges remains untested.

At 7 bp per side, 62 proposals beat the ETF reference on growth, drawdown and excess Sharpe. Only six also improved all three over [Ridge Retest](RETEST.md). None did so across both fees and both delays. The best second-stage Sharpe gain was 0.0140, below the required 0.03. The simultaneous 95% interval for that gain includes zero.

## Comparison on identical dates

All accounts start with $100,000 on January 3, 2017 and liquidate on August 28, 2026. These 2,427 sessions exhaust the common archive. The longer Retest study ends December 24 and reports 1.5955, so its summary cannot be used as the comparator here. The matched reference retains the PR 5 long-only rule. We preserve the failed 77-session holdout and all existing registrations.

| One-session delay and 7 bp each way | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe | Turnover per 252 sessions |
|---|---:|---:|---:|---:|---:|
| Matched ETF reference | 23.089% | 13.644% | 1.2470 | 1.4102 | 9.30× |
| Ridge Retest | 25.573% | 9.838% | 1.6409 | 1.8389 | 14.15× |
| Equal allocation across ten country ETFs alongside Ridge | 23.154% | 11.356% | 1.5493 | 1.7562 | 12.01× |
| Three momentum leaders alongside Ridge | 23.503% | 11.288% | 1.5481 | 1.7516 | 14.42× |
| Highest first-stage Sharpe, residual_126_rotate_plain | 25.055% | 9.910% | 1.6604 | 1.8654 | 14.84× |
| First-stage improvement at 7 bp, transmission_42_cash_duration | 25.727% | 9.738% | 1.6499 | 1.8479 | 14.54× |
| Highest second-stage minimum Sharpe, residual_126_rotate_own | 25.511% | 9.827% | 1.6355 | 1.8334 | 14.22× |
| Highest second-stage standard Sharpe, transmission_42_cash_own | 25.801% | 9.736% | 1.6549 | 1.8529 | 14.39× |

The first-stage maximum reduced growth and increased drawdown versus Retest. Its 3.39% mean country position generated 39.21 bp of annual growth, while the five original holdings lost 91.02 bp relative to Retest. The second-stage rule with the best standard Sharpe used idle budget and averaged just 0.16% exposure across the ten country funds. Its 833 foreign ETF fills spanned all ten. The following comparison shows why we rejected it.

| Fee per side | Delay | Retest CAGR | Rule CAGR | Retest drawdown | Rule drawdown | Retest excess Sharpe | Rule excess Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| 7 bp | 1 | 25.573% | 25.801% | 9.838% | 9.736% | 1.6409 | 1.6549 |
| 14 bp | 1 | 24.217% | 24.503% | 10.619% | 10.271% | 1.5549 | 1.5728 |
| 7 bp | 2 | 24.693% | 24.744% | 10.000% | 9.997% | 1.5796 | 1.5835 |
| 14 bp | 2 | 23.555% | 23.517% | 10.404% | 10.164% | 1.5088 | 1.5051 |

### Where the difference came from

We reconstructed each holding's daily price change, earned distribution and fees from signed physical fills. We linked those daily contributions to annual log growth with log(1+r)/r, using 1 at zero. We then scaled their differences by the ratio of the CAGR difference to the annual log-growth difference. The figures below sum to the net change in CAGR, subject to rounding. This retrospective accounting includes changes in original orders due to the turnover band, portfolio size and cash available. It cannot establish a causal trading advantage.

| transmission_42_cash_own versus Retest | Ten country funds | Original holdings | Total annual change |
|---|---:|---:|---:|
| 7 bp, one session | +9.36 bp | +13.47 bp | +22.83 bp |
| 14 bp, one session | +7.43 bp | +21.13 bp | +28.55 bp |
| 7 bp, two sessions | +7.93 bp | −2.91 bp | +5.02 bp |
| 14 bp, two sessions | +6.02 bp | −9.85 bp | −3.83 bp |

At $10,000 the rule had slightly larger drawdown than Retest. At $1 million its largest submitted country order reached 0.91% of the prior 21-session median dollar volume. The first-stage maximum reached 2.53%. These diagnostics cannot establish capacity at a closing auction. Omitting either European or Asian holdings also erased the second-stage drawdown advantage. Regional exclusions remove eligibility to hold those funds while keeping common predictors. See [attribution by asset](results/GLOBAL_attribution.csv), [first-stage stress](results/GLOBAL_stress.csv) and [second-stage stress](results/GLOBAL_follow_stress.csv), including 21 bp and three-session delays.

## Design and uncertainty

The [first plan](scripts/ridge_global/PLAN.md) and [implementation](https://github.com/xuda1979/data-analysis/commit/544ef40f0d5d085b3f8a35c868e4f8764c0eb92f) preceded scoring. The 32 rules compared return residuals after broad country and dollar moves, resilience to US growth losses, delayed regional transmission and relative strength during energy or dollar shocks. They varied the lookback, funding source and TLT to IEF transfer. Two duration-only and two country-basket diagnostics were ineligible. [Preflight](https://github.com/xuda1979/data-analysis/commit/37071ae4bb3404218bf21bee9ee603c38d14f61e) caught potential 95.75% allocations in both basket controls. Setting their country share to 15% of the 95% budget fixed this before simulation. No candidate changed.

Only one first-stage rule improved all three standard metrics versus Retest, and a second session of delay eliminated the gain. We [recorded the failures and fixed a follow-up plan](https://github.com/xuda1979/data-analysis/commit/2f94a59c9a3f630827c62c144e37087b71b5c46e). Its 32 rules required evidence of prior gains at both delays from the same country or from other regions. Each example becomes usable only at the later exit, 12 sessions after the signal. Five of these rules improved all three standard metrics versus Retest. The [follow-up](scripts/ridge_global/FOLLOWUP.md) is adaptive research on the same history. Across all four execution settings, 60 of 64 beat the matched reference on all three measures. The highest standard zero-rate Sharpe was 1.8654. Both Sharpe measures fell short of 2.

For transmission_42_cash_own, 5,000 paired circular block samples of 21 sessions gave a 95% excess Sharpe interval of 1.0941 to 2.2135. Its paired CAGR gain interval was −0.010 to +0.495 percentage points and its drawdown reduction interval was −0.232 to +0.325 points. Simultaneous intervals for the Sharpe gain across the 64 rules were −0.0111 to +0.0392 at 21 sessions and −0.0116 to +0.0397 at 63 sessions. Two rules reproduced Retest exactly. Their gain is zero on every draw. The initial calculation stopped when standardizing by zero. The corrected calculation keeps both in the trial count and assigns zero contribution to the maximum. Returns and rankings did not change. These intervals condition on the tested family and exclude earlier research and adaptation.

[First grid](results/GLOBAL_search.csv) · [First decisions](results/GLOBAL_decision.json) · [First daily returns](results/GLOBAL_development.csv) · [Second grid](results/GLOBAL_follow_search.csv) · [Second decisions](results/GLOBAL_follow_decision.json) · [Second daily returns](results/GLOBAL_follow_development.csv)

## Instruments, inputs and limits

The [coverage table](scripts/ridge_global/markets.csv) maps 36 non-US equity markets using [IBKR stock pricing](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php) and the [Stock Connect route](https://www.interactivebrokers.com/en/accounts/fees/SEHKNTL-Fees.php?nhf=T). It separates the three Baltic markets and Hong Kong from mainland China. This scope cannot establish [personal permissions](https://www.interactivebrokers.com/campus/glossary-terms/trading-permissions/) or access to every product. All trades simulated here are USD trades in US-listed ETFs. [FXI](https://www.ishares.com/us/products/239536/ishares-china-largecap-etf) holds Hong Kong-listed Chinese companies. Direct local trading would require separate checks of venue hours, publication lags, currency conversion, commissions, taxes, lots, settlement, liquidity and contract eligibility.

- The archived single-country funds cover Germany, Spain, Switzerland, the UK, Taiwan, South Korea, Singapore, China, Brazil and Mexico. EWK and INDA had four and two disputed closes. EWA, EWI and EWJ had non-session rows. EWH, EWM and EWQ lacked volume. The remaining 18 markets lacked a dedicated proxy in this panel.
- The initial warmup for the original signals begins in 2007. Cut the verified original vintage to the common archive boundary before fitting Retest. Each added series has 2,931 calendar-matched US sessions from January 2015. Use split-adjusted closes and the ten country funds' archived volume. A positive 63-session price trend and at least $2 million median dollar volume over 21 sessions gate new selections. We verified 2,450 recent overlapping closing observations for the ten funds and IEF against [ChartExchange](https://chartexchange.com/) at a $0.00500001 tolerance. Other daily fields disagreed and were excluded for these funds. Earlier history and volume lack full independent replication.
- The private cash file contains 165 country and 115 IEF distribution records with actual ex-dates and payment dates. Reconcile against iShares totals, ChartExchange and additional free historical cash listings. Count [EWW's December 2022 special dividend](https://www.ishares.com/us/literature/tax-information/2022-ishares-distribution-summary-stamped.pdf#page=7) once and use [EWT's full December 2024 distribution](https://www.ishares.com/us/literature/tax-information/2024-ishares-etf-distribution-summary-stamped-extended.pdf#page=9). Preserve IEF's April 7, 2023 payment date even though the exchange was closed. No new fund split occurred in the trading window. Parallel calculations with [finer IEF amounts](https://etfiq.com/funds/ief/dividends/) changed 79 amounts by at most $0.000049. No order or fill count changed across the first grid, no qualification changed and the maximum excess Sharpe shift was below 0.000000004.
- Whole shares, prior-close sizing, 95% target budget, buys below a limit of 103% of the prior close rounded down to cents, closing sales, and the original settlement delays apply. The reference has no turnover threshold. Other accounts use 8%. Cash earns nothing. Income accrues on the ex-date and becomes usable after payment. DGS3MO enters only excess Sharpe with the original two-calendar-day lag. No leverage. The simulator cannot resolve partial fills, auction impact, tax, survivorship bias or stale underlying markets.

## Verification

Independent signal reconstruction checked 87,480 first-stage target rows including controls and 77,760 follow-up rows with 7,784 matured recommendations. Maximum weight error was below 3.1 × 10⁻¹⁵. A second implementation of the two delayed labels agreed within 4.4 × 10⁻¹⁶. Truncated histories reproduce the original targets. The original simulator reproduced both comparison accounts, including liquidation at this study's cutoff.

The cent audit stopped the follow-up on March 10, 2022. A binary floating-point calculation lowered the physical SMH limit by a cent, reserving too little cash. In the 7 bp, two-session transmission_42_cash_own book that allowed 31 TLT shares instead of 30. We reviewed this exact exception and applied decimal limits to every order in the new simulator. An independent C++ ledger computes cents using integer arithmetic. All other quantity or fill discrepancies halt the run. Both studies were rerun, and the first study's files reproduced byte for byte. The correction did not change any training label or frozen predecessor.

Across the two main grids we ran 288 account simulations, including the two comparison accounts in each run. The second grid also displays the original four diagnostics, without counting those runs twice. The two ledgers matched 2,010,869 submitted orders and 1,989,891 fills, including 405,869 country fills. Maximum absolute daily return difference was below 6.46 × 10⁻¹⁶. Each account stayed funded. The public series contain derived returns only.

## Independent evaluation remains pending

At 15:14 UTC on December 29 only December 28 was complete. In this later capture all eight closing pairs agreed. [FRED](https://fred.stlouisfed.org/data/DGS3MO) still lacked the December 25 row required by the protocol. [ChartExchange](https://chartexchange.com/symbol/nyse-xlv/historical/) and [Stock Analysis](https://stockanalysis.com/etf/xlv/history/) also disagreed on XLV's high by one cent, affecting Retest only. Both preflights stopped. Preserve all old and new vintages privately. Require verified corporate actions, splits and an explicit published Treasury row before advancing. Score no incomplete sessions, skip none and keep the original dates. No independent performance has been verified. Only the first full 252 sessions on each registered clock count for confirmation.

## Reproduce

Use a full checkout, Python 3.12.16, pandas 2.2.3, NumPy 2.3.5 and Linux g++ with C++17. CORE is the unchanged private December 24 input directory from [Retest](RETEST.md). EVIDENCE is the extracted private global evidence directory. It contains the regional records, source URLs, discrepancy notes and rebuild script. The [hashes](scripts/ridge_global/INPUTS.sha256) cover the new archives and the normalized four-column cash file. Do not commit provider tables. The scripts fail on differing input hashes. Use fresh output paths. The follow-up also verifies the first study's published files byte for byte, so preserve the environment and precision.

```sh
export PYTHONPATH=campaign OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python "$EVIDENCE/rebuild.py"
python "$EVIDENCE/prices/compare.py" "$PWD"
CASH="$EVIDENCE/data/international.csv"
python -m scripts.ridge_global.study "$CORE" "$CASH" first
python -m scripts.ridge_global.followup "$CORE" "$CASH" first second
python -m scripts.ridge_global.precision "$CORE" "$CASH" "$EVIDENCE/data/ief6.csv"
python -m scripts.ridge_global.attribution "$CORE" "$CASH" attribution.csv
python -m pytest -q campaign/bt/tests/test_champion*.py
```
