# Does the GOAL100 champion clear 3.7?

**The archived series does. The evidence for an implementable strategy does not.**
This review covers the ITER61 RAW-EW13v2 allocation at
[587195e6](https://github.com/xuda1979/data-analysis/tree/587195e6f1e20b44b72e50262709aa4b24cbc743).
The original daily file and weight vector remain unchanged. Use the
[generated card](CHAMPION_CARD.md) for the scenario table and
[JSON](results/ITER61_sharpe_audit.json) for annual returns, intervals, failed
scenarios and reconstruction errors.

[Follow-up drawdown study](CHAMPION_DRAWDOWN.md) compares seasonal gas and ETF alternatives against the corrected eight-sleeve path.

## What reproduced

Over 4,806 rows from 2008-03-31 through 2026-08-28, the zero-benchmark
Sharpe was **3.784489**. An independent loop started with one dollar split
by the stored weights. On each row it applied the individual returns to
the opening balances, calculated total wealth relative to opening wealth,
then deducted the historical allocation-change fee. It agreed with every
stored return to within 7 × 10⁻¹⁶. The pre-2017 weight refit differed by
about 5 × 10⁻⁹ in the largest coordinate on the audit machine. The verifier
checks both files by SHA-256, repeats the fixed-weight replay with a 10⁻¹²
tolerance and separately allows 10⁻⁷ for numerical optimization.

The six energy components contributed 94.25% of the sum of daily portfolio
returns before the outer fee. This attribution is arithmetic. The 30% oil
cap applies before the second redistribution, so the starting oil share
was 32.17% and drifted as high as 78.98%. The nominal 1× outer allocation
says little about underlying exposure.

## What broke

| Component | Finding | Audit treatment |
|---|---|---|
| Brent–WTI, three lookbacks | Tomorrow's log spread change influenced its own volatility multiplier. The return was labeled at entry. A negative WTI price disappeared from the logged spread. Only one leg incurred turnover costs. | [Oil](scripts/champion_oil.py) uses two arithmetic leg returns and two costs. An existing position realizes the entire move into a nonpositive price. The entry-price guard blocks establishing a fresh position there. |
| Henry Hub, two rules | Same sizing and date errors. Signed log returns differ materially from simple long or short P&L on gas spikes. | [Gas](scripts/champion_gas.py) keeps the scheduled weekday, lags price-dependent filters and charges scaled turnover. |
| `diescrack` | The source is [Gulf Coast jet fuel](https://fred.stlouisfed.org/series/DJFUELUSGULF) versus WTI. It has the oil timing defect. | [Jet](scripts/champion_jet.py) uses the repository's archived EIA quotes, both leg costs and 0.5% annual borrow on short exposure. |
| Cross-asset momentum | The current return entered its own scale. A negative oil denominator reversed the next day's sign. A decimal bond return was divided by roughly 100 again. | [Momentum](scripts/champion_other.py) preserves Wednesday decisions, corrects bond units and blocks fresh oil exposure at nonpositive marks. The calendar and two terminal vintage cutoffs were reconstructed from the archive. |
| Two-year Treasury trend | The proxy could run at 5× with no internal financing charge. | [Bond](scripts/champion_bond.py) uses opening yield for carry, duration 1.9 and the campaign's 4.5% annual funding assumption on the portion above 1×. |
| `carryv2`, `A5r2`, `dualmom` | The [carry recipe](agents/E1_20yspan/work/e1_idea4_carryv2_a1inf.py) mixes next-period oil with contemporaneous gas and gold. The required GLD start, exact SPY history and full historical equity panel could not all be recovered. | Keep these streams for the mixed sensitivity only. The primary reconstructed proxy parks their 11.94% starting share at zero interest. CFX4 already had zero weight. |

All eight recovered historical components matched their stored series
within 10⁻¹² before corrections. This establishes the recipe applied to the
available data. Historical publication times, revisions and fills remain
unverified.

## Separating bugs from assumptions

1. **Timing only.** In the seven affected, recoverable components, estimate
   volatility from completed intervals and book six forward-labeled energy
   returns on the next native quote date. Preserve log payoffs, the negative
   WTI omission, other archived inputs and historical costs. This yields
   3.7221 overall and 3.5766 from 2017 onward.
2. **One more quote of oil delay.** In that timing experiment, make just
   the Brent–WTI signals and risk estimates one observation older at entry.
   Sharpe falls to 2.2674. Separately, replacing only the three oil inputs
   in the original portfolio with the lag-one arithmetic reconstruction
   yields 2.2666. Both tests retain the original weights and all other
   allocations. The information delay is a sensitivity assumption.
3. **Eight rebuilt.** For a return realized at native quote t, entry is at
   t−1 and price-derived targets and risk estimates use information through
   t−1−lag. The execution-price guard still checks whether the entry is
   possible. Lag counts native observations. The eight-component lag-one
   proxy has Sharpe **1.5282**, annualized return **14.61%** and maximum
   drawdown **26.96%**. Keeping the three unverified active streams and the
   original drift charge gives **1.6843**. Resetting outer allocations to the
   stored weights in 2017, with prior component state retained, gives **1.6026**
   over the remaining period.
4. **Stress cases.** On 2020-04-20 [WTI spot](https://fred.stlouisfed.org/data/DCOILWTICO)
   moved from $18.31 to −$36.98. At lag zero the ten- and seven-observation
   oil sleeves lost 115.19% and 110.54% of sleeve capital. At lag five two
   sleeves also exhausted their own capital. No full-path Sharpe is reported
   for these cases. This is a component-level failure, with no assumed bailout.
   At lag one the worst portfolio day was −19.77% on 2024-01-12, when
   [Henry Hub](https://fred.stlouisfed.org/data/DHHNGSP) jumped from $3.15 to
   $13.20. Gas represented 90.48% of the last opening allocation.

### Limits of the proxy

The study freezes the starting weights, compares on the original union
calendar (including a stray Sunday) and records zero changes when a market
has no mark. Histories have different endpoints. Missing observations can
smooth daily volatility. There is no compounding of negative sleeve capital.
The corrected book pays 6.4 bp once on the initially allocated risky capital,
lets balances drift and marks to market at the end. The old 4.19 bp/year
outer fee penalized passive weight drift. Internal charges use changes in
scaled target weights at 6.4 bp per side per leg. They approximate turnover.
No instrument ledger establishes bid–ask spreads, rolls, settlement,
cross-margin, short availability or complete funding costs. Some exposures
are synthetic, including VIX and constant-duration bonds. Spot quote dates
cannot establish when quotes were available for execution.

### What the statistic measures

Sharpe uses the arithmetic mean divided by sample standard deviation, times
the square root of 252. The monthly diagnostic compounds each calendar
month, including partial endpoints, and scales by the square root of 12.
Annualized return compounds over 252 rows. The zero-benchmark convention
matches the archive. Subtracting the last strictly earlier three-month
Treasury yield divided by 252 gives a frozen Sharpe of 3.5328 if the file
is interpreted as total returns. This sensitivity is approximate because
the components mix different cash conventions.

The pre-2017 Sharpe is 4.1948 on 2,286 fitting rows. The later 2,520 rows
give 3.6576 and were used in the [ITER61 selection gates](agents/chief/coord/ITER61_DDCON/FINDINGS.md)
for drawdown and tie-breaking. A fresh holdout would require new,
unexamined data. The daily series has lag-one correlation 0.109. With
10,000 circular block resamples, seed 761, the frozen 95% percentile
interval is [3.26, 4.51] for 21-row blocks and [3.28, 4.56] for 63-row blocks.
Both include 3.7 even before accounting for model selection. The intervals
condition on each selected path and cannot correct bias in the data or
search process.

See [Sharpe on differential returns](https://web.stanford.edu/~wfsharpe/art/sr/sr.htm)
and [Lo on time aggregation](https://rpc.cfainstitute.org/research/financial-analysts-journal/2002/the-statistics-of-sharpe-ratios).

## Reproduce offline

The audit used Python 3.12, NumPy 2.3.5, pandas 2.2.3, SciPy 1.17.0
and pytest 9.2.0. From the repository root, choose an unused output directory.

```bash
python campaign/scripts/rawew13v2_build.py --verify
python campaign/scripts/champion_audit.py --output iter61-replay
python campaign/scripts/champion_card.py --stdout
python -m pytest -q campaign/bt/tests/test_champion*.py campaign/bt/tests/test_rawew13v2.py \
  campaign/bt/tests/test_verify*.py campaign/bt/tests/test_iter17_{cli_modes,walkforward,wmax_cap}.py \
  campaign/bt/tests/test_audit_champ2_round{3,5}.py campaign/bt/tests/test_metrics.py
```

The audit writes `audit.json`, `daily.csv` and `proxy_sleeves.csv`.
The historical builder's `--verify` and the independent portfolio verifier
check arithmetic only. The builder's `--audit` runs the corrected review
and prints the same JSON. Avoid regenerating historical inputs with old
research scripts. The shared risk functions now lag sizing, and the audit
isolates the original biased formulas for explicit historical comparisons.
