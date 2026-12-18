"""P6 harness tests: content hashing (fetch-metadata stability), per-session
input hashing (causality), ET close-completion guard, idempotent skip, and
correction-row semantics of the append-only scorecard.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time, timezone
from pathlib import Path

import pytest

from research.paper import run_daily as rd


# ---------------- fixtures ------------------------------------------------------

def _snap(records, symbol="TEST"):
    """Minimal snapshot dict shaped like a P1 panel file."""
    return {
        "symbol": symbol, "source": "yahoo-chart",
        "fetched_at": "2026-11-04T04:24:48+00:00",
        "window": ["2000-01-01", "2026-11-03"],
        "bars": [{"record_id": r, "data": d} for r, d in records],
        "dividends": [], "splits": [],
    }


def _bar(rid, close=100.0):
    return (rid, {"open": close, "close": close, "volume": 1e6})


BARS = [_bar("2026-10-29"), _bar("2026-10-30"), _bar("2026-10-31")]


# ---------------- content hashing ----------------------------------------------

def test_content_hash_ignores_fetch_metadata():
    """Re-fetching identical market data (new fetched_at/window) must not
    change the content hash — the idempotency requirement."""
    a = _snap(BARS)
    b = _snap(BARS)
    b["fetched_at"] = "2026-11-05T23:00:00+00:00"
    b["window"] = ["2000-01-01", "2026-11-04"]
    assert rd.content_hash(a) == rd.content_hash(b)


def test_content_hash_changes_on_data_revision():
    a = _snap(BARS)
    revised = list(BARS)
    revised[-1] = _bar("2026-10-31", close=101.0)
    assert rd.content_hash(a) != rd.content_hash(_snap(revised))


def test_content_hash_covers_dividends_and_splits():
    a = _snap(BARS)
    b = _snap(BARS)
    b["dividends"] = [{"record_id": "2026-10-30",
                       "data": {"amount": 0.25}}]
    assert rd.content_hash(a) != rd.content_hash(b)
    c = _snap(BARS)
    c["splits"] = [{"record_id": "2026-10-30",
                    "data": {"numerator": 2.0, "denominator": 1.0}}]
    assert rd.content_hash(a) != rd.content_hash(c)


def test_record_blob_excludes_non_data_fields():
    """A record carrying fetch bookkeeping (response_sha256, available_at)
    must hash identically to one without, when record_id and data match."""
    r1 = {"record_id": "2026-10-30", "data": {"close": 1.0},
          "response_sha256": "aaa", "fetched_at": "2026-11-04"}
    r2 = {"record_id": "2026-10-30", "data": {"close": 1.0},
          "response_sha256": "bbb", "fetched_at": "2026-11-05"}
    assert rd._record_blob(r1) == rd._record_blob(r2)


def test_record_blob_ignores_adjclose_backadjustment():
    """2026-12-17 incident: Yahoo re-back-adjusts `adjclose` on EVERY historical
    bar each time a new dividend is appended (BIL/IEF/TIP/TLT monthly), so the
    old full-data blob re-keyed a scored past session on every dividend event
    with an UNCHANGED NAV — spurious correction rows. The per-session skip key
    must ignore `adjclose` (a derived transform the panel loader never reads)
    while still catching a genuine close/open/volume revision."""
    base = {"record_id": "2026-10-30",
            "data": {"open": 90.0, "close": 91.0, "volume": 1e6,
                     "adjclose": 89.5}}
    # new dividend -> Yahoo back-adjusts adjclose on this old bar: SAME skip key
    readjusted = {"record_id": "2026-10-30",
                  "data": {"open": 90.0, "close": 91.0, "volume": 1e6,
                           "adjclose": 88.1}}
    assert rd._record_blob(base) == rd._record_blob(readjusted)
    # a genuine analytic revision (close moved) MUST change the key
    revised = {"record_id": "2026-10-30",
               "data": {"open": 90.0, "close": 92.0, "volume": 1e6,
                        "adjclose": 89.5}}
    assert rd._record_blob(base) != rd._record_blob(revised)


# ---------------- per-session input hashing (causality) -------------------------

def test_session_input_hash_invariant_to_future_data(tmp_path, monkeypatch):
    """Appending a FUTURE record (or re-fetching with a later window) must
    not change a past session's input hash — that is what keeps older rows
    skip-stable while the panel grows."""
    monkeypatch.setattr(rd, "PANEL_DIR", tmp_path)
    monkeypatch.setattr(rd, "UNIVERSE", ["TEST"])
    records = {"TEST": rd._sorted_records(_snap(BARS))}
    monkeypatch.setattr(rd, "_rf_rows", lambda: [("2026-10-30", "x\n")])
    h1 = rd.session_input_hashes(["2026-10-30"], records, rd._rf_rows())

    grown = list(BARS) + [_bar("2026-11-02", close=99.0)]
    records2 = {"TEST": rd._sorted_records(_snap(grown))}
    h2 = rd.session_input_hashes(["2026-10-30"], records2, rd._rf_rows())
    assert h1["2026-10-30"] == h2["2026-10-30"]
    # and the new session's hash differs (it includes the new record)
    h3 = rd.session_input_hashes(["2026-11-02"], records2, rd._rf_rows())
    assert h3["2026-11-02"] != h1["2026-10-30"]


def test_session_input_hash_changes_on_past_revision(monkeypatch):
    """A revision of a scored session's own data must change that session's
    hash — the correction-row trigger."""
    monkeypatch.setattr(rd, "UNIVERSE", ["TEST"])
    records = {"TEST": rd._sorted_records(_snap(BARS))}
    revised = list(BARS)
    revised[1] = _bar("2026-10-30", close=77.0)
    records2 = {"TEST": rd._sorted_records(_snap(revised))}
    rf = []
    h1 = rd.session_input_hashes(["2026-10-30"], records, rf)
    h2 = rd.session_input_hashes(["2026-10-30"], records2, rf)
    assert h1["2026-10-30"] != h2["2026-10-30"]


def test_session_input_hash_rolling_matches_naive(monkeypatch):
    """2026-12-16 incident: the rolling accumulator rewrite of
    session_input_hashes MUST be digest-identical to the naive per-session
    scan for the same sessions (the scorecard skip/correction key may never
    drift under an implementation change)."""
    monkeypatch.setattr(rd, "UNIVERSE", ["TEST"])
    records = {"TEST": rd._sorted_records(_snap(BARS))}

    def naive(sessions, records, rf_rows):
        out = {}
        for s in sessions:
            parts = {}
            for sym in rd.UNIVERSE:
                h = hashlib.sha256()
                for rid, blob in records[sym]:
                    if rid > s:
                        break
                    h.update(blob.encode())
                parts[sym] = h.hexdigest()
            h = hashlib.sha256()
            for rid, blob in rf_rows:
                if rid > s:
                    break
                h.update(blob.encode())
            parts["DGS3MO"] = h.hexdigest()
            blob = json.dumps(parts, sort_keys=True).encode()
            out[s] = hashlib.sha256(blob).hexdigest()
        return out

    sessions = ["2026-10-30", "2026-10-31", "2026-10-29"]
    rf = [("2026-10-29", "a\n"), ("2026-10-31", "b\n")]
    assert rd.session_input_hashes(sessions, records, rf) == \
        naive(sessions, records, rf)


def test_score_window_rekeys_history_and_keeps_tail(monkeypatch):
    """2026-12-16 incident: main() must NOT rely on the trailing-3 hash only.
    When sessions have been scored before, the (re)key window starts at the
    earliest already-scored session, so a deep history restatement re-keys
    it and appends a correction row instead of silently keeping stale NAVs.
    The three most recent sessions are always included."""
    monkeypatch.setattr(rd, "SCORECARD", Path("nonexistent"))
    sessions = ["2026-10-30", "2026-11-02", "2026-11-03", "2026-11-04",
                "2026-11-05", "2026-11-06"]
    # earliest scored = 2026-11-02 (a deep change at/before it re-keys) +
    # tail 11-04..11-06
    existing = {("B1", "2026-11-02"): "h1", ("B1", "2026-11-03"): "h2"}
    w = rd._score_window(sessions, existing, last="2026-11-06")
    assert w == ["2026-11-02", "2026-11-03", "2026-11-04",
                 "2026-11-05", "2026-11-06"]
    # nothing scored yet: last three sessions (+ last) only
    w0 = rd._score_window(sessions, {}, last="2026-11-06")
    assert w0 == ["2026-11-04", "2026-11-05", "2026-11-06"]


# ---------------- ET close-completion guard --------------------------------------

def test_last_completed_session_basic():
    sessions = ["2026-11-02", "2026-11-03", "2026-11-04"]
    # 2026-11-04 15:00 ET: session 11-04 still open -> last completed 11-03
    now = datetime(2026, 11, 4, 20, 0, tzinfo=timezone.utc)  # 15:00 ET
    assert rd.last_completed_session(sessions, now) == "2026-11-03"
    # 2026-11-04 21:00 UTC = 16:00 ET: close reached
    now = datetime(2026, 11, 4, 21, 0, tzinfo=timezone.utc)
    assert rd.last_completed_session(sessions, now) == "2026-11-04"


def test_last_completed_session_none_before_any_close():
    now = datetime(2026, 11, 2, 15, 0, tzinfo=timezone.utc)  # 10:00 ET
    assert rd.last_completed_session(["2026-11-02"], now) is None


def test_last_completed_session_dst_boundary():
    """US close is 16:00 America/New_York year-round; the guard must track
    the DST offset (16:00 EST = 21:00 UTC; 16:00 EDT = 20:00 UTC)."""
    # January (EST): 2027-01-04 21:00 UTC == 16:00 EST exactly
    now = datetime(2027, 1, 4, 21, 0, tzinfo=timezone.utc)
    assert rd.last_completed_session(["2027-01-04"], now) == "2027-01-04"
    # July (EDT): 2027-07-01 20:00 UTC == 16:00 EDT exactly
    now = datetime(2027, 7, 1, 20, 0, tzinfo=timezone.utc)
    assert rd.last_completed_session(["2027-07-01"], now) == "2027-07-01"
    # July: 19:59 UTC is still 15:59 EDT -> not completed
    now = datetime(2027, 7, 1, 19, 59, tzinfo=timezone.utc)
    assert rd.last_completed_session(["2027-07-01"], now) is None


def test_last_scorable_session_skips_unpublished_tail_bar():
    """A session past the 16:00 ET close but still carrying a provider-partial
    tail bar (null open/close) is not yet scorable; skip back to the last
    fully-published session rather than failing the loader closed. A null bar
    strictly inside the window is NOT tolerated here (the loader guard owns
    that)."""
    syms = rd.UNIVERSE
    sessions = ["2026-11-03", "2026-11-04", "2026-11-05"]

    def _bars(partial):
        return {s: {"open": 1.0, "close": 1.0} for s in sessions if s not in partial}
    # every symbol complete except 11-05 (the in-progress tail)
    bar_map = {sym: _bars({"2026-11-05"}) for sym in syms}
    now = datetime(2026, 11, 6, 2, 0, tzinfo=timezone.utc)  # past 11-05 close
    assert rd.last_completed_session(sessions, now) == "2026-11-05"
    assert rd.last_scorable_session(sessions, bar_map, now) == "2026-11-04"
    # once the tail prints for every symbol, the tail itself is scorable
    full = {sym: _bars(set()) for sym in syms}
    assert rd.last_scorable_session(sessions, full, now) == "2026-11-05"
    # a null bar for one symbol alone still disqualifies that session
    one_null = {sym: _bars(set()) for sym in syms}
    one_null["SPY"] = _bars({"2026-11-05"})
    assert rd.last_scorable_session(sessions, one_null, now) == "2026-11-04"


# ---------------- scorecard semantics ---------------------------------------------

def test_append_idempotent_skip_and_correction(tmp_path, monkeypatch):
    """Second append with identical per-session hashes -> skip; with a
    changed hash -> exactly one appended correction row; old row intact."""
    monkeypatch.setattr(rd, "SCORECARD", tmp_path / "scorecard.jsonl")

    class D:
        def __init__(self, nav):
            self.session = "2026-11-03"
            self.nav = nav
            self.tau = 0.0
            self.gross_exposure = 1.0
            self.rf_daily = 0.0001
            self.settled_cash = 0.0
            self.unsettled = 0.0
            self.positions = {}
            self.cost_total = 0.0
            self.commission_total = 0.0

    days = {"2026-11-03": D(100.0)}
    sess_hashes = {"2026-11-03": "hash-v1"}
    snaps = {"TEST": "s1", "DGS3MO": "r1"}
    existing = {}
    with rd.SCORECARD.open("a") as fh:
        n1 = rd.append_scorecard_rows(fh, None, "B1", days, ["2026-11-03"],
                                      sess_hashes, existing, snaps, "ih")
    assert n1 == 1
    rows = [json.loads(l) for l in rd.SCORECARD.read_text().splitlines()]
    assert rows[0]["correction"] is False

    existing = rd._existing_sessions()
    with rd.SCORECARD.open("a") as fh:
        n2 = rd.append_scorecard_rows(fh, None, "B1", days, ["2026-11-03"],
                                      sess_hashes, existing, snaps, "ih")
    assert n2 == 0  # identical upstream -> skip

    sess_hashes2 = {"2026-11-03": "hash-v2"}  # upstream revision
    existing = rd._existing_sessions()
    with rd.SCORECARD.open("a") as fh:
        n3 = rd.append_scorecard_rows(fh, None, "B1", days, ["2026-11-03"],
                                      sess_hashes2, existing, snaps, "ih")
    assert n3 == 1
    rows = [json.loads(l) for l in rd.SCORECARD.read_text().splitlines()]
    assert len(rows) == 2
    assert rows[0]["session_input_hash"] == "hash-v1"   # original intact
    assert rows[1]["correction"] is True
    assert rows[1]["session_input_hash"] == "hash-v2"


def test_existing_sessions_reads_both_key_styles():
    """Rows carry both input_hash (legacy whole-panel) and
    session_input_hash; the skip key is the per-session one."""
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl",
                                     delete=False) as fh:
        fh.write(json.dumps({"path": "B1", "session": "s1",
                             "input_hash": "whole",
                             "session_input_hash": "per"}) + "\n")
        name = fh.name
    orig = rd.SCORECARD
    rd.SCORECARD = Path(name)
    try:
        assert rd._existing_sessions() == {("B1", "s1"): "per"}
    finally:
        rd.SCORECARD = orig
        Path(name).unlink()


# ---------------- confirmation window (post-T0 separation) ---------------------

def test_confirmation_window_excludes_pre_t0_rows():
    """Data-exposure registry §3: confirmation analysis uses post-T0
    sessions only. Pre-T0 rows are development-history anchors and must
    never enter the confirmation window."""
    rows = [{"path": "B1", "session": "2026-10-30"},
            {"path": "B1", "session": "2026-11-03"},   # pre-T0
            {"path": "B1", "session": "2026-11-04"},   # T0 itself: excluded
            {"path": "B1", "session": "2026-11-05"},
            {"path": "B4", "session": "2026-11-05"},
            {"path": "B4", "session": "2026-12-15"}]
    w = rd.confirmation_window(rows)
    assert w["t0"] == "2026-11-04"
    assert w["first"] == "2026-11-05"    # strictly after T0
    assert w["last"] == "2026-12-15"
    assert w["sessions"] == 2            # 2026-11-05, 2026-12-15
    assert w["eligible"] is False        # 41 days < 183


def test_confirmation_window_eligibility_needs_six_months():
    """Plan §9 P6: six calendar months of mechanical post-T0 evidence is the
    minimum before any confirmation claim. Exactly 183 days is eligible;
    182 is not."""
    def rows_through(last):
        return [{"path": "B1", "session": "2026-11-05"},
                {"path": "B1", "session": last}]
    assert rd.confirmation_window(rows_through("2027-05-05"))["eligible"] is False  # 182d
    assert rd.confirmation_window(rows_through("2027-05-06"))["eligible"] is True   # 183d
    assert rd.confirmation_window(rows_through("2027-05-06"))["span_days"] == 183


def test_confirmation_window_empty_when_no_post_t0():
    w = rd.confirmation_window([{"path": "B1", "session": "2026-11-03"}])
    assert w["sessions"] == 0
    assert w["first"] is None and w["last"] is None
    assert w["eligible"] is False


# ---------------- §10 operational readiness: reconciliation --------------------

def _run_path(panel, name):
    """Full replay of a frozen path with its new reconciliation fields."""
    from research.baselines.panel import load_panel
    from research.baselines.runner import DEFAULT_CONFIGS, RunConfig, run_strategy
    from research.controllers.h1_hold import H1Controller
    cfg = {"B1": DEFAULT_CONFIGS["B1"],
           "B4": RunConfig(strategy="B4",
                           controller=H1Controller("b-cost-band"))}[name]
    return run_strategy(panel, cfg)


@pytest.fixture(scope="module")
def recon_panel():
    from research.baselines.panel import load_panel
    return load_panel()


def test_reconcile_pass_reference_paths(recon_panel):
    """The two frozen reference paths reconcile against their own order
    record for every session: cash, NAV, positions, and per-session cost
    deltas (plan §10: positions, cash, costs and orders reconcile)."""
    for name in ("B1", "B4"):
        r = _run_path(recon_panel, name)
        ok, errs = rd.reconcile_run(recon_panel, r["days"], r["ledger"])
        assert ok, f"{name}: {errs[:3]}"


def test_reconcile_field_coverage_roundtrip(recon_panel):
    """Every newly recorded field is populated on a real path (no defaults
    silently left at zero that the reconciliation would accept)."""
    r = _run_path(recon_panel, "B1")
    days = r["days"]
    assert any(d.positions for d in days)              # positions recorded
    # the seeded B1 was all-cash for the first months; position-free early
    # days must still record settled==nav (cash bucket only, no fabrications)
    assert all(d.settled_cash > 0 for d in days)
    # monotone cost/commission accumulators (appended audits)
    costs = [d.cost_total for d in days]
    assert costs == sorted(costs)
    # B1 rebalances rarely (31 fills in 4850 sessions), so exactly one big
    # cost step per traded session > 0 at the end; the last record carries
    # the full ledger totals (terminal reconciliation is exact).
    assert days[-1].cost_total == pytest.approx(r["ledger"].cost_total)
    assert days[-1].commission_total == pytest.approx(r["ledger"].commission_total)
    assert sum(1 for a, b in zip(costs, costs[1:]) if b > a) > 0  # traded


def test_reconcile_detects_tampered_nav(recon_panel):
    """A corrupted recorded NAV is caught — the reconciliation is not
    vacuous (it must peel at least one of the recorded invariants)."""
    from dataclasses import replace
    r = _run_path(recon_panel, "B1")
    d0 = r["days"][100]
    tampered = [replace(d, nav=d.nav * 1.05) if d.session == d0.session
                else d for d in r["days"]]
    ok, errs = rd.reconcile_run(recon_panel, tampered, r["ledger"])
    assert not ok
    assert any("NAV" in e and d0.session in e for e in errs)


def test_reconcile_detects_tampered_positions(recon_panel):
    r = _run_path(recon_panel, "B1")
    d0 = r["days"][2000]
    tampered = []
    for d in r["days"]:
        if d.session == d0.session:
            dd = dict(d.__dict__)
            dd["positions"] = dict(dd["positions"])
            dd["positions"]["SPY"] = dd["positions"].get("SPY", 0) + 10.0
            from dataclasses import replace
            tampered.append(replace(d, positions=dd["positions"]))
        else:
            tampered.append(d)
    ok, errs = rd.reconcile_run(recon_panel, tampered, r["ledger"])
    assert not ok
    assert any("positions" in e and d0.session in e for e in errs)


def test_reconcile_detects_missing_fill_cost(recon_panel):
    """Drop a filled order's cost from the record (as if the order record
    lost a line): the session's cost delta stops matching the ledger."""
    from dataclasses import replace
    r = _run_path(recon_panel, "B4")   # B4 trades often, high turnover
    days = r["days"]
    # find a session with nonzero cost
    t = next(t for t in range(1, len(days))
             if days[t].cost_total > days[t - 1].cost_total)
    dprev, dcur = days[t - 1], days[t]
    tampered = []
    for d in r["days"]:
        if d.session == dcur.session:
            # backdate the accumulated cost to just before this session
            tampered.append(replace(d, cost_total=dprev.cost_total,
                                    commission_total=dprev.commission_total))
        else:
            tampered.append(d)
    ok, errs = rd.reconcile_run(recon_panel, tampered, r["ledger"])
    assert not ok
    assert any("cost delta" in e for e in errs)


