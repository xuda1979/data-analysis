# Can Ridge learn from losses before an exit?

**December 31, 2026 (Shanghai) · 94 development proposals, no nomination.** Forecasting the largest loss from a prior high during a 42-session holding period improved growth and both Sharpes versus [the earlier event model](RESOURCES.md). At standard execution, CAGR rose by 0.531 percentage points, excess Sharpe rose by 0.0321 and maximum drawdown shrank by just 0.019 points. The new rule lost the drawdown advantage over its parent in every stressed execution. Neither Sharpe reached 2.

## Matched comparisons

Use the entire common development period, January 3, 2017 through August 28, 2026, 2,427 US sessions. The end comes from the last shared global archive date. No forward prices or returns entered these models. The reference is the original matched long-only ETF account. Development accounts start with $100,000 and pay for final liquidation.

| Standard execution | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe | Turnover per 252 sessions |
|---|---:|---:|---:|---:|---:|
| Matched ETF reference | 23.089% | 13.644% | 1.2470 | 1.4102 | 9.30× |
| Registered Ridge Retest | 25.573% | 9.838% | 1.6409 | 1.8389 | 14.15× |
| Prior event model | 27.709% | 10.119% | 1.7662 | 1.9636 | 15.84× |
| **Loss forecast** | **28.240%** | **10.099%** | **1.7984** | **1.9958** | **16.13×** |
| Loss forecast with a narrower defensive band | 28.127% | 10.127% | 1.7907 | 1.9880 | 15.07× |

The loss forecast, `event_surrender_shift_raw`, had both the highest standard and highest minimum excess Sharpe. **Two requirements failed.** Drawdown exceeded Retest's under three of four settings. Annual turnover was 13.98% above Retest, beyond the 10% allowance. The narrower defensive band solved only the turnover problem. Preserve [Retest](RETEST.md), the earlier registrations and the [failed holdout](ETF_RESULTS.md).

Each cell gives elapsed-day CAGR, maximum drawdown and excess Sharpe. The delay counts trading sessions from the decision close.

| Cost per side and delay | Matched ETF | Retest | Prior event | Loss forecast |
|---|---|---|---|---|
| 7 bp, one | 23.089% / 13.644% / 1.2470 | 25.573% / 9.838% / 1.6409 | 27.709% / 10.119% / 1.7662 | 28.240% / 10.099% / 1.7984 |
| 14 bp, one | 22.285% / 13.772% / 1.2051 | 24.217% / 10.619% / 1.5549 | 26.299% / 10.215% / 1.6807 | 26.831% / 10.517% / 1.7126 |
| 7 bp, two | 22.830% / 14.027% / 1.2304 | 24.693% / 10.000% / 1.5796 | 26.383% / 10.357% / 1.6860 | 27.139% / 10.785% / 1.7265 |
| 14 bp, two | 22.033% / 14.100% / 1.1886 | 23.555% / 10.404% / 1.5088 | 25.043% / 10.500% / 1.6021 | 25.863% / 10.979% / 1.6494 |

At 21 bp and three sessions of delay, the loss forecast fell to 23.593% CAGR, 11.385% drawdown and 1.5017 excess Sharpe. Its standard excess Sharpe was 1.7804 at $10,000 and 1.7996 at $1 million. The worst standard drawdown ran from April 24 through May 20, 2019.

## What helped and what failed

