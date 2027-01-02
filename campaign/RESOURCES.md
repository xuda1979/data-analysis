# Ridge with global equities, commodities and digital asset signals

**December 30, 2026 · Development only.** Among 120 candidates, the highest standard excess Sharpe was **1.7662**, with **27.709% CAGR** and **10.119% maximum drawdown**. The model traded silver and broad commodities in addition to the original holdings. It used BTC and ETH prices as signals. Compared with the same incremental Ridge forecast without those changes, it gained 0.493 percentage points of growth, reduced drawdown by 0.168 points and gained 0.0285 in excess Sharpe. The larger apparent improvement against Retest includes earlier research.

**No nomination.** The leading model beat the matched reference on growth, drawdown and excess Sharpe in all four settings. Its standard drawdown was 0.281 points worse than Retest and turnover rose 11.96%, above the 10% allowance. Neither Sharpe reached 2. Keep all frozen rules and the failed holdout unchanged.

## Compare the same dates

Use the entire common archive window, January 3, 2017 through August 28, 2026, covering 2,427 US sessions. The longer [Transfer study](TRANSFER.md) ends in December. Its figures are unsuitable for direct comparison. The controls below were recalculated through August with final liquidation on the same date.

| Portfolio at 7 bp per side, one session of delay | CAGR | Max drawdown | Excess Sharpe | Zero-rate Sharpe | Turnover per 252 sessions |
|---|---:|---:|---:|---:|---:|
| Matched ETF reference | 23.089% | 13.644% | 1.2470 | 1.4102 | 9.30× |
| Registered Ridge Retest | 25.573% | 9.838% | 1.6409 | 1.8389 | 14.15× |
| Incremental 42-session forecast | 27.216% | 10.286% | 1.7378 | 1.9353 | 15.56× |
| Incremental plus silver and broad commodities | 27.596% | 10.298% | 1.7520 | 1.9485 | 15.79× |
| Same portfolio plus two-exchange signal | **27.709%** | **10.119%** | **1.7662** | **1.9636** | 15.84× |

At the standard setting the final row gained 958.87% cumulatively after fees. Its worst decline ran from September 2 to September 23, 2020. Retest's worst decline ran from January 29 to February 5, 2026. The event portfolio's excess Sharpe was 1.6621 through 2021 and 1.8731 from 2022 onward. Deleting any single calendar year's log contribution left relative wealth at least 10.96% higher than Retest. This checks sensitivity within one development history.

The next table reports **CAGR / maximum drawdown / excess Sharpe**. The event model is called `metal_common_1_both` in [the results](results/RESOURCES_spot_grid.csv). The lag counts US sessions from each decision to execution.

| Per-side cost and lag | Matched reference | Ridge Retest | Event model |
|---|---|---|---|
| 7 bp, one | 23.09% / 13.64% / 1.247 | 25.57% / 9.84% / 1.641 | 27.71% / 10.12% / 1.766 |
| 14 bp, one | 22.28% / 13.77% / 1.205 | 24.22% / 10.62% / 1.555 | 26.30% / 10.21% / 1.681 |
| 7 bp, two | 22.83% / 14.03% / 1.230 | 24.69% / 10.00% / 1.580 | 26.38% / 10.36% / 1.686 |
| 14 bp, two | 22.03% / 14.10% / 1.189 | 23.55% / 10.40% / 1.509 | 25.04% / 10.50% / 1.602 |

Under combined stress, the unmodified incremental forecast earned 25.035% CAGR and 1.5950 excess Sharpe. Adding commodities and the digital signal together yielded only **0.81 bp per year** of additional growth at that setting. With [21 bp and three sessions of delay](results/RESOURCES_spot_stress.csv) the event model earned 22.961% with 11.096% drawdown and 1.4641 excess Sharpe.

## Which instruments helped?

