# FINDINGS PRECOMMIT — INCUBATOR Agent 01 (SEC EDGAR disclosure-gap audit), report-only feasibility screen

Date sealed: 2026-12-09. This document is committed BEFORE any gate statistic is
computed on any EDGAR-derived transform, before the acquisition artifact is even
pinned (the acquisition contract below is frozen at seal; the resulting panel's
sha16 is recorded into §2 only after write-once acquisition, never re-negotiated).
No peeking, no re-tuning after the panel lands. Discovery record:
`campaign/hunts/INCUBATOR_FEASIBILITY_1/FINDINGS.md` (M2 reachability matrix,
2026-12-09T14:26:08Z).

## 1. Objective and law audit

- **Law #147/#148**: a new hunt must be a NEW data axis or a rule change on
  on-disk data; pre-register before any gate measurement; negatives go to
  DEAD_IDEAS.csv; report-only feasibility screens may close an axis WITHOUT a
  seal. This is a **NEW DATA AXIS** acquisition: SEC EDGAR 10-K filing-granular
  metadata, reachable keyless (200 OK on 3/3 backbones), genuinely IS-spanning
  (index depth validated: 2001 = 43, 2005 = 206, 2008-01..03 = 6012,
  2008-04..06 = 1177, 2012 = 8598, 2024 = 6919, 2025 = 6647; all `eq`
  totals, all < 9500 vs ES window cap 10k).
- **Novelty audit**: `campaign/results/DEAD_IDEAS.csv` rows 1–97 contain no
  EDGAR / 10-K / disclosure / filing-timing row. No prior art at campaign level
  touches disclosure text or filing timing. Agent 01 is GREENFIELD.
- **Scope**: this precommit registers a **REPORT-ONLY feasibility screen** (the
  S-series below), not a sealed gate hunt. Verdicts produced: CLOSE (no DEAD
  row, champion unchanged) or ADVANCE (a subsequent, separately pre-registered
  gate hunt with a full gate family). The screen costs no seal.
- **Champion of record** (unchanged): `campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`, sha16 `a8ed233bd0f6fd5d`, 4806 rows 2008-03-31..2026-08-28, SR 3.7844894672049048, CAGR 0.23860978396835986, MDD −0.03304849169440516. relw sha16 `2b0f5fbc43113149`.

## 2. Frozen data contract (acquired write-once, sealed before acquisition)

| item | frozen value |
|---|---|
| endpoint | `https://efts.sec.gov/LATEST/search-index` |
| query | `q="item 1a"`, `forms=10-K` (returns 10-K + 10-K/A) |
| date range | `dateRange=custom`, `startdt=<p>-<lo>`, `enddt=<p>-<hi>`, quarter granularity (Y0=2008, Y1=2026) |
| pagination | `from`=0,100,200,… per quarter; stop at short page (<100); page size fixed 100 (size param ignored, verified) |
| UA | `Research Feasibility Probe research.contact@example.com` (SEC-compliant contact UA; 403 otherwise) |
| rate | 0.45 s between requests; parse/HTTP-guarded retries ×5 (transient 000s observed) |
| RED gates | any quarter total ≥ 9500 → FAIL (window-cap proximity, no partial pin); collected rows ≠ sum(quarter totals) → FAIL |
| output | `work/edgar_10k_panel.csv.gz` + `.sha256.json` (adsh, form, file_date, period_end, file_type, cik, name; dedup by adsh; sha256 of the uncompressed CSV) |
| generator | `work/acquire_edgar_10k.py` (frozen at seal, sha256 recorded after run) |

Panel sha16 to be recorded here after acquisition: **________ (filled post-acquisition, never re-opens the contract)**.

## 3. Hypothesis

- **H1**: The aggregate timing entropy of 10-K disclosure across US issuers
  (when firms choose to file, and how irregular that pattern is) carries
  information about the champion net's forward returns that is NOT already
  encoded in the champion (which is built from futures term-structure, carry,
  vol and momentum sleeves — no disclosure-text content).
- No claim about text semantics is made at this stage: the screen uses only
  filing-time metadata (date, form-type, CIK), which is exactly the
  "disclosure timing" half of the agent-01 spec. The language-complexity half
  (items / xsl / description fields present in EFTS `_source`) is examined only
  as a secondary timing-independent transform; if the metadata cannot support
  it, that transform FAILS and is dropped (report-only discipline, no seal).

## 4. Frozen methodology (report-only screen)

- **Champion series**: pinned CSV above (sha16 verify at run time; fail-closed).
  Champion return `r_t` = daily log total return.
- **Panel transforms** (built from `edgar_10k_panel.csv.gz` after pin, as-of
  t−1, strictly causal, no future info):
  - **T1 (primary) — disclosure-timing entropy**: per CIK with ≥3 filings,
    trailing-5-year share of that CIK's 10-K/10-K/A filing dates across
    semiannual bins → H_CIK = −Σ p_b ln p_b; aggregate `ent_t` = equal-weight
    cross-sectional mean of H_CIK over CIKs that filed in quarter q(t−1);
    z-scored on pooled IS.
  - **T2 (secondary) — amendment/complexity proxy**: `share_am_t` = trailing-63d
    share of 10-K/A amendment filings in the total 10-K+10-K/A count (a
    disclosure-attention proxy), z-scored on pooled IS. If EFTS `items`/`xsl`
    are populated → T3 variety proxy, else T3 not constructed.
- **Screen gates (family standard, report-only)**:
  - S1 OOS coverage ≥ 0.80 (non-NaN fraction of OOS dates with the transform).
  - S2 |corr(transform, champion r)| < 0.25 full and OOS (not a champion echo).
  - S3 lagged regression `r_t = a + b·transform_{t−1} + e` |t|≥2.0, same sign
    IS and OOS.
  - S4 same ex-2020 |t| ≥ 1.5.
  - S5 causal expanding-tercile SR(hi)−SR(lo) same sign IS-ex-2020 and
    OOS-ex-2020.
- **Verdict rule**: all selected transforms FAIL S3/S5 → **CLOSE** (report-only,
  no DEAD row, champion unchanged). Any transform passes S1–S4 with same sign
  and S5 consistent → ADVANCE to a separately pre-registered gate hunt (fresh
  seal, full gate family incl. controls). No transform passes → CLOSE_ALL.

## 5. Budget and registry

- Cost: keyless, free data; ~76 quarter-window requests bounded by retry caps;
  no cash budget consumed. No seal spent (report-only).
- Documents: FINDINGS.md (M2 matrix) + this precommit + screen results to be
  written to `FINDINGS_AGENT01_SCREEN.md` at completion.
- Falsification: champion sha16 mismatch at run time → abort (fail-closed);
  acquisition RED gates → abort acquisition, log blocked.