def test_rf_staleness_note_threshold(recon_panel):
    """§5 stale data: the harness must warn once the risk-free reference
    falls behind by more than RF_STALE_DAYS."""
    last = recon_panel.sessions[-1]
    note = rd._rf_staleness_note(last)
    # panel ends 2026-11-03; DGS3MO snapshots cover it (post-refresh), so a
    # fresh reference must NOT warn.
    assert note == ""
    # a deliberately stale reference warns, naming the gap
    assert "WARNING" in rd._rf_staleness_note("2030-01-15")


def test_restart_replay_in_process(recon_panel):
    """§10 restarts: a full-history replay restarted in-process reproduces
    the same per-session marks (the paper runner's restart-invariance
    property, exercised here on the actual frozen path)."""
    r1 = _run_path(recon_panel, "B1")
    r2 = _run_path(recon_panel, "B1")   # replay the same panel from scratch
    d1, d2 = r1["days"], r2["days"]
    assert len(d1) == len(d2)
    assert all(a.session == b.session and a.nav == b.nav and
               a.cost_total == b.cost_total for a, b in zip(d1, d2))


def test_duplicate_order_recovery_through_runner_ledger(recon_panel):
    """§10 duplicate-order recovery exercised end-to-end: a runner-produced
    ledger's order record rejects a resubmitted broker order id BEFORE any
    mutation (no double fill, no double cash movement, no ledger drift).

    Runner orders are id-less (order_id=None — the fake hasn't produced
    broker ids yet), so the same guard is exercised by first registering a
    real id on a runner-style order, then resubmitting that id.
    """
    from research.execution.ledger import LedgerError
    r = _run_path(recon_panel, "B4")
    led = r["ledger"]
    assert led.fills
    # a runner-produced buy fill (shares > 0) as the order template
    f0 = next(f for f in led.fills if f.shares_filled > 0 and f.order.side == "buy")
    template = f0.order
    oid = 900_000 + template.session.toordinal()
    first = type(template)(
        symbol=template.symbol, side=template.side, shares=template.shares,
        ref_price=template.ref_price, session=template.session,
        origin=f"{template.origin}-ops", decision_session=template.decision_session,
        order_id=oid)
    f1 = led.execute(first, fill_price=f0.fill_price, adv_dollars=1e8,
                     daily_vol=0.01, half_spread=0.0002, extra_slippage=0.0002)
    # the id is registered BEFORE any mutation (executed_ids guard); the fill
    # itself may reject on cash (the runner ledger sits in its final state),
    # which is irrelevant to the dedup contract under test.
    assert oid in led.executed_ids
    cash_before, shares_before = led.settled_cash, \
        led.positions[template.symbol].shares
    fills_before, cost_before = len(led.fills), led.cost_total
    duplicate = type(template)(
        symbol=template.symbol, side=template.side, shares=template.shares,
        ref_price=template.ref_price, session=template.session,
        origin=f"{template.origin}-dup", decision_session=template.decision_session,
        order_id=oid)
    with pytest.raises(LedgerError, match="duplicate order id"):
        led.execute(duplicate, fill_price=f0.fill_price, adv_dollars=1e8,
                    daily_vol=0.01, half_spread=0.0002, extra_slippage=0.0002)
    # nothing mutated
    assert led.settled_cash == pytest.approx(cash_before)
    assert led.positions[template.symbol].shares == pytest.approx(shares_before)
    assert len(led.fills) == fills_before
    assert led.cost_total == pytest.approx(cost_before)


