# NOAA HDD/CDD FEASIBILITY #1 — REPORT_ONLY_NOT_A_HUNT

**Status:** `REPORT_ONLY_NOT_A_HUNT` — axis **CLOSED**. No seal spent, no DEAD row,
no strategy weight vector, no costed sleeve, no promotion gate (campaign law
#147/#148).

Axis #5: NOAA CPC population/energy-weighted **daily Heating & Cooling Degree
Days** — a *physical weather-driven demand* driver of the champion's energy/carry
commodities (gas via C5ng, heating oil via diescrack/brwt, gas-fired power via
CDD), mechanically distinct from the closed axes (GPR/EPU sentiment indices, ECB
curve echo, EIA petroleum inventory levels, CFTC COT futures positioning).

## Acquisition (write-once, data-only)

- Script: `tools/quant/data/noaa_hdd_cdd/noaa_hdd_cdd_dl.py`
  (stdlib urllib `ProxyHandler({})` direct egress; computes NO return, NO strategy
  statistic, NO weight vector).
- Source: `https://ftp.cpc.ncep.noaa.gov/htdocs/degree_days/weighted/daily_data/<YYYY>/<file>.txt`
- Archive: `tools/quant/data/noaa_hdd_cdd/archive/20261204/<YYYY>/<file>.txt`
  + `fetch_report.json` — 6 products × 22 years (2005–2026) = 132 raw files.
- Products (census-division weighted, carry a `CONUS` aggregate):
  `Population.Heating` (HDD), `Population.Cooling` (CDD),
  `UtilityGas.Heating`, `Electricity.Heating`,
  `FuelOilKeroseneEtc.Heating`, `BottledTankLPGas.Heating`.
- Panel: `tools/quant/data/noaa_hdd_cdd/panel.csv` — tidy long
  `date,series,value`, **192,120 rows**, **24 series**,
  `2005-01-02 .. 2026-12-02`.
  `panel.sha256 = 475bc96499911744f0331421d5ab22ec69e873df4a258f114761e446217527fb`
  (independent `sha256sum` re-check matched MANIFEST.json).
- **Causality by construction:** `AVAIL_LAG_DAYS = 1` — each observation date is
  shifted FORWARD one day at build time (observed day D usable D+1). The
  screen/reach scripts therefore **only ffill** onto the champion calendar and do
  NOT re-shift (a second shift would be lookahead-safe but pointless; a missing
  shift would be lookahead). Verified: panel `date` index already begins 2005-01-02
  vs raw file first column 2005-01-01.

## Causality / alignment

Panel dates are availability-dated (+1d). `screen.py` and `reach_noaa.py` reindex
by `ffill` only. No value is ever used on the day it was observed.

## Screen (pre-declared S1–S5, fixed before output)

PRIMARIES (chosen a priori on mechanism): `HDD_UTILGAS_CONUS`,
`HDD_FUELOIL_CONUS`, `CDD_POP_CONUS`. All other 21 series robustness-only.

Champion: full SR 3.7845 · IS 4.1948 · OOS 3.6576 · 4806 rows
2008-03-31..2026-08-28.

| primary | tf | corr full | corr OOS | lag t IS | lag t OOS | ex20 IS | ex20 OOS | S1 | S2 | S3 | S4 | S5 | survive |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| HDD_UTILGAS_CONUS | lvl | −0.030 | −0.035 | −1.18 | −1.58 | −1.18 | −2.87 | ✓ | ✓ | ✗ | ✗ | ✓ | **no** |
| HDD_UTILGAS_CONUS | d1  | −0.008 | −0.017 | +1.02 | −0.02 | +1.02 | +0.87 | ✓ | ✓ | ✗ | ✗ | ✓ | **no** |
| HDD_FUELOIL_CONUS | lvl | −0.026 | −0.032 | −0.81 | −1.40 | −0.81 | −2.73 | ✓ | ✓ | ✗ | ✗ | ✓ | **no** |
| HDD_FUELOIL_CONUS | d1  | −0.009 | −0.013 | +1.49 | +0.07 | +1.49 | +0.62 | ✓ | ✓ | ✗ | ✗ | ✓ | **no** |
| CDD_POP_CONUS | lvl | +0.005 | +0.002 | +0.45 | +0.36 | +0.45 | +1.90 | ✓ | ✓ | ✗ | ✗ | ✗ | **no** |
| CDD_POP_CONUS | d1  | −0.014 | −0.024 | +2.02 | −0.23 | +2.02 | +0.27 | ✓ | ✓ | ✗ | ✗ | ✓ | **no** |

- **All three primaries FAIL S3.** Every lagged relation is at best IS-only:
  `CDD_POP_CONUS:d1` reaches IS t +2.02 but collapses to OOS −0.23 (sign flip);
  the heating series are IS-insignificant or OOS-sign-flipped ex-2020.
- Negative control (shuffled `HDD_UTILGAS_CONUS` lvl) correctly fails S3
  (IS −1.09 / OOS +0.39) — the screen does not manufacture significance.
- Seasonality confound: primaries are HDD (winter) vs CDD (summer) and
  corr(HDD_UTILGAS, CDD_POP) = −0.785 (mechanically anti-seasonal), so a single
  seasonal dummy cannot rescue both. No primary survives regardless.

`screen.json` verdict: **CLOSE_ALL: no primary axis passes all of S1..S5.**

## Reachability ceiling (hindsight upper bound, ex-2020 audited)

`reach_noaa.py`: causal tilts w = clip(1 + k·signal_{t−1}, 0.5, 1.5), signals
{linear_z (expanding-standardised, winsor 1/99), sign, causal tercile}; k grid
0.05..2.00; cost 6.4bp on |Δw|; BAR = +0.150 OOS dSR net.

| tilt | ORACLE OOS dSR net | ex-2020 | IS-FIT → OOS net |
|---|---|---|---|
| HDD_UTILGAS:lvl:linear_z | −0.0715 | −0.0500 | −0.0715 |
| HDD_UTILGAS:d1:tercile | −0.0222 | −0.0924 | −0.0516 |
| HDD_FUELOIL:lvl:linear_z | −0.0802 | −0.0576 | −0.0802 |
| HDD_FUELOIL:d1:tercile | −0.0474 | −0.1156 | −0.1648 |
| CDD_POP:lvl:linear_z | **+0.1233** | **−0.4209** | +0.0522 |
| CDD_POP:d1:linear_z | −0.0962 | −0.1241 | −0.3107 |

- **Best oracle ceiling = +0.1233 (CDD_POP_CONUS:lvl:linear_z @k=0.80)** —
  already **below** the +0.150 bar, so no causal degree-day tilt can even
  hindsight-clear the gate.
- Decisively: that ceiling is a **pure-2020 artifact** — excluding 2020 the very
  same oracle tilt is **−0.4209**. Its honest IS-fit (k=0.10) gives OOS +0.0522
  (ex-2020 −0.0483). Heating series are negative at every cycle. Same single-
  episode failure class as GPRD and the NG COT signal.

`reach_noaa.json` verdict: **CLOSE: oracle ceiling 0.1233 (ex2020 −0.4209) < bar 0.150.**

## Verdict

**AXIS CLOSED cheaply.** Physical weather-driven demand (HDD/CDD, population &
fuel-weighted) carries no persistent, non-2020, causal edge over the champion
net: all three primaries fail S3 and the best hindsight ceiling (+0.1233, itself
a 2020 artifact at −0.4209 ex-2020) is under the +0.150 bar. No sealed hunt
spent, no DEAD row. Next: probe a genuinely-new keyless axis (commodity
fundamentals / physical activity — e.g. WASDE stocks, LME/COMEX inventories,
freight/rail), report-only first.
