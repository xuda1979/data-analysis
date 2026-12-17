# EIA_PETROLEUM_FEASIBILITY_1 — FINDINGS

**Status: REPORT_ONLY_NOT_A_HUNT — axis CLOSED. No sealed cycle spent, no DEAD row, no weight vector.**

Mission: pre-screen the newly-acquired keyless EIA weekly US petroleum-supply axis
(7 series: crude ex-/incl-SPR, Cushing, gasoline, distillate stocks, crude field
production, refinery utilization) against the committed champion net, BEFORE any
seal (law #147/#148). Champion RAWEW13v2 WEIGHTED gear 1.0: SR 3.7845 (IS 4.195,
OOS 3.658), 4806 rows 2008-03-31..2026-08-28.

## 1. Acquisition & integrity
- `tools/quant/data/eia_petroleum/panel.csv` — 14194 rows, 7 series, deepest
  1982-08-20..2026-11-27. sha256 `2d83a8b6…1aa9c4f6`, matches MANIFEST.json
  (independently re-verified). Raw weekly `.xls` archived write-once under
  `archive/20261204/`. Keyless (EIA legacy XLS, HTTP 200, `curl --noproxy`).
- Axis is MECHANICALLY relevant to the energy/carry champion (~0.73 of gross in
  brwt*/C5ng/crack), and is a physical-supply series — NOT a price/macro echo of
  the closed GPR/EPU/ECB axes.

## 2. Causal alignment (critical)
EIA weekly values are dated at their **week-ending Friday**; the WPSR publishes
the prior week's data the following **Wednesday ~10:30 ET**. `screen.py`/
`reach_eia.py` shift every week-ending date **forward by 5 calendar days
(RELEASE_LAG_DAYS)** to the availability date before ffill onto the champion
calendar. d1 therefore captures week-over-week inventory change on release days
(strictly no lookahead).

## 3. Feasibility screen (pre-declared S1–S5; 2 primaries, 5 robustness-only)
Primary = `CRUDE_STOCKS_EXSPR`, `CUSHING_STOCKS_EXSPR` (chosen a priori). Both
transforms (lvl, d1) screen; survive iff S1–S5 all hold.

| primary | tf | corr full/OOS | lag t IS / OOS | ex-2020 t IS / OOS | S1..S5 | survive |
|---|---|---|---|---|---|---|
| CRUDE_STOCKS_EXSPR | lvl | +0.046 / +0.032 | **+2.00** / +1.53 | +2.00 / **+0.47** | T T F F – | False |
| CRUDE_STOCKS_EXSPR | d1 | +0.019 / +0.015 | +1.12 / +0.05 | +1.12 / −0.44 | T T F F T | False |
| CUSHING_STOCKS_EXSPR | lvl | +0.016 / +0.029 | +0.37 / +1.36 | +0.37 / +0.69 | T T F F T | False |
| CUSHING_STOCKS_EXSPR | d1 | +0.015 / +0.035 | −0.67 / +0.19 | −0.67 / +0.01 | T T F F T | False |

All 7 series are orthogonal to the champion (|corr|<0.05, S2 true everywhere) and
fully covered OOS (S1 true) — but **none passes S3** (lagged |t|≥2.0 same sign IS
& OOS). Nearest miss is crude-ex-SPR `lvl`: IS t just hits +2.00 but OOS t is
+1.53 (<2.0) and **collapses to +0.47 ex-2020** → not a persistent relation.
5 robustness-only secondaries also all fail S3 (best: distillate lvl IS +1.39/OOS
+0.15; field-production d1 OOS +1.55/+2.34 but IS only +1.30). Negative control
(shuffled Cushing lvl) correctly fails S3 (IS +1.25 / OOS −1.22).

## 4. Reachability ceiling (`reach_eia.py`)
Even with a HINDSIGHT-fitted causal EIA tilt of the champion (linear-z / sign /
tercile; weight clipped [0.5,1.5]; cost 6.4bp on |dW|), no primary clears the
sealed +0.150 OOS-dSR bar:
- Best ORACLE ceiling **+0.0740** (Cushing lvl linear-z @k=2.00; costs −0.72pp SAC).
- Best honest IS-fit → OOS **+0.0105**.
- Crude-ex-SPR ceilings: lvl −0.003 to −0.012; d1 −0.074 to −0.132.
- d1 transforms are all negative (inventory-change tilts hurt).

## 5. Verdict — CLOSE
EIA US petroleum supply is orthogonal to the champion but **carries no persistent,
causally-reachable edge**: no primary passes S1–S5, and the hindsight ceiling
(+0.074) sits below half the +0.150 bar. Axis CLOSED cheaply at the report-only
screen; no sealed hunt is warranted. Distinct from GPR/EPU (which survived the
screen and needed the ceiling to close) and from ECB (US echo).

Artifacts: `work/screen.py|json`, `work/reach_eia.py|json`.