def test_committed_scorecard_supersession_and_no_leverage():
    """Gate-1 integrity + gate-5 ops on the *committed* scorecard artifact.

    The append-only scorecard legitimately repeats (path, session) rows for
    honest corrections (a restated panel re-keys affected sessions). This
    lock asserts the artifact's own invariants without pinning row counts
    (so prospective accrual is unblocked):

      * every supersession chain is ordered — the first row per
        (path, session) by scored_at is a base row (correction is False) and
        every later row is a correction (correction is True), so no session
        is silently double-counted;
      * no-leverage (plan §6 / gate-1): gross_exposure <= 1.0 on every row;
      * §6.4 required-artifact coverage: every row carries the daily
        positions/NAV, settled/unsettled cash ledger, cost attribution and
        source-hash fields the plan names, so a schema drop cannot silently
        erase a required artifact.
    """
    path = rd.SCORECARD
    if not path.exists():
        pytest.skip("no committed scorecard yet")
    rows = [json.loads(line) for line in path.read_text().splitlines() if line]
    assert rows, "scorecard present but empty"

    # §6.4 required per-session artifacts (daily positions/NAV; settled +
    # unsettled cash ledger; cost attribution; source hashes; strategy/path id).
    # Scope to rows scored at/after the 2026-12-16 §10 operational-readiness
    # upgrade (positions/unsettled/cost_total/commission_total were added then);
    # append-only history keeps the older schema, so pre-upgrade rows are
    # exempt from the *added* fields but still checked for the universal ones.
    universal = {
        "session", "path", "nav", "settled_cash", "tau",
        "gross_exposure", "snapshot_hashes", "session_input_hash", "input_hash",
    }
    added_2026_12_16 = {"positions", "unsettled", "cost_total", "commission_total"}
    for r in rows:
        missing = universal - set(r)
        assert not missing, \
            f"{r.get('path')} {r.get('session')}: missing artifact fields {missing}"
        if r["scored_at"][:10] >= "2026-12-16":
            missing = added_2026_12_16 - set(r)
            assert not missing, \
                f"{r.get('path')} {r.get('session')} (post-upgrade): missing {missing}"

    chains: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        chains.setdefault((r["path"], r["session"]), []).append(r)

    for key, chain in chains.items():
        chain = sorted(chain, key=lambda r: r["scored_at"])
        assert chain[0]["correction"] is False, f"{key}: first row not a base row"
        for later in chain[1:]:
            assert later["correction"] is True, f"{key}: later row not a correction"

    for r in rows:
        assert r["gross_exposure"] <= 1.0 + 1e-9, \
            f"{r['path']} {r['session']}: gross_exposure {r['gross_exposure']} > 1.0"


