# Ridge research on trading ranges and delayed orders

**December 29, 2026 · Development only · No new registration**

The highest standard excess Sharpe among 90 new proposals was **1.5812**, up from **1.5125** for [Ridge Response](RESPONSE.md). The same rule raised CAGR by 0.333 percentage points and reduced maximum drawdown by 0.141 points. Seventeen proposals improved all three measures at 7 bp. None retained all three gains versus Response in all four execution settings. The gain in Sharpe is uncertain after accounting for selection.

This PR leaves all registered strategies, the [failed 77-session holdout](ETF_RESULTS.md), and the [matched long-only ETF reference](ETF_VALIDATION.md) unchanged. The user's confirmation standard remains both excess and zero-rate Sharpe at least 2, higher elapsed-day CAGR and lower maximum drawdown against a fresh matched reference on identical untouched dates. The extra screen against Response is a development decision.

## Results on the same 2,509 sessions

January 3, 2017 through December 24, 2026. Each book started with $100,000. Costs include both sides and final liquidation. The last three entries are rejected research comparisons. The highest Sharpe is shown to describe the search, with no claim that it won the prespecified ranking.

| Portfolio or trial | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe |
|---|---:|---:|---:|---:|
| Matched ETF reference | 21.196% | 15.403% | 1.1376 | 1.3032 |
| Ridge Response | 24.412% | 10.029% | 1.5125 | 1.7076 |
| Initial ranking · `area+range+retain` | 24.471% | 9.976% | 1.5699 | 1.7725 |
| Follow-up ranking · `joint_21_broad_cash` | 24.802% | 10.335% | 1.5802 | 1.7814 |
| Highest standard Sharpe · `joint_63_split_cash` | 24.745% | 9.888% | 1.5812 | 1.7831 |

The first diagnostic depended on 2023 for its total wealth advantage and missed the stress requirements. The next had a deeper drawdown at standard costs. The highest standard Sharpe came from prioritizing gold when semiconductor and defensive ranges moved apart.

### Where the highest standard Sharpe rule failed

| Fee per side | Signal lag | Response CAGR | Trial CAGR | Response drawdown | Trial drawdown | Response excess Sharpe | Trial excess Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| 7 bp | 1 | 24.412% | 24.745% | 10.029% | 9.888% | 1.5125 | 1.5812 |
| 14 bp | 1 | 23.118% | 23.422% | 10.638% | **10.669%** | 1.4337 | 1.4983 |
| 7 bp | 2 | 23.792% | **23.775%** | 10.282% | 9.962% | 1.4630 | 1.5123 |
| 14 bp | 2 | 22.514% | 22.558% | 10.545% | 10.424% | 1.3860 | 1.4359 |

Doubling fees increased maximum drawdown by 0.031 percentage points relative to Response. Delaying the signal alone sacrificed 0.017 points of CAGR. These small misses matter because the decision rule required strict improvements. At $10,000, the trial also trailed Response in CAGR by 0.012 points. At $1 million, it led on all three measures. At 21 bp it had a slightly larger drawdown. At three sessions of lag all three improved.

The candidate ended 2025 with 6.576 times initial wealth versus 6.326 for Response, then lost 1.203% in relative wealth in 2026 through the cutoff. Removing any single calendar year's log contribution still left at least a 1.145% wealth advantage. This deletion exercise leaves each realized order history intact. It is a sensitivity check.

### What drove the difference

The [opening-gap rule](scripts/ridge_auction/gaps.py) alone changed excess Sharpe from 1.5125 to 1.5739 but worsened maximum drawdown to 10.290%. It asks how much of an opening outside the preceding day's high or low survives throughout the session. A move back into the prior range cancels the surviving part. The score rewards persistence and penalizes rejection, scaled by the preceding 21 ranges. Relative weakness in SMH versus XLV and XLP directs some equity exposure toward GLD.

The four-part parent, `area+range+retain+wait`, reached 1.5777 and 9.931% drawdown. It also used the orientation of detrended ETF paths, the fraction of past target increases still requested after three sessions, and a price-based estimate of the value of acting promptly on past target changes. The last signal observes the entire outcome from the first possible purchase close to 21 sessions later before updating. Its fixed 14 bp hurdle is a feature, while actual costs are assessed per execution. A separate family tested persistent price divergence versus dispersion that reversed within a window.

The [follow-up](scripts/ridge_auction/support.py) measured how many of the past 63 daily ranges lay wholly above or below today's range, smoothed over five sessions. In the highest-Sharpe trial, when SMH was weak but XLV and XLP were strong on average, the smaller of those two strengths funded an extra GLD allocation from idle cash, capped at 15 percentage points. Its incremental gain over the parent was 0.0035 Sharpe. Much of the observed gain was already present in the simpler opening-gap rule.

## Research design and uncertainty

