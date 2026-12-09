# INCUBATOR_FEASIBILITY_1 — per-agent data feasibility + IS-span record (M2)

**Status: `REPORT_ONLY_NOT_A_HUNT`.** No seal, no `FINDINGS_PRECOMMIT.md`, no candidate
weight vector, no gate statistic on a tradeable rule, no DEAD row. This records the M2
milestone of goal `1251a82e-2a9e-4d02-91ba-7fbf26ed7924` (research-agents incubator):

> For each of the 10 incubator agent specs (README-only, all at `[ ] 预注册`), is its data
> backbone **reachable from this host keylessly**, does it **span the champion's in-sample
> window** (2008-03-31..2026-08-28), and is the axis **novel** at campaign level?

The answer feeds M3 (select the 1-2 most feasible agents and push them to pre-registration,
law #147/#148).

Date: 2026-12-09. Probe run `M2_AGENT_REACHABILITY_PROBE 2026-12-09T14:26:08Z` + prior
session probes (2026-12-08) + 3x retry loops on contended endpoints.

---

## 1. Method

- Direct keyless egress via `curl --noproxy '*'`. SEC EDGAR requires a contact-style UA
  (`Research Feasibility Probe research.contact@example.com`); other hosts accept either.
- Every endpoint probed with `-w '%{http_code} %{size_download}'`, `-m 15`, 3 attempts
  (first 200 wins). Endpoints that flapped across runs (000 vs 200) were re-confirmed
  with dedicated 3x loops; a majority-200 endpoint counts reachable with transient flakiness
  flagged.
- Endpoint content verified where it matters: EDGAR fulltext returns real Elasticsearch
  JSON (`hits.total.value >= 10000` for `"item 1a"` in forms=10-K); Ritter IPOALL.xlsx is a
  valid xlsx (zip OK, 811 rows, 34 shared strings, real column notes); Binance kline zip
  unpacks a real CSV; Hyperliquid POST returns the meta universe.
- On-disk reuse confirmed for the commodity/central-bank backbones at
  `tools/quant/data/cftc_cot/panel.csv` (609,730 B) and `tools/quant/data/eia_petroleum/panel.csv` (553,184 B).

## 2. Reachability matrix (10 agents)

| # | Agent | Data backbone | Probe verdict | Notes |
|---|-------|--------------|---------------|-------|
| 01 | SEC disclosure gap audit | EDGAR full-text search (`efts.sec.gov/LATEST/search-index`), `companyfacts`, `submissions` | **REACHABLE** 200 / 60 KB / 163 KB / 128 KB, keyless | Real structured hits; `"item 1a"`+10-K ≥10,000 hits. Full-text index ~1993+ |
| 02 | Cross-asset intent execution | Binance Vision klines, Hyperliquid API (POST), Yahoo chart | **REACHABLE** 200 (zip real), 200 (POST `meta`), 200 | Batch GET→405 is a probe artifact; correct POST returns 200 |
| 03 | Evolving strategy agent | On-disk champion-relative panels; rule evolution | **ON-DISK** — no new data required | Feasibility = prior rule-change families, all measured-closed (DEAD rows 79-96) |
| 04 | Market microstructure sandbox | FI-2010 LOB dataset | **BLOCKED** 404 / 000 | messefelix + mfilho GitHub mirrors 404; lta.csc.fi dataset 000. Single-year 2010 data anyway (not IS-spanning) |
| 05 | AIS supply-chain sentinel | EIA petroleum | **ON-DISK but axis closed** | Panel present (553 KB); EIA axis screen-closed at campaign level (EIA_FEASIBILITY_1) |
| 06 | Earnings-call delta agent | ECTSum, earnings filings | **PARTIAL** — ECTSum 404/401 auth; SEC EDGAR fallback reachable | ECTSum not publicly hosted keylessly; dataset 2019-20 only (not IS-spanning); SEC backbone same as agent 01 |
| 07 | Central-bank whisper | Fed transcripts/speeches, FRED, BEA | **PARTIAL** — Fed site hard-404 from origin; FRED 200, BEA 200 | `fomchistorical.htm` returns real "Page not Found" title (confirmed); FRED VIXCLS 200 / 16 KB; BEA API 200 |
| 08 | Commodity ABM sandbox | CFTC COT, EIA, NOAA | **ON-DISK but all axes closed** | CFTC panel present (610 KB); COT/EIA/NOAA all screen-closed (CFTC_COT/EIA_PETROLEUM/NOAA_HDD_CDD feasibility files) |
| 09 | Sentiment × IPO cycle | BW/Wurgler sentiment indices, Ritter IPO data | **PARTIAL** — BW flaky (200/200/000 pattern), Ritter 200 | Ritter IPOALL.xlsx valid (811 rows); BW index is monthly 1965+, single cross-section, and connection flaky keylessly |
| 10 | LLM consensus dissenter | DeepSeek API, news text | **BLOCKED** 401 | No keyless NLP backbone confirmed this session |

## 3. IS-span record (champion window 2008-03-31..2026-08-28)

| Source | Start | Spans IS? | Frequency |
|--------|-------|-----------|-----------|
| SEC EDGAR full-text index | ~1993 | **YES** | per-filing (aggregatable daily/weekly) |
| FRED (e.g. VIXCLS) | 1990+ | **YES** | daily |
| BEA API | 1929+ | **YES** | monthly/quarterly |
| Yahoo chart (SPY) | 1993+ | **YES** | daily |
| Binance Vision klines | 2017-08 | **NO** (OOS-only) | daily |
| Hyperliquid | 2023+ | **NO** (OOS-only) | per-L2 |
| FI-2010 LOB | 2010 | **NO** | 10-day window |
| ECTSum | 2019-20 | **NO** | conference-call sample |
| BW/Wurgler indices | 1965+ | **YES** (monthly, flaky) | monthly |
| Ritter IPO database | 1960s+ | **YES** (monthly, low-freq) | monthly |
| CFTC COT / EIA / NOAA | 1986+ / 1982+ / 1950s+ | **YES but axes closed** | weekly |

## 4. Verdict and M3 direction

- **Only one agent has a backbone that is simultaneously reachable-keyless, genuinely
  IS-spanning, and greenfield at campaign level: Agent 01 (SEC EDGAR disclosure-gap
  audit).** No EDGAR/disclosure/10-K/IPO-entropy rows exist in `DEAD_IDEAS.csv` (rows
  79-96 close rule-change families; none touch disclosure text). Full-text search is live,
  free, keyless, and gives dated filing-level metadata (timestamp, size, section) —
  exactly the two signal inputs the spec needs (disclosure timing + language-complexity).
- Agent 02 is reachable but its crypto data only spans the OOS window (2017+) — no
  IS-spanning daily axis; demoted.
- Agents 04/10 are keyless-blocked this session → demoted.
- Agents 05/07/08/09 have reachable or on-disk data, but the axes are either closed at
  campaign level (CFTC/EIA/NOAA), non-spanning (ECTSum/FI-2010), low-frequency
  (BW/Ritter), or hosted on an unstable keyless endpoint (BW) / hard-404 origin (Fed).
- Agent 07 merits a secondary mention: FRED daily (VIXCLS 1990+) is reachable, but the
  Fed-transcript text backbone (the actual novel part) is not reachable from this host
  today; Agent 01 is the clean pick for M3.

**M3 action:** pre-register Agent 01 (SEC EDGAR disclosure-gap audit) per law #147/#148 —
write `FINDINGS_PRECOMMIT.md` + sha256 **before** any gate measurement; design the
signal so that both inputs (filing-time entropy, section-length/complexity delta) are
computable from EDGAR metadata alone (no paid NLP layer required).