# ---------------- §9 P6: paper runner places NO live orders ----------------

def test_paper_runner_has_no_live_order_path():
    """Plan §9 P6: 'Frozen daily paper runner and append-only scorecard ...
    no live orders.' The runner is a pure replay+scoring harness: it may read
    the panel, replay the frozen strategies, and append a scorecard row, but it
    must never reach a broker/order-submission API. Pin that by AST-scanning
    run_daily.py for any broker/exchange import or order-placement call so a
    future 'just wire it to Alpaca' change is caught before it can trade."""
    import ast
    from pathlib import Path as _P

    src = (_P(rd.__file__)).read_text()
    tree = ast.parse(src)
    banned_modules = ("alpaca", "ib_insync", "ibapi", "ccxt", "broker",
                      "binance", "robinhood", "tda", "schwab", "oandapy")
    offenders = []
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        for n in names:
            root = n.split(".")[0]
            if any(b in root for b in banned_modules):
                offenders.append(f"imports {n}")
    assert not offenders, \
        "paper runner gained a broker/order dependency:\n" + "\n".join(offenders)

    # and no obvious order-submission call sites in the source text
    for bad in ("submit_order", "place_order", "create_order", "post_order"):
        assert bad not in src, f"paper runner references {bad!r}"
    # the no-live-orders contract stays stated in the module docstring
    assert "No live orders" in src


