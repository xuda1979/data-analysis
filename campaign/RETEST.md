# Ridge Retest · one prospective nomination

**December 29, 2026. Development results only. Zero verified forward sessions.** One of 32 rules improved growth, maximum drawdown and excess Sharpe over Ridge Response at both fees and both delays and met all other [selection criteria](scripts/ridge_retest/PLAN.md). Its development excess Sharpe was **1.5955**. An independent Sharpe of 2 remains unproven.

[Plan and signal before scoring](https://github.com/xuda1979/data-analysis/commit/6375217616ec24bf44c8821ff50cd8b33861024f) · [All 140 scenarios](results/RETEST_search.csv) · [Decisions and intervals](results/RETEST_selection.json) · [Five daily return series](results/RETEST_development.csv) · [Independent audit](results/RETEST_audit.json) · [Registration](results/RETEST_start.json) · [File hashes](scripts/ridge_retest/LOCK.sha256)

## Development comparison

January 3, 2017 through December 24, 2026, 2,509 identical sessions. Each portfolio started with $100,000 in cash. Returns include fees on purchases, sales and final liquidation. Maximum drawdown is the largest daily loss from a prior peak, including initial capital.

| Portfolio at 7 bp per side | Elapsed-day CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe | Turnover per 252 sessions |
|---|---:|---:|---:|---:|---:|
| Matched long-only ETF reference | 21.196% | 15.403% | 1.1376 | 1.3032 | 9.38× |
| [Ridge Response](RESPONSE.md) | 24.412% | 10.029% | 1.5125 | 1.7076 | 14.82× |
| [Prior auction maximum](AUCTION.md), rejected | 24.745% | 9.888% | 1.5812 | 1.7831 | 14.08× |
| **Ridge Retest** | **24.757%** | **9.838%** | **1.5955** | **1.7992** | **14.12×** |

The incremental effect relative to the prior auction maximum is small. Retest gained 0.0143 in excess Sharpe and 0.0122 percentage points of CAGR, reduced drawdown by 0.0507 points and traded slightly more. At double fees it earned marginally less than that parent. The parent remains rejected.

| Fee per side | Signal lag | Response CAGR | Retest CAGR | Response drawdown | Retest drawdown | Response excess Sharpe | Retest excess Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| 7 bp | 1 | 24.412% | 24.757% | 10.029% | 9.838% | 1.5125 | 1.5955 |
| 14 bp | 1 | 23.118% | 23.419% | 10.638% | 10.619% | 1.4337 | 1.5096 |
| 7 bp | 2 | 23.792% | 23.914% | 10.282% | 10.000% | 1.4630 | 1.5366 |
| 14 bp | 2 | 22.514% | 22.764% | 10.545% | 10.404% | 1.3860 | 1.4640 |

The smallest drawdown advantage was just 0.0186 percentage points at 14 bp. At $10,000 and $1 million, at 21 bp alone and at three sessions of delay alone, all three measures still improved over Response. **At 21 bp with a three-session delay, drawdown worsened** to 11.600% versus 11.587%. CAGR was 20.647% versus 20.551% and excess Sharpe 1.3184 versus 1.2569. These extra diagnostics did not determine selection.

## Signal and selection

An opening outside the preceding high or low may reverse before a delayed order. The new [rule](scripts/ridge_retest/rule.py) counts how much of that gap stays outside the old range throughout the event session and the next two sessions. Each retained dollar votes for the gap direction. A retraced dollar votes against it. Divide by the preceding 21-session mean range, cap the original size at two range units, then divide the sum of signed votes over 42 sessions by total size plus two. Compare SMH with the average of XLV and XLP, clip to ±1 and average five observations. An event first contributes at its second subsequent close.

The selected rule, `auction_open_42_rotation`, starts from the prior study's `joint_63_split_cash` allocation. Positive readings shift half the score times QQQ's target into SMH. Negative readings shift the corresponding fraction of SMH into QQQ. Their joint budget stays fixed. The earliest fill follows the event by three sessions, four under stress. This uses completed daily bars without requiring intraday execution.

The [90 earlier trials](AUCTION.md) informed this follow-up. We crossed the two parent portfolios, two event anchors, two lookbacks and four funding methods. Thirteen of the 32 proposals improved all three measures at the standard setting. Only Retest passed all four settings and the additional filters. The highest standard excess Sharpe, 1.6026 for `auction_open_42_insurance`, failed on drawdown and lost its relative wealth advantage when 2025 was omitted.

Retest ended 2025 with 6.612 times starting capital versus 6.326 for Response. It lost 0.181% in relative wealth in 2025 and 1.641% in 2026 through the cutoff. Omitting any one year's log contribution left at least a 0.745% cumulative advantage, with the smallest remaining gain when 2024 was removed. This diagnostic preserves the realized trading histories. Excess Sharpe from 2022 onward was 1.5904 versus 1.4954.

## Uncertainty and verification

Paired circular block resampling used 5,000 draws per block length and seed 20261227. These are conditional 95% intervals on development data. The point gain in excess Sharpe over Response was 0.0830.

| Sessions per block | Retest excess Sharpe | Gain over Response | Simultaneous gain, 32 rules | Simultaneous gain, 122 rules |
|---|---:|---:|---:|---:|
| 21 | [1.057, 2.149] | [0.009, 0.156] | [-0.029, 0.195] | [-0.046, 0.212] |
| 63 | [1.103, 2.095] | [0.010, 0.156] | [-0.029, 0.195] | [-0.045, 0.211] |

Both simultaneous intervals include zero for each block length. The broader adjustment includes the 90 public auction proposals. It cannot remove adaptive design or account for all past searches. At 21 sessions, the paired CAGR gain over the matched reference spans −1.19 to +8.07 percentage points and the reduction in drawdown spans +0.65 to +15.88 points. No cross-strategy world ranking follows from these results.

- The pinned 4,988-session panel starts March 1, 2007. The [original validation](ETF_VALIDATION.md) covers the exchange calendar, historical split treatment, cash distributions and settlement. The audit used the original private input vintage, including the 179 dated cash actions. No new forward observation entered development.
- The books trade whole shares of SMH, QQQ, GLD, TLT and UUP. XLV, XLP and XLE supply signals. Targets use at most 95% of capital. The matched reference rebalances daily. Candidates retain the 8% threshold. Orders use prior-close sizing, buys limited to 3% above the previous mark with no fill at or above the limit, and closing sales. Sale proceeds wait through settlement. Distributions accrue on ex-dates and become spendable after payment. No borrowing or cash yield. DGS3MO enters only excess Sharpe with a two-calendar-day lag. Partial auction fills, taxes, intraday losses and additional price impact remain unmodeled.
- An [independent calculation](scripts/ridge_retest/independent.py) reconstructed all 32 proposals on 2,511 target dates within 1.14 × 10⁻¹⁵. Truncation at three dates, including the 2023 SMH split, left earlier targets identical. All three control paths reproduced exactly.
- The [audit](scripts/ridge_retest/audit.py) reconciled 21,779 Retest orders and 21,559 fills in the four principal settings. Maximum absolute daily return error was below 5.4 × 10⁻¹⁶. Exact decimal arithmetic changed ten submitted limits without changing quantities or fills. Three-session diagnostics use independent reconciliation alone. A separate C++ physical-share ledger reproduced the 140 scenario summaries and all 87,815 standard daily returns within 5.5 × 10⁻¹⁶ for returns and 8.5 × 10⁻¹⁵ for excess Sharpe.
- A [development rehearsal](scripts/ridge_retest/rehearse.py) exercised the twelve portfolios and stress settings after 1, 251 and 252 sessions on archived dates. It verified unchanged earlier returns, liquidation at the end and the reporting boundary. The three-portfolio bootstrap now handles a single candidate without assuming a multiple-candidate adjustment exists.

## Independent test

The [original failure](ETF_RESULTS.md), V2, the matched reference and all earlier registrations stay unchanged. The original cohort begins December 28, 2026 and Response begins December 29. Retest uses December 28–30 for warmup only. **The first 252 Retest sessions are scheduled for December 31, 2026 through December 31, 2027.** Both initial signal closes, December 29 and 30, follow registration. The [NYSE calendar](https://www.nyse.com/trade/hours-calendars) includes December 31, 2027 and a 1 p.m. New York close on November 26. Check exchange notices before each run and stop on a change.

Retest, a fresh reference and a fresh Response comparison each start from cash on the same date. Interim returns are provisional. Only session 252 triggers liquidation, scoring and paired uncertainty. Confirmation requires both excess and zero-rate Sharpe ≥ 2, strictly higher elapsed-day CAGR and strictly lower maximum drawdown against the matched reference at 7 bp. Disclose every stress case. Never reset dates, switch rules or use interim returns for selection.

**Evidence pending.** At the December 29 review, the eight December 28 closes still disagreed beyond the half-cent tolerance. Eleven of twelve open, high, low and close fields for the three signal ETFs also conflicted. [FRED](https://fred.stlouisfed.org/data/DGS3MO) ended December 24 without a December 25 entry. The original and new preflights stopped before scoring. Both private vintages are preserved. Require documented resolution, including an explicit FRED observation or published dot. Never impute, skip the session or substitute sources.

## Reproduce development

Run at repository root with Python 3.12, NumPy 2.3.5 and pandas 2.2.3. Use fresh output paths. DATA contains only the original four private files from [the auction study](AUCTION.md), with `session.csv` SHA-256 `96fa4bd4185215fc5cb919106769bb5d50fae8de214bfddc7bd3eaa342bf1a48`. Keep provider tables outside Git. The study reconstructs all development returns locally.

```bash
export PYTHONPATH=campaign OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m scripts.ridge_auction.screen "$DATA" "$WORK/initial"
python -m scripts.ridge_auction.followup "$DATA" "$WORK/initial" "$WORK/followup"
python -m scripts.ridge_retest.study "$DATA" "$WORK/followup" "$WORK/retest"
python -m scripts.ridge_retest.audit "$DATA" "$WORK/retest" "$WORK/verified"
python -m scripts.ridge_retest.rehearse "$DATA"
for f in search.csv selection.json; do cmp "$WORK/retest/$f" "campaign/results/RETEST_$f"; done
for f in audit.json development.csv; do cmp "$WORK/verified/$f" "campaign/results/RETEST_$f"; done
python -m pytest -q campaign/bt/tests/test_champion_{retest,auction,canonical,response}.py
```

## Advance the new comparison

First run [Response](RESPONSE.md) with its own previous checkpoint and preserve its entire output tree. It advances the original evaluations on their own dates. A missing Retest range must never prevent an otherwise valid earlier evaluation. For Retest, keep the same verified `extension.csv`, `actions.csv`, `rates-tail.csv` and independent checks described in [ETF_CHECKPOINT.md](ETF_CHECKPOINT.md). Append only to working copies, with all eligible completed sessions beginning December 28. Use the actual observation timestamp with UTC offset. Verify exchange sessions, splits, issuer actions and payment dates for every new date. Preserve every source vintage.

In the private LIVE directory keep the pinned `session.csv` unchanged alongside the three updated inputs. Add separate `bars.csv` from [ChartExchange](https://chartexchange.com/symbol/nasdaq-smh/historical/) and `bars-check.csv` from [Stock Analysis](https://stockanalysis.com/etf/smh/history/). Use regular-session open, high, low and close for SMH, XLV and XLP, excluding the adjusted close. Both files must cover every session from December 28, 2026 through the cutoff in ascending order, ISO dates, five decimal places and LF endings. Use this header for both.

```csv
date,SMH_open,SMH_high,SMH_low,SMH_close,XLV_open,XLV_high,XLV_low,XLV_close,XLP_open,XLP_high,XLP_low,XLP_close
```

Each close must equal the corresponding close from its own source. The two sources must agree within $0.00500001 per field. Stop on any unresolved discrepancy, missing day or split. Set PRIOR to `campaign/results/RETEST_start.json` initially and thereafter to the latest validated Retest checkpoint. Set RESPONSE to the verified Response checkpoint through the matching cutoff, capped at its final observation on December 29, 2027. Retain that tree unchanged for the last two Retest dates. Use a fresh OUT directory each time.

```bash
python -m scripts.ridge_retest.replay --root "$LIVE" --checks "$CHECKS" \
  --response "$RESPONSE" --previous "$PRIOR" --as-of "$OBSERVED_AT" --output "$OUT"
```

Retain the whole private output tree, including `checkpoint.json` and, once trading begins, `net.csv`. The runner checks prior input and return hashes, verifies the overlapping Response, Memory and Rotation evidence, replays all books from inception and requires prior daily returns to match exactly.
