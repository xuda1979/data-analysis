# GPR_EPU_FEASIBILITY_1 — report-only feasibility + reachability bound on the GPR / EPU macro axes

**Status: `REPORT_ONLY_NOT_A_HUNT`.** No seal, no `FINDINGS_PRECOMMIT.md`, no candidate
weight vector entered into the book, no gate statistic on a tradeable rule, no DEAD row.
This exists solely to answer one feasibility question the frontier left open:

> After every rule-change-on-existing-data family was measured-closed (DEAD rows 79-96)
> and the ECB curve was closed as a US-echo (corr 0.830, §9.4), two newly-acquired keyless
> macro axes — Geopolitical Risk (GPR) and Economic Policy Uncertainty (EPU) — remained
> untested. **Carries either axis information the champion net does not already encode,
> persistent beyond the single 2020-COVID episode, and strong enough that a causal tilt
> could plausibly clear the sealed bar (OOS dSR ≥ +0.150)?**

The answer computed here: **NO.** No GPR series survives; EPU passes the *informational*
screen only on its first difference, but its **causal reachability ceiling is negative**
— even the hindsight-oracle tilt (best k chosen with OOS in hand) reaches **−0.177 OOS
dSR**, far below +0.150. Both axes are **closed cheaply**, no sealed cycle spent.

Date: 2026-12-04. Goal `f6196a95-a7c0-4e14-ac64-2b7ccfea86eb`.

---

## 1. Data (acquired, write-once, before this screen)

- `tools/quant/data/gpr_epu/gpr_panel.csv` — 15,310 rows, 1985-01-01..2026-12-01, 6 series
  (GPRD, GPRD_ACT, GPRD_THREAT, GPRD_MA7, GPRD_MA30, N10D). Raw sha256
  `556d7f46..8f85`.
- `tools/quant/data/gpr_epu/epu_panel.csv` — 15,312 rows, 1985-01-01..2026-12-03, EPU_DAILY.
  Raw sha256 `bda29dae..7712d`.
- sha256 in `MANIFEST.json`, independently re-verified. Acquisition module
  `gpr_epu_dl.py` computes no strategy statistic (law #147/#148 respected).

Champion of record: RAWEW13v2 WEIGHTED gear 1.0, committed net
`campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv` (full SR **3.784489**,
IS 4.195, OOS 3.658, 4806 rows 2008-03-31..2026-08-28). Used as authoritative baseline
(a cross-env SLSQP refit differs at 5e-10 — the committed CSV is the champion of record).

## 2. Informational screen (`work/screen.py`)

Pre-declared rule fixed before output. An axis *survives* iff, on at least one transform
(level `lvl` or first difference `d1`):

| gate | test | threshold |
|------|------|-----------|
| S1 | OOS row coverage | ≥ 0.80 |
| S2 | \|corr(transform, champ_ret)\| full **and** OOS | < 0.25 |
| S3 | lagged regression champ_t ~ a + b·transform_{t−1}; \|t\| same sign IS & OOS | \|t\| ≥ 2.0 |
| S4 | same, **ex-2020**, IS and OOS | \|t\| ≥ 1.5 |
| S5 | causal expanding-tercile SR(hi)−SR(lo), same sign IS-ex-2020 & OOS-ex-2020 | sign match |

Result (primary axes only; secondaries can never promote):

| axis | lvl | d1 |
|------|-----|----|
| GPRD (headline) | fail (S3 false) | fail (S3 false) |
| **EPU_DAILY** | fail (OOS t +4.14 but IS +1.50, ex-2020 OOS +0.38 → S3/S4 fail) | **SURVIVE** (corr +0.008/−0.053/+0.008; lag t IS +3.35 / OOS +2.81; ex-2020 IS +3.35 / OOS +2.26; tercile sep IS −0.889 / OOS −1.549 same sign) |

- GPRD's raw-level "edge" is a **pure 2020 artifact** — the ex-2020 decomposition kills it
  (OOS t 4.14 → 0.38), exactly the single-episode pattern of DEAD rows 88-92. All GPR
  robustness series (ACT/THREAT/MA7/MA30/N10D) fail S3.
- Negative control (shuffled GPRD level) correctly fails S3 (t IS +0.69 / OOS +0.07).
- Cross-axis corr: GPRD vs EPU_DAILY lvl +0.175, d1 +0.018 — genuinely distinct axes, not
  each other's echo.

## 3. Survivor stress (`work/stress_epu.py`) — why the EPU d1 pass is fragile

- Winsorised dEPU: IS t +3.37 / OOS +2.55, but **OOS-ex-2020 drops to +1.62** (borderline).
- **Lag profile is erratic**, not a clean decay: lag1 +3.35/+2.81, lag2 −1.36/−0.03,
  lag3 −0.49/−1.83, lag4 +2.13/+0.73, lag5 −2.77/+2.24. A true predictive link should
  peak at lag 1 and decay; sign-flipping at lags 2–5 indicates the lag-1 t is largely noise.
- OOS sub-windows consistent-sign but **sub-threshold outside 2020**: 2017-19 t +1.47,
  2020-22 ex-2020 t +0.89, 2023-26 t +1.58. Persistence is real only when 2020 is pooled in.
- dEPU is **not a simple vol proxy**: its t is unchanged after controlling for causal
  (t−1) realised vol (IS +3.28 / OOS +2.81) and |r_{t−1}| (IS +3.47 / OOS +2.73). The
  dEPU_{t−1}→|r_t| / r_t² link is weak and OOS-insignificant (OOS t +0.18 / +0.79).

So the informational signal, while statistically present in-sample and OOS-pooled, has
R² ≈ 0.3–0.5%, an erratic lag shape, and dependence on the 2020 episode.

## 4. Reachability ceiling (`work/reach_epu.py`) — the decisive closure

Before spending a sealed G1..G7 cycle, bound the best *causal* dEPU tilt of the champion
(weight w_t = clip(1 + k·signal_{t−1}, 0.5, 1.5), causal expanding z-score / sign /
tercile; 6.4bp one-side on the overlay's own |dW|):

| tilt | ORACLE ceiling OOS dSR net (hindsight k) | IS-fitted (honest) OOS dSR net |
|------|------------------------------------------|-------------------------------|
| linear z | **−0.226** @k 0.05 | −0.863 |
| sign | −1.728 @k 0.05 | −1.728 |
| tercile | **−0.177** @k 0.05 | −0.702 |

Best oracle ceiling **−0.177**; best honest IS-fit **−0.702**. The bar is **+0.150**.
Even with hindsight parameter choice the axis cannot lift the champion — the dEPU term is
too small (R² ≈ 0.5%) and frequently wrong-signed OOS. The seam is **causally closed**.

## 5. Verdict

- **GPR (all series, both transforms): CLOSED.** No gate passes; raw-level edge is a 2020
  artifact (ex-2020 OOS t 4.14 → 0.38).
- **EPU_DAILY d1: CLOSED cheaply.** Informational signal is real but tiny, fragile
  (erratic lag, 2020-dependent), and its causal reachability ceiling (−0.177) is below the
  +0.150 bar by a wide margin. No sealed hunt is warranted.

Neither axis justifies a sealed cycle. Per the milestone plan, the lawful path forward
returns to the axis-discovery question — the next move is another genuinely-new,
IS-spanning, keyless data axis not already a US-macro echo.

Artifacts: `work/screen.py` + `.json`, `work/stress_epu.py` + `.json`,
`work/reach_epu.py` + `.json`.