def test_reconcile_detects_tampered_cash(recon_panel):
    """§9 P2 requires an INDEPENDENT cash/share/NAV replay — not trusting the
    ledger's own arithmetic. The cash identity (recorded settled_cash == cash
    independently derived from the order record) is the core of that claim, yet
    only NAV/positions/cost tampering was tested. Move cash by a dollar on one
    session (as a silent cash-accounting bug would): reconciliation must fail on
    the cash identity specifically."""
    from dataclasses import replace
    r = _run_path(recon_panel, "B1")
    d0 = r["days"][1500]
    tampered = []
    for d in r["days"]:
        if d.session == d0.session:
            tampered.append(replace(d, settled_cash=d.settled_cash + 1.0))
        else:
            tampered.append(d)
    ok, errs = rd.reconcile_run(recon_panel, tampered, r["ledger"])
    assert not ok, "a $1 cash drift slipped through the independent replay"
    assert any(d0.session in e and "cash" in e.lower() for e in errs), errs


# ---------------- §9 P6 record: prose claims anchored to code + artifact ----

def test_p6_record_claims_match_code_and_committed_scorecard():
    """§9 P6 'Confirm prospectively' record (P6_PAPER_RUNNER.md) was the one
    P-stage record no test named, so its prose claims could drift. Pin the
    enforced subset: the record still states the append-only/correction
    semantics, no-live-orders, and the six-month minimum; the committed
    scorecard carries the three provenance hashes; and append_scorecard_rows
    emits a `correction` flag (not a silent rewrite)."""
    doc = (Path(__file__).resolve().parents[2]
           / "research/paper/P6_PAPER_RUNNER.md").read_text()
    for must in ("append-only", "no live orders", "six months",
                 "correction", "session_input_hash",
                 "per-symbol whole-snapshot content hashes"):
        assert must in doc, f"P6 record dropped claim {must!r}"

    # committed artifact carries the three provenance fields the record names
    first = json.loads(rd.SCORECARD.read_text().splitlines()[0])
    for k in ("snapshot_hashes", "input_hash", "session_input_hash"):
        assert k in first, f"committed scorecard row lost provenance field {k!r}"
    # append_scorecard_rows must set a correction flag (source-level pin, since
    # building a full replay is expensive; the flag is what prevents a silent
    # rewrite of a scored session)
    import inspect
    src = inspect.getsource(rd.append_scorecard_rows)
    assert '"correction"' in src, \
        "append_scorecard_rows no longer writes a correction flag"