The [first specification](scripts/ridge_auction/PLAN.md) and five signal families were committed at `2663f3e` before screening. Each family's eight standalone variants produced a leader by minimum excess Sharpe across the four settings through 2021. We evaluated all 26 combinations of at least two leaders. The [follow-up specification](scripts/ridge_auction/FOLLOWUP.md) at `71b8344` added 24 variants after the initial results were known. The initial decision is preserved. Combinations reuse the years that selected the leaders. All historical periods, including the later years, are development.

Each diagnostic ranks its batch by minimum excess Sharpe across the four settings after checking eligibility. Tests use paired circular blocks, 5,000 draws and seed 20261227. For the highest standard Sharpe case, the point gain over Response is +0.0687.

| Block length | 95% excess Sharpe | Unadjusted 95% gain | Simultaneous 95% gain over Response |
|---|---|---|---|
| 21 sessions | 1.047 to 2.136 | +0.012 to +0.125 | −0.029 to +0.167 |
| 63 sessions | 1.088 to 2.086 | +0.012 to +0.125 | −0.029 to +0.167 |

For 21-session blocks, unadjusted 95% intervals for CAGR gain and drawdown reduction were −0.577 to +1.195 and −0.529 to +2.213 percentage points respectively. The simultaneous Sharpe intervals cover these 90 proposals conditional on the observed family. They cannot correct for adaptive family design, the earlier 91-trial study or prior searches in the repository. No independent superiority claim follows.

## Accounting and verification

- The [frozen input checks](scripts/ridge_review/canonical.py) load 4,988 sessions from March 2007, the SMH split, 179 dated distributions and lagged DGS3MO. The additional open, high, low and close columns for SMH, XLV and XLP use the pre-existing [Ridge bar reader](scripts/ridge/screen.py). It checks the supplementary input hash, aligns the sessions, validates the ranges and requires identical closes. The study reuses the original observed vintages. No raw provider tables are included here.
- Holdings are SMH, QQQ, GLD, TLT and UUP. XLP, XLV and XLE supply additional signals. The frozen simulator uses whole shares, prior-close sizing, 3% limit-on-close buys, no fill at or above the limit, closing sales and delayed settlement. The order threshold is 8% for proposals and zero for the reference. The ledger accrues distributions on ex-dates and can spend them only after payment. There is no borrowing or cash yield. Intraday drawdowns, partial auction fills, taxes and additional market impact are outside the model.
- [Independent calculations](scripts/ridge_auction/independent.py) reconstructed all 90 overlays from the frozen Response weights on 2,511 decision dates. The largest absolute weight difference was below 3.5 × 10⁻¹⁵. All three highlighted rules matched exactly when later observations were truncated at three dates including the split.
- For the three highlighted rules in the four execution settings, independent accounting reconciled 64,026 orders and 63,357 fills. Daily return error stayed below 5 × 10⁻¹⁶. Exact-cent arithmetic changed 32 submitted limits and no quantities or fills. The additional three-session delay uses independent reconciliation alone because the penny checker supports lags one and two.
- The original forward cohort begins December 28, 2026 and Response begins December 29 with a fresh reference. At the December 29 check both were at zero verified returns. The two sources still disagreed on all eight December 28 closes beyond the half-cent tolerance. FRED ended December 24, with no published December 25 entry. The registered runner stopped before scoring. Keep the first session and await documented resolution. Only the first full 252 sessions of each cohort count for confirmation.

[All 368 scenario summaries](results/AUCTION_search.csv) · [First decision](results/AUCTION_initial.json) · [Follow-up decision](results/AUCTION_selection.json) · [Five daily return paths](results/AUCTION_development.csv) · [Orders, stress tests and uncertainty](results/AUCTION_audit.json)

## Reproduce

Use the original private directory containing `extension.csv`, `actions.csv`, `rates-tail.csv` and `session.csv`. The pinned SHA-256 of the last file is `96fa4bd4185215fc5cb919106769bb5d50fae8de214bfddc7bd3eaa342bf1a48`. No new releases or substitutions are accepted. Run from the repository root with Python 3.12, NumPy 2.3.5 and pandas 2.2.3 and fresh output directories. Complete daily paths for all 92 books are regenerated locally.

```bash
export PYTHONPATH=campaign OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m scripts.ridge_auction.screen "$DATA" "$WORK/initial"
python -m scripts.ridge_auction.followup "$DATA" "$WORK/initial" "$WORK/followup"
python -m scripts.ridge_auction.audit "$DATA" "$WORK/followup" "$WORK/audit"
cmp "$WORK/initial/decision.json" campaign/results/AUCTION_initial.json
cmp "$WORK/followup/search.csv" campaign/results/AUCTION_search.csv
cmp "$WORK/followup/decision.json" campaign/results/AUCTION_selection.json
cmp "$WORK/audit/daily.csv" campaign/results/AUCTION_development.csv
cmp "$WORK/audit/audit.json" campaign/results/AUCTION_audit.json
python -m pytest -q campaign/bt/tests/test_champion_{auction,canonical,response}.py
```
