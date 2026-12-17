# CFTC_COT_FEASIBILITY_1 — FINDINGS

**Status: REPORT_ONLY_NOT_A_HUNT — axis CLOSED. No sealed cycle spent, no DEAD row, no weight vector.**

Mission: pre-screen the newly-acquired keyless CFTC Commitments-of-Traders
positioning axis (weekly net non-commercial / commercial positions and open
interest for WTI, Henry Hub gas, heating oil, RBOB) against the committed
champion net, BEFORE any seal (law #147/#148). Champion RAWEW13v2 WEIGHTED gear
1.0: SR 3.7845 (IS 4.195, OOS 3.658), 4806 rows 2008-03-31..2026-08-28.

## 1. Acquisition & integrity
- `tools/quant/data/cftc_cot/panel.csv` — 18056 rows, tidy `date,series,value`,
  16 series (WTI/NG/HO/RBOB × NC_NET, NC_NET_OI, COMM_NET, OI). WTI/NG/HO
  1143 rows 2005-01-08..2026-11-28; RBOB 1085 rows 2006-02-18..2026-11-28.
  sha256 `33e665e2…a0ca809`, matches MANIFEST.json (independently re-verified).
  22 annual legacy `.xls` zips 2005–2026 archived write-once under
  `archive/20261204/` (96M), keyless (`curl --noproxy`). Keyed on the STABLE
  `CFTC_Contract_Market_Code` (067651 WTI, 023651 NG, 022651 HO, 111659 RBOB)
  to defeat year-over-year contract-name drift.
- Axis is MECHANICALLY relevant to the energy/carry champion (~0.73 gross in
  brwt*/C5ng/crack) — positioning is the canonical crowding/flow state, NOT a
  price/macro echo of the closed GPR/EPU/ECB axes.

## 2. Causal alignment (critical)
COT is measured as-of **Tuesday** and released the following **Friday ~15:30 ET**.
The acquisition script shifts every as-of date FORWARD by `RELEASE_LAG_DAYS=4`
(Tue→Sat) at panel-build time, so ffill onto the daily calendar first makes a
value usable the **Monday after release** — strictly no lookahead. `screen.py`
/ `reach_cot.py` therefore do **not** re-shift; they ffill only.

## 3. Feasibility screen (pre-declared S1–S5; 2 primaries, 10 robustness-only)
Primary = `WTI_NC_NET_OI`, `NG_NC_NET_OI` (OI-normalized net non-commercial —
the scale-free crowding measure for the two champion engines, chosen a priori
on mechanism). Both transforms (lvl, d1) screen; survive iff S1–S5 all hold.

| primary | tf | corr full/OOS | lag t IS / OOS | ex-2020 t IS / OOS | S1..S5 | survive |
|---|---|---|---|---|---|---|
| WTI_NC_NET_OI | lvl | −0.002 / +0.009 | **−2.23** / +0.50 | −2.23 / −0.69 | T T **F** F – | False |
| WTI_NC_NET_OI | d1 | −0.012 / −0.017 | +1.79 / +0.89 | +1.79 / −0.24 | T T **F** F T | False |
| NG_NC_NET_OI | lvl | −0.002 / −0.022 | −1.53 / −1.13 | −1.53 / +0.81 | T T **F** F – | False |
| NG_NC_NET_OI | d1 | −0.010 / +0.002 | +0.05 / −0.48 | +0.05 / −0.08 | T T **F** F T | False |

All series are near-perfectly orthogonal to the champion (|corr|<0.03) and
fully covered OOS (S1 true) — but **no primary passes S3** (lagged |t|≥2.0 same
sign IS & OOS). WTI lvl is the nearest miss: IS t −2.23, but OOS t **+0.50
(direction reverses)**, and ex-2020 collapses to −0.69. NG lvl never reaches
IS |t|≥2. 10 robustness-only secondaries (raw nets, commercial nets, OI, HO,
RBOB) also all fail S3 — none promotes. Negative control (shuffled WTI lvl)
correctly fails S3 (IS −0.11 / OOS −1.06).

## 4. Reachability ceiling (`reach_cot.py`)
HINDSIGHT oracle tilt of the champion (linear-z / sign / tercile; w=clip(1+k·z,
0.5,1.5); cost 6.4bp on |dW|; k grid 0.05..2.00).
- **WTI**: oracle ceiling is NEGATIVE at every k (lvl linear_z −0.0033; d1 all
  ≤ −0.05). No usable tilt.
- **NG lvl linear_z**: oracle OOS dSR net **+0.4566** @ k=2.00 (G2-compliant,
  SAC −2.99pp) — nominally above the +0.150 bar, BUT the honest IS-fit is only
  **+0.0574**. The gap is the tell.

### 4a. Concentration audit (why the NG "ceiling" is an artifact)
Decomposing the NG lvl linear_z tilt by window:

| k | OOS dSR | ex-2020 OOS | 2020 alone | IS dSR | avg_w |
|---|---|---|---|---|---|
| 0.5 | +0.2878 | **+0.0537** | +0.4893 | −0.2710 | 1.15 |
| 1.0 | +0.3564 | **+0.0692** | +0.5109 | −0.3724 | 1.16 |
| 2.0 | +0.4566 | **+0.0687** | +0.6610 | −0.4380 | 1.17 |

The entire apparent improvement is the **2020 gas shock**: ex-2020 OOS dSR is
≤ +0.069 at every k (well under the bar), 2020 alone supplies +0.49..+0.66, and
the in-sample direction is **negative** (IS dSR down to −0.438). Per-OOS-year,
the tilt is ~0 in 2017/2018, **negative** in 2019 (−0.34), 2022 (−0.34), and
~0 elsewhere — i.e. it loses in normal years and only "wins" by up-weighting
through the single 2020 crash. This is the same single-episode artifact class
as GPRD, not a persistent causal edge.

## 5. Verdict — CLOSE
CFTC COT positioning is orthogonal to the champion but carries **no persistent,
causally-reachable edge**: no primary passes S1–S5 (all fail S3; WTI even flips
sign OOS), WTI has a negative ceiling at every k, and the only nominally
bar-clearing NG tilt is a pure 2020 concentration artifact (ex-2020 ≤ +0.069)
with a negative in-sample direction. Axis CLOSED cheaply at the report-only
screen; no sealed hunt is warranted.

Artifacts: `work/screen.py|json`, `work/reach_cot.py|json`.