# ---------------- §9 P6 seed rows: terminal NAVs anchored to the scorecard --

# P6_PAPER_RUNNER.md §"Seed rows" publishes cent-precision terminal NAVs for
# the seeded development-history anchors: "B1 $321,285.51 vs record $321,286;
# B4 $285,329.91 vs record $285,330". Read them off the committed scorecard's
# LATEST row per path (the append-only log carries pre-correction rows too, so
# the last row is the effective value) and reconcile to the record figures.
P6_SEED_NAV = {"B1": 321285.51, "B4": 285329.91}
P6_RECORD_NAV = {"B1": 321286, "B4": 285330}


def test_p6_seed_rows_reconcile_published_terminal_navs():
    """The seed rows are the harness-to-record continuity claim: same replay,
    same marks, so the seeded paths must end exactly where the published P3/P5
    records do. Pin the cent-precision NAVs the record quotes (latest scorecard
    row per path on the frozen edge 2026-11-03) and the whole-dollar record
    figures they round to."""
    rows = [json.loads(ln) for ln in rd.SCORECARD.read_text().splitlines() if ln.strip()]
    assert rows, "committed scorecard is empty"
    latest = {}
    for r in rows:
        if r["session"] == "2026-11-03":
            latest[r["path"]] = r["nav"]   # append-only: last row wins
    for path, nav_pub in P6_SEED_NAV.items():
        assert path in latest, f"scorecard lost the seeded {path} row at 2026-11-03"
        assert abs(latest[path] - nav_pub) < 0.005, \
            f"{path} seed NAV {latest[path]} != record's published ${nav_pub:,.2f}"
        # the record's whole-dollar figure must be that NAV rounded
        assert round(latest[path]) == P6_RECORD_NAV[path], \
            f"{path} seed NAV {latest[path]} does not round to record ${P6_RECORD_NAV[path]:,}"


