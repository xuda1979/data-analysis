# PORT_LA_TEU_FEASIBILITY_1 — report-only feasibility + reachability bound on the Port of Los Angeles container-throughput axis

**Status: `REPORT_ONLY_NOT_A_HUNT`.** No seal, no `FINDINGS_PRECOMMIT.md`, no candidate
weight vector entered into the book, no gate statistic on a tradeable rule, no DEAD row.
This exists solely to answer one feasibility question the frontier left open:

> After GPR/EPU (§closed), the ECB curve (US echo, corr 0.830), EIA petroleum supply,
> CFTC COT positioning and NOAA HDD/CDD were all closed at the report-only screen, the Port
> of LA monthly container-throughput (TEU) axis remained unpublished. It is a REAL-ECONOMY
> global-trade/consumption activity measure — not a survey index, not a curve, not an
> inventory level, not futures positioning, not weather — and sits on the demand side of the
> crude/product complex the champion trades. **Does a causal TEU tilt of the champion carry
> persistent (non-2020) information that could clear the sealed bar (OOS dSR ≥ +0.150)?**

The answer computed here: **NO.** No primary passes the informational screen (all three
primaries FAIL S3 with opposite-sign IS vs OOS lagged regressions), and although the
hindsight-oracle tilt ceiling reads **+0.4894** OOS dSR, the concentration audit kills it:
excluding the single 2020 shipping-crash/reopening episode the same tilt is **−0.0065**, and
the honest IS-fit tilt is +0.2555 OOS but **+0.0150 ex-2020**. Same single-2020-episode
artifact class as GPRD, NG COT, CDD_POP_CONUS and every regime conditioner. Axis **closed
cheaply** at the report-only screen; no sealed hunt is warranted.

Date: 2026-12-04 (screen) / 2026-12-09 (reach, FINDINGS). Goal `f6196a95-a7c0-4e14-ac64-2b7ccfea86eb`.

---

## 1. Data (acquired, write-once, before the screen)