- **Commodity and country allocation.** Every fifth session the strongest standard model used the preceding 126 sessions to rank SLV and GSG by return relative to volatility. It allocated only spare budget up to 95%, with liquidity and volatility limits. SLV contributed +32.64 annual bp and GSG +14.55 bp. Changes in the original holdings, including cash availability and costs, contributed −9.11 bp. One extra session of execution delay reduced the overall gain of +38.08 bp to −5.67 bp. Contributions allocate each day's fees to the fund traded, convert returns to log growth and scale to the CAGR change against the immediate parent.
- **Countries.** A separate competition also admitted ten US-listed funds for Europe, Asia and Latin America. The highest standard excess Sharpe in that group was 1.7362. Its country holdings added 6.12 annual bp, while the entire allocation lost 25.50 bp versus the incremental model. The strongest overall result held no country funds. No direct local exchange fills or account permissions are assumed. See [market coverage](scripts/ridge_global/markets.csv).
- **BTC and ETH.** The strongest event rule required agreement on direction at Bitstamp and Gemini for both assets. It used the weakest one-day move. Moves below 2% supplied no event, with full strength at 8%. For five US decisions a negative event reduced SMH and QQQ exposure and a positive event could use spare budget. Signals used observations preceding 16:00 UTC and were acted on only after the US decision close and the execution lag. Compared with the commodity parent, the changes in CAGR were +11.25, +12.82, +1.34 and +8.49 annual bp in table order. Its drawdown increased under the third setting. No digital asset orders were simulated.
- **Oil and natural gas.** The highest standard excess Sharpe after adding USO and UNG was 1.7612 with 27.617% CAGR and 10.164% drawdown. It lost 9.20 annual bp versus the event model. Each 16-share starting lot was reduced in proportion to the reverse splits, with whole shares throughout. Smoothed controls separate slower rebalancing from the effects of the new holdings.

## Search history and uncertainty

Each design was recorded before its own performance was calculated. Later stages used earlier findings. These are adaptive comparisons on the same dates. Of 120 candidates, 118 improved growth, maximum drawdown and excess Sharpe versus the matched reference at both fees and both delays. None did so against Retest in all four settings.

