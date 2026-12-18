# P6 Record — prospective paper runner + append-only scorecard

**Status:** harness complete (2026-11-05); scorecard accruing. Plan §9 P6:
"Frozen daily paper runner and append-only scorecard | At least six months
of mechanical evidence; no live orders; continue longer confirmation
without claiming short-run Sharpe certainty."

**Scope:** `research/paper/run_daily.py` (harness),
`research/paper/scorecard.jsonl` (append-only evidence),
`research/paper/test_run_daily.py` (29 tests). No live orders — the
scorecard records mechanically replayed marks of frozen reference paths.

## Frozen paths (P5 verdict)

Only the two reference paths are tracked — **no candidate strategies**
(all failed promotion gate 2; adding one requires a new registry row
before any scoring):

| path | config | role |
|---|---|---|
| B1 | `RunConfig(strategy="B1", reserve="BIL")` | capped equal-weight monthly banded; strongest simple control (P3) |
| B4 | `RunConfig(strategy="B4", controller=H1Controller("b-cost-band"))` | forecasts + cost-band gate; primary control (P4 arm b) |

## Mechanics

After each US session close, the harness:
1. refreshes the 8-fund panel snapshots via the P1 fetcher (Yahoo v8
   chart; failures recorded, never fabricated),
2. cuts the panel at the **last completed session** — a session is
   completed only after its 16:00 America/New_York close has passed, so
   an in-progress (partial) bar is never scored,
3. replays B1 and B4 whole-history through the corrected runner (pure
   function of panel → full replay IS the incremental update;
   restart-invariant by construction),
4. appends rows for the trailing 3 sessions per path.

## Hash / correction semantics (append-only)

A session's marks depend only on data with `record_id <= session` (causal
runner), so the skip/correction key is a **per-session input hash**:
sha256 over the content of every snapshot record (record_id + data;
fetch metadata `fetched_at`/`response_sha256` excluded so re-fetching
identical data hashes identically) dated ≤ the session, plus DGS3MO
observations ≤ the session.

- **Idempotent:** unchanged upstream → 0 new rows (verified: second
  offline run appended nothing).
- **Growing panel:** appending future sessions never re-keys past rows.
- **Correction:** a genuine revision of a scored session's data (late
  print, FRED restatement) appends a `"correction": true` row; the old
  row is never rewritten or removed.
- Each row records per-symbol whole-snapshot content hashes (audit) and
  a whole-panel `input_hash` (legacy/audit) alongside
  `session_input_hash` (the skip key).

## Seed rows (development-history anchors)

The scorecard opened 2026-11-05 (offline, cached panel through
2026-11-03) with 6 rows — B1/B4 × 2026-10-30/11-02/11-03. Terminal NAVs
match the published P3/P5 records (B1 $321,285.51 vs record $321,286;
B4 $285,329.91 vs record $285,330) — same replay, same marks, confirming
the harness reproduces the development-history paths it extends.
Sessions before T0 = 2026-11-04 are development-history anchors;
**confirmation analysis uses post-T0 sessions only**, and is only
claim-eligible once six calendar months of post-T0 evidence exist — both
rules are enforced in code by `run_daily.confirmation_window` (pre-T0 rows
excluded; `eligible` gated on ≥183 days after T0).

## Disclosed limitations

- **DGS3MO staleness:** the risk-free reference is a manual FRED snapshot
  (last observation 2026-11-02 at P6 start); the loader carries the last
  observed rate forward, so fresh sessions may score with a stale rf
  until the file is refreshed. The harness warns after a 7-day gap.
- **Live-quote latency:** the 16:00 ET guard prevents scoring partial
  bars, but a run shortly after close could still precede provider
  publication of the final print; the per-session hash makes any later
  revision an explicit correction row rather than silent drift.
- **Scheduling:** accrual is operator-invoked (no automated scheduler on
  this machine); a skipped day is recovered by the next run (whole-
  history replay fills any gap; the trailing-3 window is a scoring
  convenience, not a data constraint).

## Confirmation rules (frozen)

- Minimum **six months of mechanical post-T0 evidence** before any
  confirmation claim; **no short-run Sharpe certainty** at any horizon.
- Any deviation (new path, rule change, hash-semantics change) is a new
  registry row / appended record note — never a rewrite.

## Test coverage

`research/paper/test_run_daily.py` (29): content hash stable across
fetch metadata; sensitive to bar/dividend/split revisions; record blob
excludes bookkeeping fields; per-session hash invariant to future
appends; sensitive to past revisions; ET guard basic/none/DST-boundary
cases (EST 21:00 UTC vs EDT 20:00 UTC); idempotent skip; correction-row
semantics (original row intact, exactly one appended correction);
scorecard key reads per-session hash; §10 reconciliation: reference
paths pass, field-coverage roundtrip, tampered NAV / positions /
missing-fill-cost detection, rf-staleness note threshold, in-process
restart replay invariance, duplicate-order guard through the runner
ledger; confirmation window excludes pre-T0 rows, requires ≥183 post-T0
days for eligibility, and is empty without post-T0 sessions.

