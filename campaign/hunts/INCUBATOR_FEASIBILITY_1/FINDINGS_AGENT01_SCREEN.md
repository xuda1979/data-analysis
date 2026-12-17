# FINDINGS — INCUBATOR Agent 01 (SEC EDGAR disclosure-gap) sealed screen

Date: 2026-12-16. Sealed report-only screen of FINDINGS_PRECOMMIT.md
(sealed 2026-12-09, amended 2026-12-10) executed against the **re-acquired,
IS-spanning document panel**. This file fulfils the §5 commitment. Verdict:
**CLOSE** — the SEC EDGAR 10-K "Item 1A" disclosure axis is falsified as a
standalone transform under the sealed gates. Champion unchanged
(sha16 `a8ed233bd0f6fd5d`); no seal is opened, no champion file touched.

## 1. Panel (new write-once pin; original 2008 pin preserved)

- Artifact: `work/edgar_10k_panel_full.csv.gz` + `.sha256.json`
  - `periods 2008-01-01..2026-12-31`, **148,311 document rows**,
    `raw_hits 148344`, `dup_hits 33`, `sha16 7b03efde21123f91`
    (sha256 `7b03efde21123f915519df183adfc6e2e5ebdce7b537dc74e2fc790b52851bb8`),
    `runtime_s 4575`.
  - Acquired by the **byte-identical frozen generator**
    (sha256 `58ded0da…`) with proxy env unset (direct egress, 1.3–1.6 s/page;
    see FINDINGS_AGENT01_INTEGRITY.md §2).
  - Every year passes the sealed RED gates: `pages == ceil(total/100)`
    (all years), `kept == raw_hits − dup_hits` (all years, per-year reconciled
    in the meta `per_year` block), and zero empty `doc_id` (independent
    recheck on the pinned gzip: 148,311 rows, 0 empty).
- The original 2008-only pin `work/edgar_10k_panel.csv.gz`
  (sha16 `c688cc25aee4722b`) is **untouched** and remains on disk; the new
  pin is a distinct artifact under a distinct name.

## 2. Sealed screen result

Run: `.venv/bin/python screen_agent01.py` bound at runtime to the full pin
(`PANEL`, `META`, `OUT` repointed to `edgar_10k_panel_full.*` and
`screen_agent01_full.json`; **screen code bytes unchanged**). Champion
sha16 guard passed (`a8ed233bd0f6fd5d`, 4,806 rows 2008-03-31..2026-08-28).
Panel range 2008-01-03..2026-12-15; submission collapse: 146,045 unique
adsh = 137,011 10-K + 9,034 10-K/A (2,266 non-primary docs collapsed per the
amended rule).

| transform | S1 cov | S2 corr full / OOS | S3 t(IS) / t(OOS) | S4 t(ISx2020) / t(OOSx2020) | S5 SR lo→hi IS / OOS | verdict |
|---|---|---|---|---|---|---|
| T1 timing entropy | 1.000 | −0.0111 / −0.0006 | **+1.07** / −0.04 | +1.07 / −0.88 | +4.114→+4.480 / +4.146→+4.746 | fail (S3, S4) |
| T2 amendment share | 0.694 | −0.0380 / −0.0089 | **−1.79** / −0.18 | −1.79 / +0.32 | +4.496→+3.377 / +4.934→+4.307 | fail (S1, S3, S4) |

Gates per transform: **T1** S1 T, S2 T, S3 **F**, S4 **F**, S5 T · **T2**
S1 **F** (OOS coverage 0.694 < 0.80), S2 T, S3 **F**, S4 **F**, S5 T.
No transform passes all of S1–S5 → no ADVANCE. Both transforms fail the
report-only core gates → **CLOSE** (not CLOSE_ALL).

Reading: the T1 panel (full OOS coverage of 1.000; correlations ≈ 0;
t(IS) +1.07 < 2.0 and OOS sign flips to −0.04) is the cleanest evidence — the
disclosure-timing entropy metric is essentially uncorrelated with the
champion return and gives no significant conditional edge. T2's
sign-reversed trail (corr/IS t negative vs OOS t positive) and S1 coverage
shortfall only reinforce the close. The S5 tercile-spread "pass" is a
same-sign artifact of both branches being large positive SRs (a near-constant
regime, not a discrimination), which is why S3/S4 correctly fail.

## 3. Disposition

- The **invalid** prior `work/screen_agent01.json` (synthetic panel
  `a4b598f5…`, CLOSE_ALL, 2026-12-09T23:41) stays on disk as historical but is
  superseded; it must never be carried forward (see
  FINDINGS_AGENT01_INTEGRITY.md).
- The valid result is `work/screen_agent01_full.json` (sha16 of panel
  `7b03efde21123f91`, verdict CLOSE).
- Recorded in `campaign/results/DEAD_IDEAS.csv` as a CLOSED axis.
- No DEAD seal row / no champion edit: the report-only screen closes the axis
  under campaign law #147/#148 without opening the contract.
