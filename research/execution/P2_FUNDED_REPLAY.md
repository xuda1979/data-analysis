# P2 Record — Funded replay (ledger, costs, settlement, causal timing)

**Status:** complete (accounting/logic evidence; synthetic fixtures labelled).

**Scope:** plan §9 P2 — "New `research/execution/` ledger and cost modules…
Independent cash/share/NAV replay; commission arithmetic, partial fills,
settlement transitions and causal timing tests." Also closes the plan §9
"Required implementation tests" items for costs, timing, settlement and
corporate actions at the ledger level; portfolio-level evaluation contracts
live in `research/baselines/P3_BASELINES.md` / `test_baselines.py`.

**Artifacts:**
- `research/execution/ledger.py` — `Ledger` (positions, settled cash,
  unsettled receivables, fills, cost/commission/turnover tallies),
  `Order`/`Fill`/`Position` dataclasses, `commission`, `price_impact_cost`,
  `settlement_days`, `LedgerError`.
- `research/execution/test_ledger.py` — 43 tests (below).
- Wired into the funded runner: `research/baselines/runner.py` constructs a
  `Ledger` per path and calls `assert_invariants` every session
  (research/baselines/runner.py:263,308,385).

## Enforced invariants (fail-closed, plan §6)

Checked at every mutation; `assert_invariants` re-checks at each close:

- `shares >= 0` for every position (long-only, no borrows).
- `cash >= 0` at all times (buys reserve fees; resized or rejected, never
  overdrawn).
- risky market value `<= NAV` (gross exposure ≤ 1x; a hostile ×2.5 mark keeps
  the invariant true by construction — the check is on the sizing path).
- every fill decreases cash by `(notional + costs)` exactly once; costs are
  never double-counted.

**Clocks (plan §6.1):** decide after close of session t; sells fill at t+1
open, buys at the first session at/after the sells' settlement; the OLD
portfolio owns the overnight move; new shares earn only after fill.
`Order.__post_init__` raises if `fill_session <= decision_session`.

**Turnover (plan §6.4):** `g = Σ|filled·ref_price| / pretrade_NAV` (cash
bookkeeping moves excluded); `τ = g/2`; establishment from cash is `g=1,
τ=0.5`; a full 100%→100% rotation is `g=2, τ=1`.

## Test evidence (41 passing in `test_ledger.py`)

- **Commission arithmetic** (§6.2 IBKR Pro schedules): zero order; fixed
  minimum ($1); fixed above minimum; 1% cap; tiered minimum ($0.35);
  plan-illustrative 5@100=20bp / 50@100=2bp.
- **Impact model**: requires volume (raises on ADV=0); zero for zero shares;
  monotone in √participation; terms dimensionless and additive.
- **Settlement regimes** (§3.1 R8): T+3 (<1995-06-07), T+2 (…2024-05-27),
  T+1 (from 2024-05-28); sell proceeds not spendable until settled;
  settlement arrives and becomes spendable.
- **Funding**: buy cannot overdraw (resized/rejected); tiny buy rejected, not
  rounded into debt; shares never negative (no shorting); 1x exposure cap.
- **Timing/causality**: order cannot fill same session as decision; cannot
  fill before decision; new shares do not earn the preceding overnight move.
- **Partial fills**: participation cap 0.1% (and 10%) of trailing-20-session
  ADV; partial-fill boundary; residual abandoned (never silently filled).
- **Hand-computed portfolios**: buy-and-hold drift causes no trades; full
  rotation pays both legs (entry, exit, re-entry); no cost double-counting;
  two-asset NAV matches component sums.
- **Corporate actions**: split changes shares without a profit (NAV unchanged,
  no trade); missing dividend / delisted security cannot create a false pass
  (no fabricated credit; valuation gap disclosed, shares retained).
- **Turnover definitions**: establishment τ≈0.5 on a ~100k/100k build.
- **Operations (§9)**: successive partial fills accumulate shares with each
  leg's commission/friction charged exactly once (no double count); falling
  ADV shrinks the participation-cap fill size; cost math uses the
  decision-time reference price, never the fill price (a 50%-away stale
  quote changes neither commission nor dimensionless friction); a
  resubmitted broker order id is rejected BEFORE any mutation (no double
  fill/cost, id-less legacy orders never deduplicated, distinct ids fill
  independently); a Friday T+1 sell's receivable becomes spendable only when
  the next session's `execute()` pulls it (weekend gap).
- **Shared parent impact (§6.3)**: the participation cap is aggregated per
  (symbol, session, side) — slicing a parent order into children across
  sleeves cannot each take the full cap (two 60-share children under a
  100-share cap fill 60 + 40); the cap is per-day (an identical child on a
  different session gets full volume again); verified bit-exact no-op on all
  live paths (B1 NAV path unchanged, partial-fill counts identical).

## Portfolio-level coverage (cross-linked, not duplicated here)

The runner (P3) adds: every fill at its own session's open; no buy before
decision; rotation buy fills at the settlement session; beyond-window orders
expire unfilled with a warning; buys dropped when no fill session remains;
ex-date sell receives / buy-at-ex-date-open does not; in-process replay
invariance; and (added with this record) unavailable-source and
structural-data-hole fail-closed panel loading. See
`research/baselines/test_baselines.py`.

## Caveats (disclosed limitations, not defects)

- Dividend **pay-lag is not modeled**: shares×amount credited as settled cash
  on the ex-date (panel.py docstring); conservative for a cash account is
  arguable but the timing is disclosed.
- **Delisting** is represented as a retained, unmarked position (valuation
  gap per plan §3.4), not a forced liquidation — no fabricated exit price.
- **§6.4 per-record provenance is carried at the session level, not per
  record.** The order/fill `to_record()` serializers reserve `raw_price_source`,
  `strategy_version` and `source_hashes` as honest `None` (locked by
  `test_order_and_fill_records_carry_required_linkage_fields`); the real
  upstream provenance lives on each P6 scorecard row — `snapshot_hashes`
  (per-symbol content hash), `input_hash` (whole-panel) and
  `session_input_hash` (the causal skip/correction key) — locked by
  `test_committed_scorecard_supersession_and_no_leverage`. Every fill belongs
  to a session whose row pins the exact frozen inputs, so a per-record copy of
  the same hash adds no information and is only left `None` to avoid
  fabricating a distinction the frozen runner does not make.
- Synthetic fixtures here are accounting/logic tests only; they are never
  admissible evidence for investment returns or market liquidity (plan §9).