## Operations log (appended notes, never rewrites)

- **2026-12-15 — DGS3MO rf reference refreshed via FRED.** On-disk
  DGS3MO.csv ended 2026-11-02 (stale since seed, warning disclosed at
  P6 start). Fresh `fredgraph.csv?id=DGS3MO` fetched directly (HTTP 200,
  keyless egress); the 4,963 overlapping dates (2007-01-02..2026-11-02)
  are **value-identical**, so no scored session's DGS3MO component changed
  for pre-2026-11-03 sessions. A 27-row tail (2026-11-03..2026-12-11) was
  **appended, preserving disk history verbatim** (FRED's pre-2007 rows
  deliberately excluded so no earlier session hash shifts). Consequence:
  the 2026-11-03 session genuinely gains a new FRED print, so its
  per-session hash changed and the next offline run appended honest
  `correction: true` rows for B1 and B4 (original rows untouched;
  NAVs unchanged — rf carried identically from 4.21). This is the
  documented late-print correction path, not a refabrication.
  Panel head remains 2026-11-03 — **yahoo v8 chart egress is provider
  blocked (HTTP 403, query1/query2, browser UA; matches DISCOVERY
  §2/§9 record)**, so post-11-03 session accrual stays blocked at the
  provider until egress for the P1 source is restored.
- **2026-12-15 (repair) — DGS3MO refresh corrected.** Review of the initial
  refresh found it silently dropped 212 blank-value holiday rows (the
  on-disk file carries an empty value on non-observation dates; FRED omits
  those dates entirely). The original bytes were restored and only the
  27-row value tail re-appended. Session-input hashes are verified
  **identical** before/after (blank rows never enter the loader's rf
  sequence), so the committed 2026-11-03 correction rows remain valid
  against the final file.
- **2026-12-15 — §10 operational readiness: reconciliation + fail-closed
  scoring (plan §10 "paper-run positions, cash, costs and orders
  reconcile").** DayRecord now records, per session, closing `positions`
  (symbol → shares), `unsettled` proceeds, and cumulative `cost_total` /
  `commission_total` (defaulted fields — reads-only; frozen frontier NAVs
  bit-exact, B1 $321,285.51 / B4 $285,329.91 unchanged). Scorecard rows
  gain the four fields (append-only preserved; skip key unchanged —
  verified offline 0 new rows). `run_daily.reconcile_run` independently
  recomputes the account from the ORDER RECORD under the ledger's exact
  execute()-lazy settlement chronology (sweep only at order sessions,
  dividends pre-fill, sell costs netted at fill) and checks cash/NAV/
  cost/positions identities every session; `main()` **refuses to score on
  failure (exit 2)**. Stale data, missed sessions, restarts and
  duplicate-order recovery were already exercised (rf-staleness note;
  16:00 ET guard + fail-closed panel loader; whole-history replay +
  per-session hash skip; `executed_ids` duplicate guard) and are now
  locked by tests. 182 tests, FREEZE VERIFY GREEN.
- **2026-12-16 — post-T0 accrual UNBLOCKED by the panel refresh.**
  The 2026-12-15 re-fetch extended the panel from 2026-11-03 to
  **2026-12-15** (dividend history restored; see the restatement commit),
  so the 2026-12-15 "accrual stays blocked at the provider" note above no
  longer holds for the cached window. An offline run scored **28 post-T0
  sessions per path (2026-11-04 .. 2026-12-14)**, appending new rows plus
  honest correction rows on the restated panel (original rows intact;
  skip key is the per-session input hash, so a pure dividend restatement
  re-keys only the affected sessions). Terminal marks on the restated
  panel: B1 $311,898.89 / B4 $272,571.93 at 2026-12-14 (path drew down
  from T0 — mechanical replay, not a promotion signal; confirmation
  analysis still needs six months and makes no short-run Sharpe claim).
  Harness fix (with test): `main()` now cuts at the last **scorable**
  session — the 16:00 ET clock AND every symbol's bar published. An
  unpublished tail bar (null open/close, e.g. 2026-12-15 still partial at
  run time) is skipped back to the last fully-published session instead
  of failing the loader closed; a null bar strictly inside the window
  still trips the interrupted-session guard. 185 tests green.
- **2026-12-16 — 2026-12-15 unscorable: upstream full-range bar artifact, not a
  panel defect.** A fresh 8/8-symbol `fetch_panel.py` refresh succeeded with
  cross-checks inside 50 bps, but every symbol reported `null_closes: 1` (the
  2026-12-15 tail) on the **full-range** chart request while a short-range
  request for the same date returns real closes. Runner therefore cut at the
  last scorable session (2026-12-14) and wrote nothing for 12-15 — the
  intended fail-closed behavior; no fabricated marks. Accrual resumes once
  the provider serves a full-range 12-15 close.