- `tools/quant/data/port_la_teu/panel.csv` — 1,581 rows, 7 series (TEU_TOTAL + loaded/empty
  imports/exports breakdowns), monthly 2008-02-15..2026-11-15. Panel sha256
  `ed0834e2d7a96770f9f055e3a2ef46c9123d942fe094b9bab445a02f91e8953f` (MANIFEST.json, raw
  per-year sha256s verified). Acquisition module `port_la_teu_dl.py` computes no strategy
  statistic (law #147/#148 respected).
- **Availability rule**: every monthly observation is stamped *month-end + 1 month + 14 days*
  (~the 15th of the following month) at build time. No re-shift in the screen; ffill onto the
  champion daily calendar only. This is causal by construction.

Champion of record: RAWEW13v2 WEIGHTED gear 1.0, committed net
`campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv` (full SR **3.784489**,
IS 4.195, OOS 3.658, OOS-ex-2020 4.128, 4806 rows 2008-03-31..2026-08-28).

## 2. Informational screen (`work/screen.py`)

Pre-declared rule (fixed before output): primaries TEU_TOTAL / TEU_LOADED_IMPORTS /
TEU_LOADED_EXPORTS; an axis survives iff on ≥1 transform (`lvl`, `d1`):

| gate | test | threshold |
|------|------|-----------|
| S1 | OOS coverage | ≥ 0.80 (all primaries 1.000) |
| S2 | \|corr(transform, champ_ret)\| full and OOS | < 0.25 (all pass, ≤0.078) |
| S3 | lagged reg champ_t ~ a + b·x_{t−1}, \|t\| ≥ 2.0, SAME sign IS & OOS | **FAIL — all three flip sign** |
| S4 | same, ex-2020, same sign | FAIL |
| S5 | causal tercile SR(hi)−SR(lo) same sign IS-x20 & OOS-x20 | mixed (passes on lvl for TEU_TOTAL/IMPORTS) |

| primary | transform | lag IS t | lag OOS t | S3 | S4 | ex-2020 OOS t |
|---|---|---|---|---|---|---|
| TEU_TOTAL | lvl | +1.55 | **−3.68** | FAIL (flip) | FAIL | +0.67 |
| TEU_LOADED_IMPORTS | lvl | +2.07 | **−3.21** | FAIL (flip) | FAIL | +1.11 |
| TEU_LOADED_EXPORTS | lvl | −2.22 | **+2.53** | FAIL (flip) | FAIL | +2.81 |
| all primaries | d1 | \|t\| ≤ 1.20 | ≤ 0.27 | FAIL | FAIL | — |

Every primary's *level* has a nominally significant lagged relationship **but the sign
flips between IS and OOS** (positive → negative for throughput, negative → positive for
exports) and the ex-2020 OOS t collapses (except LOADED_EXPORTS which fails S3/S4 on the
flip). First differences are pure noise. **Negative control correct**: shuffled
TEU_TOTAL lvl → IS t −0.108 / OOS t +0.628, passes_S3 False. Primaries' cross-corr:
TEU_TOTAL vs LOADED_IMPORTS **+0.987** (one common activity factor) — so the three primaries
are not independent tests.

Verdict: `CLOSE_ALL: no primary axis passes all of S1..S5`.

## 3. Reachability ceiling (`work/reach_port_la.py`)

Strictly-causal hindsight/oracle upper bound: causal tilts w = 1 + k·signal (clip
[0.5, 1.5], signal = lagged winsorised level z / sign / expanding-tercile dummy), cost on
|dW| at 6.4bp, OOS dSR net vs champion. ORACLE = k chosen with OOS in hand; IS-FIT = k
chosen on IS<2017 only, evaluated honestly OOS.

| tilt | ORACLE OOS dSR net | ex-2020 | IS-FIT OOS net | IS-FIT ex-2020 | full SAC |
|---|---|---|---|---|---|
| TEU_TOTAL:lvl:linear_z @k0.30 | **+0.4894** | **−0.0065** | +0.2555 | +0.0150 | −3.95pp |
| TEU_TOTAL:lvl:tercile @k0.50 | +0.4189 | −0.1109 | +0.2785 | −0.0367 | −5.59pp |
| TEU_LOADED_IMPORTS:lvl:tercile @k0.20 | +0.4203 | −0.0944 | +0.2789 | −0.0251 | −5.08pp |
| TEU_LOADED_EXPORTS:lvl:linear_z @k0.40 | +0.2176 | −0.1103 | +0.0599 | −0.0049 | +4.36pp |

Best ceiling **+0.4894** (TEU_TOTAL lvl linear_z). **The ex-2020 decomposition is
decisive**: −0.0065 / −0.1109 / −0.0944 / −0.1103 — every nominally bar-clearing tilt pays
its entire OOS dSR in the single 2020 episode (LA port collapse + reopen), and the honest
IS-fit variants collapse to +0.0150 / −0.0367 / −0.0251 ex-2020, far below the +0.150 bar.
This is the same failure class as GPRD (OOS t 4.14 → 0.38 ex-2020), NG COT (oracle +0.4566
→ ex-2020 ≤ +0.069), CDD_POP_CONUS (+0.1233 → −0.4209) and every regime conditioner
(panel-vol/yield/xsec/macro/VIX/dollar/funding: all pooled-only winners).

> **Recording note.** `reach_port_la.json`'s status line reads "SEAL-WORTHY: ceiling 0.4894
> >= bar" — that string compares only the pooled ceiling against +0.150 and ignores the
> script's own ex-2020 concentration audit. Per the axis-family standard (the ex-2020
> concentration judgement is the discriminator that closed every prior axis), the ceiling is
> a **single-2020 artifact**, not a seal-worthy reach. The FINDINGS verdict supersedes the
> script's threshold string.

## 4. Verdict — CLOSE

Port of LA container throughput is real-economy information the champion does not
pre-encode (level corr ≤ 0.078), but it carries **no persistent, causally-reachable edge**:
all three primaries fail S3 (IS→OOS sign flip), and the largest hindsight ceiling
(+0.4894) is 100% concentrated in the single 2020 shipping episode (ex-2020 −0.0065; honest
IS-fit ex-2020 +0.0150). Axis CLOSED cheaply at the report-only screen; no sealed hunt, no
DEAD row (consistent with the GPR/EPU, EIA, CFTC, NOAA axis closures).

Artifacts: `work/screen.py|json`, `work/reach_port_la.py|json` (reach json written
2026-12-09). Champion unchanged (identity G-1 6.870e-16, sha16 `a8ed233bd0f6fd5d`).