| Design before scoring | Candidates | Highest minimum excess Sharpe across settings | Results |
|---|---:|---:|---|
| [Silver, broad commodities and ten countries](https://github.com/xuda1979/data-analysis/commit/55bef0181d78036fe9d837ddb56ac7dad6434a68) | 48 | 1.6058 | [Grid](results/RESOURCES_primary_grid.csv) · [Decisions](results/RESOURCES_primary_decision.json) |
| [Two-exchange digital events](https://github.com/xuda1979/data-analysis/commit/f9702acc1b001ee0a76bfd56f0d8fb6ca148dea2) | 36 | 1.6038 | [Grid](results/RESOURCES_spot_grid.csv) · [Decisions](results/RESOURCES_spot_decision.json) |
| [Energy funds](https://github.com/xuda1979/data-analysis/commit/74f143cb729999c271e8fb4aee99bbcc8e51dba6) | 36 | 1.5963 | [Grid](results/RESOURCES_energy_grid.csv) · [Decisions and union intervals](results/RESOURCES_energy_decision.json) |

With 5,000 paired circular resamples and 21-session blocks the event model's nominal 95% excess Sharpe interval is 1.204 to 2.326. The paired interval for its CAGR gain against the matched reference is −1.17 to +10.53 percentage points. Compared with the commodity parent, the Sharpe gain interval is −0.0029 to +0.0337. Compared with Retest the simultaneous Sharpe gain interval is **−0.066 to +0.317** with 21-session blocks and **−0.040 to +0.290** with 63-session blocks. The latter comparisons include all 120 candidates, the incremental model and three smoothing controls. Earlier searches and adaptive design add uncertainty outside these intervals.

The [subsequent timing check](https://github.com/xuda1979/data-analysis/commit/17ce63aa63750eff7cc75d6907d38b58775b1488) held the portfolio rule constant but delayed its event input by 5, 21, 63 or 126 US sessions. Current information beat all four delayed versions on CAGR and excess Sharpe in each setting. At combined stress the 63-session delay still reached 1.6010 versus 1.6021 for the current event. These [explanatory comparisons](results/RESOURCES_timing.csv) were ineligible for selection. They do not establish independent predictive power.

## Data quality and capacity

- See [the underlying protocol](ETF_VALIDATION.md), [global inputs](GLOBAL.md), [metals and commodity evidence](scripts/ridge_resources/COMMODITIES.md), [oil and gas evidence](scripts/ridge_resources/ENERGY.md) and [minute archives](scripts/ridge_resources/DATA.md). The historical warmup starts in 2007. Each added commodity fund passed 2,931 session checks from 2015. All 1,144 recent closes compared with ChartExchange matched to within half a cent. Non-close fields conflicted and were excluded for those funds. Older prices were not cross-checked in full. DBC had two dates outside the US session calendar and a suspected alignment error. DBA lacked volume. Exclude both.
- Use 450 dated cash entries across the common holdings and international panel, including payment restrictions. No cash distributions to continuing holders were identified for the four added trusts or funds. Of 3,212 calendar dates in the overlapping spot history, 3,029 had four prints in the chosen hour. Require both endpoint prices per asset to agree within 0.5% across venues. Only 1,922 US decisions had valid one-day comparisons. No price is carried over a gap. With no event, previous effects expire on schedule. Archived data can be revised.
- Simulate each portfolio from $100,000 in cash with no borrowing, leverage or cash yield. Charge every fill, including final sales. Size whole-share orders from prior marks. Use exact-cent buy limits and market-on-close sales, the original settlement delays and the two-calendar-day lagged Treasury reference. Keep the matched reference's zero threshold and others' 8% threshold. The Python and C++ ledgers independently matched 3,606,969 submissions and 3,556,370 fills over 536 principal scenario rows including repeated controls. Maximum absolute daily return difference was below 8.25 × 10⁻¹⁶.
- The leading event rule's peak new order was 0.237% of prior 21-day median dollar volume. At $1 million this rose to 2.371%, above the experiment's 1% limit for the main account. Daily volume cannot establish closing auction depth. The standard result does not demonstrate scalability.

## Forward status and reproduction

No new session was scored. During the December 30 Shanghai review only December 28 was complete in the US. [FRED](https://fred.stlouisfed.org/data/DGS3MO) still ended on December 24, short of the required December 25 observation. For Retest only, [ChartExchange](https://chartexchange.com/symbol/nyse-xlv/historical/) and [Stock Analysis](https://stockanalysis.com/etf/xlv/history/) disagreed on XLV's high by $0.01. Never infer a missing row, skip a session or change a cutoff. Each registration needs its own first 252 untouched sessions to establish both Sharpe ratios at least 2, higher elapsed-day CAGR and lower drawdown than its matched comparison.

Run in a full checkout using Python 3.12.16, NumPy 2.3.5, pandas 2.2.3, PyArrow 25.0.1 and Linux g++ with C++17. Use fresh output paths. CORE is the pinned December 24 input directory. CASH points to the unchanged international.csv described in [Global](GLOBAL.md). DIGITAL contains the two private minute ZIP files named in [the input audit](scripts/ridge_resources/DATA.md). The private Ridge-Commodity-Evidence-20261230.zip supplies the four independent price comparisons. Do not commit provider observations.

```sh
export PYTHONPATH=campaign OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m scripts.ridge_resources.study "$CORE" "$CASH" primary
python -m scripts.ridge_resources.follow "$CORE" "$CASH" "$DIGITAL" primary spot
python -m scripts.ridge_resources.energy "$CORE" "$CASH" "$DIGITAL" primary spot energy
python -m scripts.ridge_resources.timing "$CORE" "$CASH" "$DIGITAL" timing.csv
for group in primary spot energy; do
  for file in grid.csv daily.csv stress.csv decision.json; do
    cmp "$group/$file" "campaign/results/RESOURCES_${group}_$file" || exit 1
  done
done
cmp timing.csv campaign/results/RESOURCES_timing.csv
python -m pytest -q campaign/bt/tests/test_champion*.py
```

The first energy summary stopped because an interval helper expected several alternatives and an older control label. The paired calculation now passes the explicit parent and reports it by name. The pre-existing grids, stress results and daily paths were unchanged. A second end-to-end reconstruction reproduced all 15 files from the three principal runs byte for byte, including the three local full-family return panels.
