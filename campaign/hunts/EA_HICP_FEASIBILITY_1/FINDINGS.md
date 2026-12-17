# EA_HICP_FEASIBILITY_1 — report-only reachability bound on the Euro-area HICP axis

**Status: `REPORT_ONLY_NOT_A_HUNT` — axis CLOSED. No seal, no `FINDINGS_PRECOMMIT.md`,
no candidate weight vector, no gate statistic on a tradeable rule, no DEAD row, no
champion change.** Closes the "EA macro (HICP, IP)" candidate from DISCOVERY §9.3
(HICP half; IP half already closed by `ECB_EAIP_FEASIBILITY_1`). Same report-only
pattern as RTMACRO/GPR/EPU/CFTC/EIA/NOAA/Port-LA/ECB-EAIP: a cheap probe confirms or
refutes reachability before any sealed cycle.

## 1. Data (acquired, write-once)

- `work/hicp_ea_overall.csv` (sha256 `a511b279c5da5db278c4b21ce8aa9b87ad6de7a86c68f66dd079d11c061588c7`)
  — ECB Data Portal `ICP/M.U2.N.000000.4.ANR`: Euro-area (changing composition) HICP
  Overall index, annual rate of change (`ANR` = YoY %), monthly, Eurostat, neither
  seasonally nor working-day adjusted. 348 monthly rows **1997-01..2025-12**
  (min −0.60, max 10.60, **last 1.90%**). Keyless direct egress
  (`curl --noproxy '*'`, HTTP 200).
- **Span limitation disclosed:** the series ends **2025-12**, i.e. **8 months
  before the champion window end (2026-08-28)** and **12 months before the current
  accrual frontier (2026-12)**. Of the 107 OOS book months only those through
  2025-12 are observable; the axis is *also* stale, not only weak. A fresher
  successor would be a different (re-opened) axis.

## 2. Echo test (data-only, before any book probe)

US reference = on-disk FRED `CPIAUCSL` (`tools/quant/hedge_fund_strats/data_fred_new/CPIAUCSL.csv`,
runs to 2026-07), YoY = 12m `pct_change`.

- EA HICP YoY vs US CPI YoY: **level corr 0.849** over the full 347-month overlap
  (1997-01..2025-12) — the euro-area inflation stream is largely a US-CPI echo.
- EA HICP YoY **vs champion monthly return**: −0.1602 full-window (n=213,
  2008-03..2025-12); **−0.2179 OOS** (n=107, 2017-01..2025-12). 3m-change: −0.1853
  full / −0.2114 OOS.

## 3. Orthogonality (residual) test — the decisive check

Regress EA HICP YoY on US CPI YoY across the champion window, take the residual,
correlate the residual with the champion monthly return (same construction as the
ECB AAA-curve closure in DISCOVERY §9.4):

| window | HICP~USCPI R² | residual-vs-champ corr | raw HICP-vs-champ corr |
|---|---|---|---|
| FULL (2008-03..2025-12, n=213) | 0.764 | **−0.0415** | −0.1602 |
| OOS (2017-01..2025-12, n=107) | 0.788 | **+0.0502** | −0.2179 |

The apparent negative raw correlation is **≈96% the US-CPI component** (R²≈0.76–0.79).
Once the US-CPI component is removed, the orthogonal residual correlates with the
champion at **|≤0.05|** — indistinguishable from noise and *in the wrong direction
sign-flip* between windows. There is no orthogonal EA-inflation information left.

## 4. 2020 dependence

Full-window raw corr splits into **ex-2020 −0.1605** vs **2020-only +0.2218**
(n=12): the small association is not a persistent signal but a sign-unstable 2020
pocket (COVID deflation→inflation whipsaw), exactly the freshness/regime artifact
that disqualified the EA-IP and RTMACRO candidates.

## 5. Prior-art reconciliation

- The **US** inflation/CPI macro stream sits in the already-dead macro-activity
  family (`DEAD_IDEAS` rows 79–96, incl. RTMACRO_VINTAGE_1 closed 2026-12-16:
  best CONS ex-2020 +0.019). The EA HICP is a 0.76–0.79-R² echo of that closed US
  stream.
- EA macro's real-activity half (EA IP) was closed by `ECB_EAIP_FEASIBILITY_1`
  (best G2-feasible OOS dSR +0.0002).

**The §4.6 transfer bound** requires a new stream of **SR~0.75 at ρ~−0.2**. EA HICP
delivers an orthogonal-residual ρ of ≤0.05 (noise) after removing the US echo, and
it is stale 8–12 months. It is **not a lever**.

**Status: CLOSED.** No sealed hunt warranted. `work/hicp_ea_overall.csv` is retained
as the feasibility receipt only. Per report-only convention no DEAD row and no seal
are written; this closes the EA-macro candidate list from DISCOVERY §9.3 in full
(IP → `ECB_EAIP_FEASIBILITY_1`; HICP → this receipt).
