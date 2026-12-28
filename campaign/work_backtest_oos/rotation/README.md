# Do active losses predict which V7.1 sleeves should get capital?

**No promotion.** The full rotation raised monthly Sharpe from 5.604 to
6.671 in development, then lost to V7.1 on both return and Sharpe in
2017–2026. Two simpler controls earned more than V7.1. The increase mostly
came from changing the allocation prior, with little evidence of extra
benefit from buying recent losses.

From the repository root with NumPy, pandas 2.2+ and pytest installed, run

```sh
python campaign/work_backtest_oos/rotation/v71_rotation.py
python -m pytest -q campaign/work_backtest_oos/rotation
```

## Experiment

The comparison uses the [V7.1 deployment convention](../V71_REPLICATION_SPEC.md)
on the union of the 20 committed return files in `587195e6`. Missing returns
are zero. The panel covers 4,868 rows from January 2009 to October 21, 2026.
Fit statistics use 2009–2016. Development explored hundreds of pre-2017
variations of loss windows, activity measures, tilt strength, allocation bounds
and profit limits. We chose the full rule before running the 2017+ comparison.
The prior-only control was added later for attribution. No rule was promoted.

1. **Prior** Combine each sleeve’s training mean daily return (75%) with
   its trailing exponentially weighted mean (25%, 252-row half-life).
   Floor the result at 1e−7 and raise it to the power 1.5.
2. **Activity** A spread trading infrequently may have more opportunities
   after a loss. Multiply the prior by the exponential of the increase in
   mean daily loss relative to training, using a 10-row half-life, dividing
   by 20 basis points and clipping the exponent to ±2. Gains count as zero
   loss. Normalize proportionally within 0.5%–15% and smooth with a two-row
   half-life. The 0.5% floor relaxes V7.0’s 3% constraint.
3. **Recycling** Keep a separate history of gross contributions from
   step 2. When a sleeve contributes more than 1.25% over 21 rows, multiply
   its weight by `exp(-min(2, contribution/0.0125 - 1))`, then redistribute
   within the same bounds. All trailing inputs end at least one row before
   the return earned. Only the challenger trades daily.

Both books use 1.6× outer gross, 5.3% annual financing on the excess divided
by 252 per row and the same normalized drift model. Charge 6.4 bp per leg
on gross-scaled absolute changes from drifted weights, including inception.
We identify ten two-leg spreads by filename. The root deployment script
compares full paths with short labels, so it misses all ten, skips inception
and charges on unscaled weights. Its cost convention on this refreshed panel
with committed weights gives 31.12% and 3.673. This replay leaves the older
static ledger and its different date range untouched.

## Reused January 2017–October 2026 history

The table follows V7.1. Annual return is 12 times mean compounded monthly
return, Sharpe uses sample monthly volatility and drawdown uses daily NAV.
The last month is partial. All paths had zero losing calendar years.

| Rule | Annual return | Monthly Sharpe | Max drawdown | Losing months |
|---|---:|---:|---:|---:|
| V7.0 | 30.21% | 3.604 | 3.73% | 14 |
| V7.1, matched costs | 31.10% | 3.672 | 3.74% | 12 |
| Full rotation | 30.25% | 3.619 | 5.38% | 13 |
| No activity tilt | 28.81% | 3.575 | 3.40% | 13 |
| No recycling | 35.86% | 3.546 | 4.79% | 12 |
| Two-row signal lag | 30.39% | 3.596 | 5.08% | 14 |
| Prior only | 34.79% | 3.625 | 3.40% | 13 |

Compare paths using 20,000 paired circular bootstrap draws of six-month
blocks (seed 713). The no-recycling annual gain was **4.76 percentage
points**, with 95% percentile interval [2.52, 7.16]. Its Sharpe difference
was −0.126 [−0.622, 0.023]. The prior alone gained 3.69 points [1.75,
5.88]. The activity tilt added 1.07 points [−0.08, 2.17] over that prior.
The full rule lost 0.85 points [−3.94, 1.97].

Using Bonferroni tails for five challenger paths and two metrics, the
no-recycling return interval is [1.62, 8.21] points and prior-only is
[1.03, 6.93]. Both lower endpoints stay positive using three- and
twelve-month blocks or doubling outer trading costs. These intervals
condition on the realized paths and the chosen family. They cannot account
for historical searches across the repository, selection of the underlying
sleeves, changes in market structure or additional stress checks.

The [C4 input](../../agents/C4_metaalloc/sleeves/C4_construct_v2.csv.meta)
uses a fit through 2023 and internal scaling up to 3×. Removing C4 from
both books and renormalizing the benchmark gives 18.92% for V7.1 versus
23.85% without recycling, but drawdown worsens from 4.97% to 7.04%.
V7.1 also applies two 2026 stop decisions retrospectively from October
2024. The challenger retains all 20 sleeves throughout. This study tests
an allocation rule on historical sleeve returns. It cannot establish
instrument-level exposure, tradable prices or prospective performance.
