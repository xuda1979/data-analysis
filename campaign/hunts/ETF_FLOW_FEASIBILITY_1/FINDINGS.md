# ETF_FLOW_FEASIBILITY_1 — reachability probe: ETF creation/redemption flow

**Status: `REPORT_ONLY_NOT_A_HUNT` — acquisition-path probe only.**
No seal, no `FINDINGS_PRECOMMIT.md`, no candidate weight vector, no gate statistic.
Campaign law #147/#148 forbids measurement before pre-registration; none is done here.

Date: 2026-12-18. Purpose: DISCOVERY.md §2/§4.6 flagged ETF creation/redemption
fund flow as *the only open non-CBOE new-data axis*, with "no hunt, no DEAD row,
and **no proven acquisition path**." This probe resolves the acquisition-path
uncertainty under restored **direct** keyless egress (dead host proxy bypassed).

## 1. What was tested (keyless, direct egress, public-DNS pin)

| source | result | verdict |
|---|---|---|
| `www.ishares.com` IVV fund/holdings ajax CSV | HTTP 200 but body = HTML JS-challenge page (anti-bot wall, same class as Stooq), not CSV | unusable |
| `www.ssga.com` SPY fund page | HTTP 000 (no connect), JS/bot-gated | unusable |
| `efts.sec.gov` search API | HTTP 403 (endpoint auth/headers, not DNS) | unusable |
| `data.sec.gov` submissions (SPY trust CIK 884394) | **HTTP 200**, 29 NPORT-P filings, reportDates 2019-09-30..2026-09-30 | reachable |
| `www.sec.gov` NPORT-P raw XML (acc 0001410368-26-123764) | **HTTP 200**, 454,800 bytes, parses | reachable |

Raw IP egress is live (all hosts resolve via public DNS 8.8.8.8; DNS pin used
only because the **system** resolver is dead — this host's known failure mode).

## 2. Decisive finding — N-PORT carries granularity too coarse for the champion

The SEC N-PORT route is keyless and reachable, but the NPORT-P payload is a
**quarterly holdings snapshot**, not a flow series:

- `repPdDate`/`repPdEnd` = a single quarter-end date (e.g. 2026-09-30).
- Only **`totAssets` / `netAssets`** net-asset snapshots are present
  (3 tags total: totAssets, netAssets, plus N-CSRS/CORRESP context).
- **Zero flow fields**: `salesRedemption`, `repurchaseSale`, `netSales`,
  `monetaryFundFlows` all **ABSENT** from the raw XML.
- Filing cadence = **quarterly** (reportDates spaced ~91 d: 2019-09..2026-09,
  29 dates for SPY trust).
- Filing **lag** = min 49 / median **58** / max 62 days after report date.

Flow can therefore be *inferred* only as a differenced quarterly net-asset
series with a ~2-month publication lag. That is:
- 4 observations/year with 2-month lag, versus the champion's **daily**
  (4806-session) return series at 4.19 bp/yr turnover — a ~60x coarser,
  look-ahead-constrained signal.
- For most of the 20-ETF panel (only 5 of 20 have a ticker in
  `company_tickers.json`) the trust-CIK mapping must be hand-resolved, and the
  non-US / non-SEC-registered funds (VEA/VWO/EWJ etc.) have no N-PORT at all.

## 3. Consequence for the frontier

The ETF creation/redemption axis is **not acquisition-reachable at a usable
frequency**: vendor-direct CSVs are JS/bot-gated, and the one keyless structured
path (SEC N-PORT) yields only quarterly+58-day-lagged net-asset snapshots with no
published sales/redemption fields. This matches the §4.6 transfer-bound
requirement — a new stream of **SR~0.75 at ρ~−0.2** — which a quarterly lagged
NAV-diff cannot plausibly deliver, and cannot be tested causally against a daily
book without a pre-registered seal that the data cannot support.

**Status: CLOSED — no proven acquisition path at usable granularity.**
Receipt: `work/SPY_NPORT-P_2026-09-30.xml`
(sha256 `ecebbcc4a3b06225e54095d7c2eda12a4e4c9d46a512e8c2c923f8630af924ec`).
No seal spent; champion unchanged (sha16 `a8ed233bd0f6fd5d`). Recorded DEAD_IDEAS.