# P6_PAPER_RUNNER.md changelog (2026-12-15 §10 entry): "Terminal marks on the
# restated panel: B1 $311,898.89 / B4 $272,571.93 at 2026-12-14". Verified to
# reproduce from the committed scorecard. Pin it so the restatement mark the
# record quotes cannot drift to a different session/NAV unnoticed.
P6_RESTATED_TERMINAL = {"B1": 311898.89, "B4": 272571.93}
P6_RESTATED_SESSION = "2026-12-14"


def test_p6_restated_terminal_marks_reconcile():
    """The restated-panel terminal marks quoted in the P6 changelog must equal
    the committed scorecard's 2026-12-14 row for each path (to the cent)."""
    rows = [json.loads(ln) for ln in rd.SCORECARD.read_text().splitlines() if ln.strip()]
    got = {}
    for r in rows:
        sess = r.get("session") or r.get("date")
        if sess == P6_RESTATED_SESSION:
            got[r["path"]] = r["nav"]  # last row for the session wins
    for path, nav_pub in P6_RESTATED_TERMINAL.items():
        assert path in got, \
            f"scorecard has no {path} row at {P6_RESTATED_SESSION} (restated terminal)"
        assert abs(got[path] - nav_pub) < 0.005, \
            f"{path} {P6_RESTATED_SESSION} NAV {got[path]} != changelog ${nav_pub:,.2f}"
