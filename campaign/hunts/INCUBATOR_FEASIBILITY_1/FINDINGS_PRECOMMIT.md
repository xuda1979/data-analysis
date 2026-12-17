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
| RED gates | any quarter total ≥ 9500 → FAIL (window-cap proximity, no partial pin); per-quarter `pages != ceil(total/100)` → FAIL (pagination incomplete: truncated fetch or window docroll shift); empty `_id` in a page → FAIL; per-year identity `kept == raw_hits − dup_hits` → FAIL (every fetched hit is kept or counted as a duplicate; a shortfall means silent loss) |
| output | `work/edgar_10k_panel.csv.gz` + `.sha256.json` (adsh, form, file_date, period_end, file_type, file_desc, cik, name, doc_id, file; dedup by doc `_id`; sha256 of the uncompressed CSV) |
| generator | `work/acquire_edgar_10k.py` (frozen at seal, sha256 recorded after run) |

**Contract amendment (2026-12-10, fail-closed diagnosis, recorded here):** the
first run (submission-level dedup by adsh) hit the reconciliation RED gate:
2008 collected 8476 adsh != sum(quarter totals) 8742 — fail-closed, no artifact
written, exactly as the contract requires. Diagnosis: EFTS indexes DOCUMENTS
(elasticsearch `edgar_file`): one submission (adsh) carries multiple document
hits that share an adsh (verified: "FORM 10-K" + "ANNUAL REPORT" + "10-K
UNOFFICIAL PDF"; sample page 100 doc-rows / 98 unique adsh). The API `total`
is a DOCUMENT count, so submission-dedup can never reconcile. Amendment:
collect ALL document rows (dedup by doc `_id`), reconcile at document level,
pin the document panel; the submission-level (one 10-K event per adsh) panel
is derived downstream in `screen_agent01.py` (documented derivation rule). All
gate thresholds and fail-closed behavior unchanged.

**Contract amendment (2) (2026-12-10, second fail-closed diagnosis, recorded
here):** the amended (doc-dedup) 2008 run ALSO hit the RED gate:
collected 8740 != sum(quarter totals) 8742. Full diagnostic re-fetch of all
2008 pages showed why: ES `hits.total` DOUBLE-COUNTS an internal duplication —
Q1 served doc `0001193125-08-051485:d10k.htm` (file_date 2008-03-10) TWICE
within the window (Q1 total 6012 = 6011 distinct + 1 dup; sum(quarter totals)
8742 vs 8741 distinct `_id`s; year-window total also 8742, i.e. it includes
the same dup). `kept == sum(quarter totals)` is therefore structurally
unsatisfiable even on a perfect fetch. Amendment: reconciliation is now
per-year identity `kept == raw_hits − dup_hits` (each fetched hit is kept or
counted as a duplicate; any shortfall = silent loss → RED) PLUS per-quarter
pagination completeness `pages == ceil(total/100)` (truncated fetch or
window docroll shift → RED) PLUS empty-`_id` RED. All hit rows are still
collected as documents and deduped by `_id`; the submitted panel is unchanged
in shape. Gate thresholds, fail-closed behavior, and all subsequent gates
(S1–S5) are unchanged.

Panel sha16 to be recorded here after acquisition: **7b03efde21123f91** (full-span
re-acquired pin `work/edgar_10k_panel_full.csv.gz`, 148,311 docs,
2008-01-01..2026-12-31; every per-year RED gate passed. Original 2008-only pin
`c688cc25aee4722b` preserved unchanged. Filled post-acquisition 2026-12-16;
never re-opens the contract). Screen result: **CLOSE** (see
FINDINGS_AGENT01_SCREEN.md).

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
