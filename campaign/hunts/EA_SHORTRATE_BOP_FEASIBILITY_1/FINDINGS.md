# EA_SHORTRATE_BOP_FEASIBILITY_1 — report-only orthogonality screen on the last two unprobed ECB-portal cells (EA EURIBOR-3M short rate, EA goods balance / BoP)

**Status: `REPORT_ONLY_NOT_A_HUNT` — both cells CLOSED. No seal, no
`FINDINGS_PRECOMMIT.md`, no candidate weight vector, no gate statistic on a
tradeable rule, no champion change.** This is a data-only feasibility /
orthogonality screen — the same lawfulness class as the DISCOVERY §9.4 EA
AAA-curve screen — **not** a strategy measurement under #147/#148.

## 0. Why this exists

DISCOVERY §9.3 (2026-12-01) listed four ECB Data Portal candidate axes beyond the
AAA curve: "EA curve by rating, EURIBOR/€STR rates, EA macro (HICP, IP),
balance-of-payments". Since then: EA HICP (`EA_HICP_FEASIBILITY_1`) and EA IP
(`ECB_EAIP_FEASIBILITY_1`) were closed report-only; the AAA curve axis was closed
on orthogonality (§9.4, DEAD row 96). **EURIBOR/€STR and balance-of-payments
remained the two unprobed cells** — distinct information families (short-rate
carry / external-balance flows) that are not information-identical to the curve
slope and therefore were not covered by the §9.4 slope-echo closure. This doc
closes them.

## 1. Reachability (pinned-IP egress; system resolver sinkholed)

The host resolver currently flaps to a global DNS sinkhole (`198.18.0.0/15`), so
the pooled `urllib`/default-DNS paths fail. Public DNS resolves the portal to a
real IP (`data-api.ecb.europa.eu → 80.90.16.29`); all fetches below used
`curl --noproxy '*' --resolve data-api.ecb.europa.eu:443:80.90.16.29` (HTTP 200).
This is the same direct-egress path DISCOVERY §9 / `ecb_curve_dl.py` use; the
sinkhole is a transient host condition, not an ECB-specific block.

## 2. Data acquired (write-once receipts)

- `work/ecb_euribor3m_monthly.csv` (sha256 `fb8551f1…a0ae4fe`) — ECB
  `FM/M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA`: Euro-area 3-month EURIBOR, monthly
  historical close, **395 rows 1994-01..2026-11** (fresh).
- `work/ecb_bp6_goods_monthly.csv` (sha256 `690e2b93…2f589573`) — ECB
  `BP6_PUB/M.N.I8.W1.S1.S1.T.B.G._Z._Z._Z.EUR._T._X.N`: Euro-area (I8) goods
  balance vis-à-vis world, net transactions, EUR, **288 rows 1999-01..2022-12**
  (legacy `BOP` flow only ran to 2014-08; BP6_PUB is the current successor but
  itself stops at 2022-12).
- Screen script: `work/screen.py` (reproduces every number below).

## 3. Screen — EA EURIBOR-3M (short-rate cell)

- **Echo test vs US 3M (FRED DGS3MO):** monthly level corr **+0.6705**,
  monthly-change corr **+0.2571** (n=239) — EA short rate is a partial
  US-short-rate echo, the same coupling shape as the EA curve (§9.4: level
  0.830 / change 0.475; here weaker but same direction).
- **Information vs champion monthly return:** 1m/3m/6m EA-3M change corr
  **−0.0595 / −0.0343 / −0.0357** (n=222) — all ≤0.06, indistinguishable from
  noise.
- **Residual test:** regress EA-3M monthly change on US-3M monthly change, take
  the residual, corr vs champion = **+0.0227** (raw −0.0595) — once the US
  short-rate component is removed, essentially nothing remains.

## 4. Screen — EA goods balance (balance-of-payments cell)

- Feature corr vs champion monthly return (n=178, 2008-03..2022-12 overlap):

  | feature | contemporaneous | next-month (signal→ret) |
  |---|---|---|
  | goods YoY | +0.0684 | +0.0902 |
  | goods 3m-change | +0.0719 | +0.0890 |
  | goods z60 | +0.0120 | +0.0297 |

  All ≤0.09 — noise-level, no sign of exploitable persistence.
- **Span limitation disclosed:** BP6_PUB goods balance ends **2022-12**, i.e.
  ~3.7 years stale relative to the champion's 2026-08 end; even the screening
  overlap loses the 2023-2026 regime entirely. The axis is *also* stale, not
  only weak.

## 5. Disposition

- **Short-rate cell:** the EA 3-month rate is a US-short-rate echo (level 0.67,
  change 0.26) with ~zero orthogonal information vs the champion (residual
  +0.023). The US short-rate / carry family is already dead (DEAD row 18
  fx deposit-rate carry blocked; short-rate carry measured-closed). An EA
  re-parameterization of a US-echo, noise-residual stream cannot clear the §4.6
  transfer bound (needs SR~0.75 at ρ~−0.2). **CLOSED — no sealed hunt.**
- **BoP cell:** EA goods balance carries ≤0.09 corr with the champion and the
  freshest available series is 3.7y stale. **CLOSED — no sealed hunt.**
- Neither cell produced a candidate stream; both are causally closed as
  re-parameterizations of already-dead families or as stale, noise-level
  external-balance flows.

**Recorded as DEAD_IDEAS row 99** (1-based data rows, header excluded; EA-AAA is
row 96, INCUBATOR 97, ETF 98). Receipts (`work/*.csv`, `work/screen.py`)
retained as the feasibility evidence only.
