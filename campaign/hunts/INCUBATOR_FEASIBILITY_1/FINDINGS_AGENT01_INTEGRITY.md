# FINDINGS — INCUBATOR Agent 01 integrity audit (report-only, no seal)

Date: 2026-12-16. Audited while the objective was a research-subfolder loop.
Status: `REPORT_ONLY_NOT_A_HUNT`. No DEAD row, no seal, champion unchanged
(sha16 `a8ed233bd0f6fd5d`). This note records that the existing screen result
`work/screen_agent01.json` is NOT valid evidence against the sealed panel, and
why, so no future session inherits a false CLOSE.

## 1. Defects found

1. **Verdict computed on a synthetic panel, before the pin existed.**
   `work/screen_agent01.json` (mtime 2026-12-09T23:41) records
   `panel_meta: {sha16: a4b598f5c793bbc4, rows: 6268, synthetic: true}` and
   `verdict: CLOSE_ALL`. The write-once acquisition pin
   `work/edgar_10k_panel.csv.gz` has mtime 2026-12-10T01:49 and sha16
   `c688cc25aee4722b` (8,740 documents). The screen therefore cannot have read
   the sealed panel, and its CLOSE_ALL is not tied to the sealed artifact.
2. **Promised screen write-up is absent.** `FINDINGS_PRECOMMIT.md` §5 commits
   to `FINDINGS_AGENT01_SCREEN.md` at completion; no such file exists in the
   hunt directory.
3. **The pinned panel is not IS-spanning.** The pin covers
   `2008-01-01..2008-12-31` only (8,740 document rows). `work/acquire_edgar_10k.log`
   shows the multi-year run died at 2022 with
   `URLError(gaierror(-3, 'Temporary failure in name resolution'))`, and no
   resume/partial-pin path exists in the frozen generator (fail-closed by
   design: a crashed run writes nothing).

Consequence: the on-disk CLOSE_ALL verdict is unsupported. It is neither a
valid CLOSE nor a valid ADVANCE. It must not be carried into DEAD_IDEAS.

## 2. Re-acquisition (contract preserved, original pin never overwritten)

- Challenge first re-checked: EDGAR egress restored. `/tmp` scratch pilot with
  a **byte-identical copy** of the frozen generator
  (`sha256 58ded0da…` for both copies).
- **Proxy diagnosis.** The host's `http(s)_proxy` (127.0.0.1:10801) made every
  EDGAR page 6–9 s (52 s cold) and stalled the first pilot in fetch backoff.
  Direct egress (`--noproxy '*'` semantics; proxy env unset) runs 1.3–1.6 s per
  page. The acquisition is an environment change only; generator bytes are
  unchanged.
- **Pilot gate check (2015, direct egress):** `total=7964 raw=7964 dup=1
  kept=7963 pages=82` in 189 s — passes `kept == raw − dup`, `pages ==
  ceil(total/100)`, and no empty `_id`, exactly the sealed RED gates.
- **Full-span run** launched in `/tmp/incub_pilot` (not in `work/`, so the
  2008 pin is untouched): 2008 → `kept 8739 = 8742 − 3` (the index now serves
  3 internal duplicate documents in 2008's Q1, vs 2 at the original pin — an
  index-side duplicate count, tolerated by the sealed identity rule), 2009 →
  `kept 9632 = 9632 − 0`. Remaining years continue at ≈3.5 min/year.

The re-acquired full-span panel will be pinned as a **new** artifact with its
own sha16 and meta, and the screen re-run against that pin. Results, whatever
their sign, get written to `FINDINGS_AGENT01_SCREEN.md` per §5 of the seal.