1. [Global stress and turnover, 34 rules](scripts/ridge_funding/PLAN.md) · [design commit](https://github.com/xuda1979/data-analysis/commit/7eba774bdfb276a342278182a4d8d3f15616cb36). We measured today's portfolio against the worst recent five-session moves, ranked by either its own exposure or broad losses across ten country funds. The best result came from a control that ignored the stress signal and let weights drift within a band. Turnover fell 19.5% versus event, but CAGR fell by 0.719 points. SMH accounted for 54.5 of the 71.9 lost annual basis points.
2. [Loss forecasts, 26 rules](scripts/ridge_funding/PATHS.md) · [design commit](https://github.com/xuda1979/data-analysis/commit/87c59e029d4761f13be18ca51b640ece2e5d8669). Estimate what seven explicit allocation features add to a reduced forecast that already includes earned cash and lagged Retest weights in downside and correlation. The original description incorrectly called that reduced forecast price-only. Both fits are unchanged. The strongest label measures the largest fall from a prior peak in units of entry capital over 42 sessions. Each training observation averages actual paths after one and two sessions of delay. Both legs cost 14 bp. Every refit ends training before its decision date. Each holding can redirect up to 20% to funds with a better incremental forecast or to uninvested cash. This changes targets only. The trading account still obeys its settlement constraints.
3. [Synchronized losses, 34 rules](scripts/ridge_funding/JOINT.md) · [design commit](https://github.com/xuda1979/data-analysis/commit/951c07fb869c6f69c2aaac974c377fe985e4fb49). Each fund received credit for its return during the same drawdown or recovery of the frozen starting mix. The best joint signal achieved 1.7706 excess Sharpe. The best result in this group was a control reusing the individual loss forecasts with a 0.75-point band outside SMH and QQQ.

**Concentration persists.** [Linked attribution](results/FUNDING_paths_attribution.csv) assigns +76.12 annual bp to SMH, −36.16 to QQQ, +12.02 to GLD, −5.58 to TLT, +5.39 to UUP and a combined +1.36 to SLV and GSG, against the event model. The positions interact through available cash and the rebalance threshold. The SMH contribution alone exceeds the net gain.

**Uncertainty is substantial.** The [paired comparison with event](results/FUNDING_paths_decision.json) gives a 95% interval of −0.0108 to +0.0762 for the excess Sharpe change and −0.112 to +1.188 points for the CAGR change. We used 5,000 circular block resamples at each of 21 and 63 sessions. The [final review](results/FUNDING_review.json) adjusts the Sharpe comparison with Retest over 94 proposals and three additional controls. The 95% interval is [−0.0412, +0.3562] for 21-session blocks and [−0.0198, +0.3348] for 63. The 21-session interval for the new rule's own excess Sharpe is [1.231, 2.354]. Relative wealth versus event stayed positive when deleting any one year's log contribution, with a minimum gain of 2.01%. Gains occurred in five of eight years after fitting began, with a partial 2026. These are conditional development diagnostics. Prior searches and adaptive design add unmeasured selection risk.

## Verification and limits

The five core funds are SMH, QQQ, GLD, TLT and UUP. The event model adds US-listed SLV and GSG shares, with [two-venue BTC and ETH observations](scripts/ridge_resources/DATA.md) as signals only. Ten US-listed country funds enter the first experiment as indicators. There are no direct foreign venue or crypto trades. All prices, warmup, splits, distribution records and data limitations carry over from [Resources](RESOURCES.md) and [Global](GLOBAL.md). Recheck permissions, liquidity, lot sizes, actual fees, auction support and taxes before assuming executability. Simulated limits cannot establish real fills.

- Separate accounts use integer shares, prior-close sizing, market-on-close sales, buy limits floored to physical cents at 103% of the prior close, no buy at the limit, and the prior sale settlement and dividend payment rules. No borrowing or idle cash interest. Charge both sides. DGS3MO deductions use a two-calendar-day lag and elapsed days. The reference trades at a zero threshold, other books at 8%.
- The first 504 sessions have no learned path signal. The first refit is January 4, 2019. The final 44 origins have no mature label. Independent calculations recomputed all 94 target histories on 2,430 dates, the features and labels, 460 paired refits and all 946 ordered mark pairs per joint path. Maximum target discrepancy was below 2.5 × 10⁻¹⁴.
- Independent Python and C++ accounts checked order quantities, fills, fees, cash and daily returns. The 526 account runs include repeated controls and stresses. The largest daily return discrepancy was below 8 × 10⁻¹⁶. The leading rule submitted 7,406 standard orders with 7,301 fills. Its largest added-fund order was 0.253% of recent median daily dollar volume or less at standard size.

| Stage | All cases | Decisions | Extra stress | Reported daily net returns | Contribution |
|---|---|---|---|---|---|
| Global stress | [Grid](results/FUNDING_first_grid.csv) | [Checks](results/FUNDING_first_decision.json) | [Stress](results/FUNDING_first_stress.csv) | [Daily](results/FUNDING_first_daily.csv) | [Funds](results/FUNDING_first_attribution.csv) |
| Individual | [Grid](results/FUNDING_paths_grid.csv) | [Checks](results/FUNDING_paths_decision.json) | [Stress](results/FUNDING_paths_stress.csv) | [Daily](results/FUNDING_paths_daily.csv) | [Funds](results/FUNDING_paths_attribution.csv) |
| Joint | [Grid](results/FUNDING_joint_grid.csv) | [Checks](results/FUNDING_joint_decision.json) | [Stress](results/FUNDING_joint_stress.csv) | [Daily](results/FUNDING_joint_daily.csv) | [Funds](results/FUNDING_joint_attribution.csv) |

## Independent checkpoint through December 29, 2026

**Provisional.** As of 2026-12-30 16:45:13 UTC the US session on December 30 was still open. Both vendors agreed on all 16 closing prices for December 28–29. [FRED](https://fred.stlouisfed.org/data/DGS3MO) published the missing December 25 holiday dot. [VanEck](https://www.vaneck.com/us/en/investments/semiconductor-etf-smh/) and [Stock Analysis](https://stockanalysis.com/etf/smh/dividend/) confirmed the December 29 SMH ex-date and December 31 payment. The registered [Response runner](RESPONSE.md) advanced from its initial checkpoint. A second replay matched all six output files byte for byte. Independent microdollar accounting matched 146 orders and fills across 68 account-days with no cent-limit or quantity differences. Maximum daily discrepancy was below 3.25 × 10⁻¹⁶.

| Cohort | Sessions | Cumulative net returns at 7 bp per side |
|---|---:|---|
| Original, from Dec 28 | 2 / 252 | Reference −0.40874%, V2 +0.08849%, Dollar +0.04941%, Ridge +0.03199%, Guard +0.15078%, Rotation +0.15078%, Memory +0.05226% |
| Response, from Dec 29 | 1 / 252 | Fresh reference −0.05214%, Memory −0.06550%, Response −0.06593% |
| Retest, from Dec 31 | 0 / 252 | Warmup blocked. The two sources disagree on [XLV](https://chartexchange.com/symbol/nyse-xlv/historical/) [high](https://stockanalysis.com/etf/xlv/history/) on Dec 28 and [SMH](https://chartexchange.com/symbol/nasdaq-smh/historical/) [high](https://stockanalysis.com/etf/smh/history/) on Dec 29 by one cent each. |

Preserve the private tree in `Ridge-Forward-20261229.zip`. Verify SHA-256 `e84042c7d64dd7d8aa8c02a87f5c33a6a841b869641b966f6777bef29f9849db`. Continue Response from `response/checkpoint.json` with both subdirectories present. The top-level checkpoint digest is `c5a6288c30ec2fb904963cdf249dc145923a1fe09dd20619fc67d16e7636a5bc`. Retest still starts from `RETEST_start.json` and requires complete verified ranges including both disputed sessions. Never skip a session. Each cohort requires its first 252 sessions on its own dates and fresh matched controls. No annualization or inference from these opening sessions. No new rule has begun a prospective test.

## Reproduction

From the repository root use Python 3.12.16, NumPy 2.3.5, pandas 2.2.3, PyArrow 25.0.1 and g++ 14.2 as tested. Keep the private [Resources inputs](RESOURCES.md) and new working directories outside Git. CORE contains the frozen pre-Christmas inputs, CASH is the international distribution CSV and DIGITAL contains the two zip archives. The review checks exact prior files, including all simulated development returns. Do not replace the old inputs with a later vendor revision.

```bash
export PYTHONPATH=campaign OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m scripts.ridge_funding.study "$CORE" "$CASH" "$DIGITAL" "$WORK/first"
python -m scripts.ridge_funding.followup "$CORE" "$CASH" "$DIGITAL" "$WORK/first" "$WORK/paths"
python -m scripts.ridge_funding.final "$CORE" "$CASH" "$DIGITAL" "$WORK/first" "$WORK/paths" "$WORK/joint"
python -m scripts.ridge_funding.diagnostic "$WORK/first" "$WORK/paths" "$WORK/joint" "$WORK/review.json"
for stage in first paths joint; do
    for f in grid.csv decision.json stress.csv daily.csv attribution.csv; do
        cmp "$WORK/$stage/$f" "campaign/results/FUNDING_${stage}_$f" || exit 1
    done
done
cmp "$WORK/review.json" campaign/results/FUNDING_review.json
python -m pytest -q campaign/bt/tests/test_champion_funding.py
```

Use only the separate [forward](RESPONSE.md) and [Retest](RETEST.md) procedures with the private checkpoint for future observations. The development commands have no option to consume a forward tree.
