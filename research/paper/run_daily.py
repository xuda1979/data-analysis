"""P6 — frozen daily paper runner + append-only scorecard (plan §9 P6).

Prospective confirmation harness. After each US session close it:
  1. refreshes the 8-fund panel snapshots (Yahoo v8 chart, the P1
     evaluated-only source; fetch failures are recorded, never fabricated),
  2. rebuilds the aligned panel through the LAST COMPLETED session — a
     session is completed only after its 16:00 America/New_York close has
     passed, so an in-progress (partial) bar is never scored,
  3. replays the FROZEN reference paths (B1, B4) mechanically through the
     corrected runner over the full history (the runner is a pure function
     of the panel, so a daily full replay IS the incremental update and
     gives restart-invariance for free),
  4. appends one scorecard row per session per path to the append-only
     scorecard (research/paper/scorecard.jsonl).

Frozen paths (P5 verdict, 2026-11-05): B1 (capped equal-weight monthly
banded) and B4 (forecasts + cost-band gate, H1 arm b). NO candidate
strategies are tracked (all failed promotion gate 2); adding one requires
a new registry row before any scoring.

Idempotency / correction semantics: a session's marks depend only on
panel data with record_id <= that session (causal runner), so each row
keys on a PER-SESSION input hash — the sha256 over every snapshot record
(record_id + data, metadata excluded) dated <= the session, plus the
DGS3MO observations <= the session. Re-running with unchanged upstream
data skips (0 new rows); appending FUTURE sessions does not re-key past
rows; a genuine revision of a scored session's data (late print, FRED
restatement) appends a correction row — the old row is never rewritten
or removed. Snapshot-level content hashes (fetched_at and other fetch
metadata excluded) are recorded per row for audit.

Known limitation (disclosed): DGS3MO.csv is a manual FRED snapshot (last
observation 2026-11-02 at P6 start); the loader carries the last observed
rate forward, so fresh sessions may score with a stale risk-free reference
until the file is refreshed. A staleness warning prints after 7 days.

No live orders. At least six months of mechanical evidence is the minimum
before any confirmation claim (plan §9 P6); no short-run Sharpe certainty
is claimed at any horizon. Rows for sessions before T0 = 2026-11-04 are
development-history seed anchors; confirmation analysis uses post-T0
sessions only and is only claim-eligible after CONFIRMATION_MIN_DAYS of
mechanical evidence. `confirmation_window(rows)` enforces both rules.

Usage: .venv/bin/python research/paper/run_daily.py [--offline]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import date, datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines.panel import UNIVERSE, load_panel
from research.baselines.runner import RunConfig, run_strategy
from research.controllers.h1_hold import H1Controller

PANEL_DIR = ROOT / "research/data/panel"
SCORECARD = ROOT / "research/paper/scorecard.jsonl"
ET = ZoneInfo("America/New_York")
CLOSE_ET = time(16, 0)          # US regular-session close
RF_STALE_DAYS = 7               # DGS3MO staleness warning threshold
T0 = "2026-11-04"               # data-exposure registry T0
# Plan §9 P6 / data-exposure registry: six calendar months of mechanical
# post-T0 evidence before any confirmation claim.
CONFIRMATION_MIN_DAYS = 183

FROZEN = {
    "B1": lambda: RunConfig(strategy="B1", reserve="BIL"),
    "B4": lambda: RunConfig(strategy="B4",
                            controller=H1Controller("b-cost-band")),
}


# ---------------- input hashing ------------------------------------------------

def _record_blob(record: dict) -> str:
    """Canonical string for one snapshot record: market content only
    (record_id + data). Fetch metadata (fetched_at, response_sha256,
    available_at, ...) is excluded so a re-fetch of identical data hashes
    identically.

    `adjclose` is excluded from bar blobs. It is a DERIVED transform
    (dividend-back-adjusted close) that the panel loader never reads — marks
    use split-adjusted `close`, and dividend cash comes from the separate
    dividends table. Crucially, Yahoo re-back-adjusts `adjclose` on EVERY
    historical bar each time a new dividend is appended (BIL/IEF/TIP/TLT add
    one monthly), so hashing it re-keyed the entire scored history on every
    dividend event with identical NAV — spurious "correction" rows that
    polluted the P6 confirmation evidence. Hashing only the analytic inputs
    keeps past sessions stable while still catching a genuine `close`/`open`/
    `volume` revision (and dividend/split records key on their own ex-date)."""
    data = record.get("data", {})
    if "adjclose" in data:
        data = {k: v for k, v in data.items() if k != "adjclose"}
    return json.dumps([record["record_id"], data], sort_keys=True) + "\n"


def _sorted_records(snap: dict) -> list:
    """All (record_id, blob) of a symbol snapshot, sorted by record_id."""
    out = []
    for key in ("bars", "dividends", "splits"):
        for rec in snap.get(key, []):
            out.append((rec["record_id"], _record_blob(rec)))
    out.sort(key=lambda r: r[0])
    return out


def content_hash(snap: dict) -> str:
    """Whole-snapshot content hash (audit field; not the skip key)."""
    h = hashlib.sha256()
    for _, blob in _sorted_records(snap):
        h.update(blob.encode())
    return h.hexdigest()


def snapshot_content_hashes() -> dict:
    """{symbol: content_hash | None} + DGS3MO raw-file hash."""
    out = {}
    for sym in UNIVERSE:
        p = PANEL_DIR / f"{sym}.json"
        out[sym] = content_hash(json.loads(p.read_text())) if p.exists() else None
    rf = PANEL_DIR / "DGS3MO.csv"
    out["DGS3MO"] = hashlib.sha256(rf.read_bytes()).hexdigest() if rf.exists() else None
    return out


def _rf_rows() -> list:
    """Sorted (observation_date, canonical blob) rows of DGS3MO.csv
    (invalid/missing values skipped, mirroring the loader's carry rule)."""
    rows = []
    path = PANEL_DIR / "DGS3MO.csv"
    for line in path.read_text().splitlines()[1:]:
        parts = line.split(",")
        if len(parts) != 2 or parts[1].strip() in ("", ".", "NaN"):
            continue
        rows.append((parts[0].strip(), f"{parts[0].strip()}={parts[1].strip()}\n"))
    rows.sort(key=lambda r: r[0])
    return rows


def session_input_hashes(sessions: list, records: dict, rf_rows: list) -> dict:
    """Per-session input hash: sha256 over the content of every record with
    record_id <= session (all symbols, sorted) plus DGS3MO rows <= session.
    This is the causal upstream of a session's marks — the skip/correction
    key. Sessions must be a subset of the panel's sessions.

    Implemented as one rolling accumulator per symbol over the submitted
    sessions (ascending): each snapshot record feeds the digest exactly as in
    the naive per-session scan, so the returned digests are identical, but
    the total work is O(total records + |sessions| x |symbols|) instead of
    O(|sessions| x total records) — this is what lets the harness re-key the
    FULL scored window every run (deep-history restatements included) at
    negligible cost.
    """
    ordered = sorted(sessions)
    parts = {}
    for sym in UNIVERSE:
        chain = records[sym]          # (record_id, blob), sorted
        j = 0
        h = hashlib.sha256()
        digs = {}
        for s in ordered:
            while j < len(chain) and chain[j][0] <= s:
                h.update(chain[j][1].encode())
                j += 1
            digs[s] = h.hexdigest()
        parts[sym] = digs
    j = 0
    h = hashlib.sha256()
    digs = {}
    for s in ordered:
        while j < len(rf_rows) and rf_rows[j][0] <= s:
            h.update(rf_rows[j][1].encode())
            j += 1
        digs[s] = h.hexdigest()
    parts["DGS3MO"] = digs
    out = {}
    for s in sessions:
        blob = json.dumps({sym: digs[s] for sym, digs in parts.items()},
                          sort_keys=True).encode()
        out[s] = hashlib.sha256(blob).hexdigest()
    return out


def _input_hash(hashes: dict) -> str:
    blob = json.dumps(hashes, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()


# ---------------- session completion guard -------------------------------------

def last_completed_session(sessions: list, now: datetime | None = None) -> str | None:
    """Latest panel session whose 16:00 America/New_York close has passed.
    Sessions still in progress (or whose bar has not been published) are
    never scored. `now` is an aware datetime (UTC default)."""
    now = now or datetime.now(timezone.utc)
    out = None
    for s in sessions:
        close = datetime.combine(date.fromisoformat(s), CLOSE_ET, tzinfo=ET)
        if close <= now:
            out = s
        else:
            break
    return out


def last_scorable_session(sessions: list, bar_map: dict,
                          now: datetime | None = None) -> str | None:
    """Latest session whose close has passed AND whose bars are published for
    every symbol (non-null open and close). The clock alone is not enough: a
    session just after 16:00 ET may still carry a provider-partial bar (null
    open/close) until the final print lands. Such an unpublished TAIL session
    is simply not yet scorable — skip back to the last fully-published one.
    A null bar strictly inside the scored window still fails closed in the
    panel loader (interrupted-session guard); this only tolerates nulls at
    the tail."""
    clock_last = last_completed_session(sessions, now)
    if clock_last is None:
        return None
    i = sessions.index(clock_last)
    while i >= 0:
        s = sessions[i]
        if all(
            (b := bar_map[sym].get(s)) is not None
            and b.get("open") is not None and b.get("close") is not None
            for sym in UNIVERSE
        ):
            return s
        i -= 1
    return None


# ---------------- scorecard ----------------------------------------------------

def _existing_sessions() -> dict:
    """{(path, session): session_input_hash} from the current scorecard."""
    out = {}
    if not SCORECARD.exists():
        return out
    for line in SCORECARD.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        out[(row["path"], row["session"])] = row["session_input_hash"]
    return out


def confirmation_window(rows: list) -> dict:
    """Confirmation analysis over post-T0 sessions only (plan §9 P6 +
    data-exposure registry §3). Rows before T0 = `_T0` are development-history
    seed anchors and are EXCLUDED here; this is the only place the post-T0
    separation is enforced, so confirmation claims must route through it.

    A confirmation claim additionally requires six calendar months of
    mechanical evidence: `eligible` is True only once the last post-T0
    session is at least CONFIRMATION_MIN_DAYS after T0. Below that the
    window is reported for accrual monitoring but is not claim-eligible.
    """
    t0 = date.fromisoformat(T0)
    post = [r for r in rows if r["session"] > T0]
    sessions = sorted({r["session"] for r in post})
    span_days = 0
    if sessions:
        span_days = (date.fromisoformat(sessions[-1]) - t0).days
    return {
        "t0": T0,
        "sessions": len(sessions),
        "first": sessions[0] if sessions else None,
        "last": sessions[-1] if sessions else None,
        "span_days": span_days,
        "eligibility_days": CONFIRMATION_MIN_DAYS,
        "eligible": bool(sessions) and span_days >= CONFIRMATION_MIN_DAYS,
    }


def _score_window(sessions: list, existing: dict, last: str) -> list:
    """Window of sessions to (re)key this run: from the earliest already
    scored session (so a deep input restatement, e.g. a provider dividend
    revision at any date in the scored history, re-keys that session and
    appends an honest correction row) through the last completed session,
    plus the three most recent sessions (a completed session is otherwise
    never re-keyed). The full-history replay of the frozen path marks every
    session in the window with its per-session causal input hash; unchanged
    hashes skip, changed hashes append correction rows."""
    asc = sorted(mid for (_, mid) in existing)
    head = min(asc) if asc else last
    lo = head if head in sessions else next(
        (s for s in sessions if s > head), last)
    window = [s for s in sessions if lo <= s <= last]
    for s in sessions[-3:]:
        if s not in window:
            window.append(s)
    return sorted(window)


def append_scorecard_rows(fh, panel, name: str, days_by_session: dict,
                          sessions: list, sess_hashes: dict, existing: dict,
                          snapshot_hashes: dict, input_hash: str) -> int:
    """Append rows for `sessions` (one path). Skips sessions already scored
    with the identical per-session input hash; appends a correction row when
    the upstream hash changed. Returns the number of rows appended."""
    new_rows = 0
    for s in sessions:
        d = days_by_session.get(s)
        if d is None:
            continue
        prev = existing.get((name, s))
        if prev == sess_hashes[s]:
            continue   # already scored with identical upstream inputs
        row = {
            "path": name, "session": s, "nav": round(d.nav, 2),
            "tau": round(d.tau, 6),
            "gross_exposure": round(d.gross_exposure, 6),
            "rf_daily": d.rf_daily,
            "settled_cash": round(d.settled_cash, 2),
            "unsettled": round(d.unsettled, 2),
            "positions": d.positions,
            "cost_total": round(d.cost_total, 4),
            "commission_total": round(d.commission_total, 4),
            "input_hash": input_hash,
            "session_input_hash": sess_hashes[s],
            "snapshot_hashes": snapshot_hashes,
            "scored_at": datetime.now(timezone.utc).isoformat(),
            "correction": bool(prev is not None and prev != sess_hashes[s]),
        }
        fh.write(json.dumps(row, sort_keys=True) + "\n")
        new_rows += 1
    return new_rows


# ---------------- harness ------------------------------------------------------

def _refresh_panel(offline: bool) -> tuple:
    """Re-fetch the panel snapshots (in place, P1 fetcher). Returns
    (ok, note)."""
    cmd = [sys.executable, str(ROOT / "research/data/fetch_panel.py")]
    if offline:
        cmd.append("--offline")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    return r.returncode == 0, (r.stdout[-400:] + r.stderr[-400:]).strip()


# ---------------- reconciliation (plan §10 Operational readiness) -------------

def reconcile_run(panel, days: list, ledger) -> tuple:
    """Fail-closed reconciliation of a paper-run (plan §10: "paper-run
    positions, cash, costs and orders reconcile").

    Recomputes the account independently from the ORDER RECORD (the ledger's
    fill list, rejected fills included as sweep triggers) plus dividends, and
    checks every recorded day. The recomputation models the ledger's ACTUAL
    bookkeeping chronology (runner.py close note; plan §3.1 conservative
    cash account):
      - dividends credit settled_cash at the ex-date session BEFORE its fills,
        to shares held entering the session;
      - sell proceeds book into unsettled_proceeds at their fill session as
        (gross - cost) and stay there until a LATER order session executes:
        every execute() call first sweeps all dues with settle_date <= that
        order session into settled_cash (execute()-lazy settling). Sessions
        with no orders never sweep;
      - buy fills draw settled_cash at their session (gross + all-in costs).
    Checks per recorded session:
      1. cash identity: recorded settled_cash == independently derived
         settled cash under the exact lazy-sweep chronology above, and
         recorded unsettled == the not-yet-swept sell proceeds;
      2. NAV identity: recorded nav == settled_cash_calc + unsettled_calc +
         market value of the session's recorded positions at its close;
      3. cost ledger: each recorded session's cumulative cost/commission
         delta equals the fill-level commissions+friction of that session's
         ORDER RECORD (a dropped or double-counted order moves the ledger and
         the record apart), and positions reconcile to the simulated book;
      4. terminal state: the last day's positions and cumulative cost totals
         equal the ledger's observed final state exactly.

    Returns (ok: bool, errors: [str]). Called BEFORE a session is scored: a
    failed reconciliation means the marks/cash/costs are not trusted to
    append, regardless of hash stability.
    """
    if not days:
        return True, []
    errors = []
    tol = lambda v: 1e-6 * max(1.0, abs(v))

    # order-level ledger: per-session costs + sell settlement events
    sess_cost = {}
    sess_comm = {}
    sell_events = []   # (trade_date, settles_on, net)
    for f in ledger.fills:
        if f.shares_filled <= 0:
            continue
        s = f.order.session.isoformat()
        sess_cost[s] = sess_cost.get(s, 0.0) + f.commission_usd + f.friction_usd
        sess_comm[s] = sess_comm.get(s, 0.0) + f.commission_usd
        if f.order.side == "sell":
            sell_events.append((f.order.session, f.settles_on,
                                f.notional - f.commission_usd - f.friction_usd))
    sell_events.sort(key=lambda e: e[0])
    # order sessions drive sweeps: EVERY execute() call sweeps, rejected
    # fills included (each execute appends a fill, rejected ones have zero
    # shares but still run _receive_settlements first).
    order_sessions = {f.order.session for f in ledger.fills}

    sc_calc = ledger.initial_cash
    pos_sim = {}            # symbol -> shares reconstructed from the order record
    proceeds = {}           # settle_date -> net, mirroring unsettled_proceeds
    for t, d in enumerate(days):
        sdate = date.fromisoformat(d.session)
        i = panel.idx(d.session)
        marks = {sym: panel.close[sym][i] for sym in panel.close}
        # 1. dividends: shares held ENTERING the session (pos_sim still the
        #    previous close), credited before fills (runner _credit_dividends).
        for sym, amt_map in panel.dividends.items():
            amt = amt_map.get(i)
            if amt and pos_sim.get(sym, 0.0) > 0:
                sc_calc += amt * pos_sim[sym]
        # 2. sweep, execute()-lazy: the first execute() of an order session
        #    sweeps into settled_cash every pending proceed with settle_date
        #    <= this session (settle-date sorted, mirroring
        #    _receive_settlements). Sessions without fills never sweep, so
        #    terminal proceeds stay unsettled past their settle date.
        if sdate in order_sessions:
            for settle in sorted(settle for settle in proceeds if settle <= sdate):
                sc_calc += proceeds.pop(settle)
        # 3. buy outflows at this session's fills (gross + all-in costs)
        for f in ledger.fills:
            if (f.shares_filled > 0 and f.order.side == "buy"
                    and f.order.session == sdate):
                sc_calc -= f.notional + f.commission_usd + f.friction_usd
        # 4. positions: apply this session's fills to the simulated book;
        #    sell proceeds book (gross - cost) at their settle date.
        for f in ledger.fills:
            if f.shares_filled <= 0 or f.order.session != sdate:
                continue
            sym = f.order.symbol
            delta = f.shares_filled if f.order.side == "buy" else -f.shares_filled
            pos_sim[sym] = pos_sim.get(sym, 0.0) + delta
            if pos_sim[sym] <= 1e-9:
                pos_sim.pop(sym, None)
            if f.order.side == "sell":
                proceeds[f.settles_on] = (proceeds.get(f.settles_on, 0.0)
                                          + f.notional - f.commission_usd
                                          - f.friction_usd)
        unsettled_calc = sum(proceeds.values())

        if pos_sim != d.positions:
            errors.append(f"{d.session} positions: recorded {d.positions} vs "
                          f"order record {pos_sim}")
        if abs(sc_calc - d.settled_cash) > tol(d.settled_cash):
            errors.append(f"{d.session} cash: recorded {d.settled_cash:.6f} vs "
                          f"recomputed {sc_calc:.6f}")
        if abs(unsettled_calc - d.unsettled) > tol(d.unsettled):
            errors.append(f"{d.session} unsettled: recorded {d.unsettled:.6f} "
                          f"vs recomputed {unsettled_calc:.6f}")
        mv = sum(sh * marks[sym] for sym, sh in d.positions.items()
                 if marks.get(sym))
        nav_calc = sc_calc + unsettled_calc + mv
        if abs(nav_calc - d.nav) > tol(d.nav):
            errors.append(f"{d.session} NAV: recorded {d.nav:.6f} vs "
                          f"recomputed {nav_calc:.6f}")
        # per-session cost deltas must match the session's order record
        if t > 0:
            dcost = d.cost_total - days[t - 1].cost_total
            dcomm = d.commission_total - days[t - 1].commission_total
            oc = sess_cost.get(d.session, 0.0)
            om = sess_comm.get(d.session, 0.0)
            if abs(dcost - oc) > tol(dcost):
                errors.append(f"{d.session} cost delta: recorded {dcost:.6f} "
                              f"vs order record {oc:.6f}")
            if abs(dcomm - om) > tol(dcomm):
                errors.append(f"{d.session} commission delta: recorded "
                              f"{dcomm:.6f} vs order record {om:.6f}")

    last = days[-1]
    held = {sym: p.shares for sym, p in ledger.positions.items() if p.shares > 0}
    if held != last.positions:
        errors.append(f"terminal positions: recorded {last.positions} vs "
                      f"ledger {held}")
    if abs(last.cost_total - ledger.cost_total) > tol(ledger.cost_total):
        errors.append(f"terminal cost_total {last.cost_total:.6f} vs "
                      f"ledger {ledger.cost_total:.6f}")
    if abs(last.commission_total - ledger.commission_total) > tol(ledger.commission_total):
        errors.append(f"terminal commission_total {last.commission_total:.6f} "
                      f"vs ledger {ledger.commission_total:.6f}")
    return not errors, errors


def _rf_staleness_note(last_session: str) -> str:
    rows = _rf_rows()
    if not rows:
        return "DGS3MO.csv has no observations"
    last_obs = date.fromisoformat(rows[-1][0])
    gap = (date.fromisoformat(last_session) - last_obs).days
    if gap > RF_STALE_DAYS:
        return (f"WARNING: DGS3MO last observation {rows[-1][0]} is {gap} "
                f"calendar days behind session {last_session}; rf carried "
                f"forward — refresh the FRED snapshot")
    return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true",
                        help="replay from cached snapshots; no network fetch")
    args = parser.parse_args()

    note = ""
    if not args.offline:
        ok, note = _refresh_panel(False)
        if not ok:
            print(f"panel refresh FAILED (recorded, not fabricated): {note}",
                  file=sys.stderr)
            return 1
    snapshot_hashes = snapshot_content_hashes()
    if any(v is None for v in snapshot_hashes.values()):
        print("panel incomplete; refusing to score", file=sys.stderr)
        return 1
    input_hash = _input_hash(snapshot_hashes)

    records = {sym: _sorted_records(
        json.loads((PANEL_DIR / f"{sym}.json").read_text())) for sym in UNIVERSE}
    bar_map = {
        sym: {b["record_id"]: b["data"]
              for b in json.loads((PANEL_DIR / f"{sym}.json").read_text())["bars"]}
        for sym in UNIVERSE}

    # Cut at the last SCORABLE session: the 16:00 ET guard (clock) AND every
    # symbol's bar for that session published (non-null open/close). A session
    # just past the close can still carry a provider-partial tail bar until the
    # final print lands; that unpublished tail is skipped back to the last
    # fully-published session instead of failing the loader closed. A null bar
    # strictly inside the scored window still trips the loader's
    # interrupted-session guard.
    calendar = sorted({rec[0] for recs in records.values() for rec in recs})
    last = last_scorable_session(calendar, bar_map)
    if last is None:
        print("no completed session yet; refusing to score", file=sys.stderr)
        return 1
    panel = load_panel(end=last)
    rf_rows = _rf_rows()
    existing = _existing_sessions()
    sessions = _score_window(panel.sessions, existing, last)
    sess_hashes = session_input_hashes(sessions, records, rf_rows)

    new_rows = 0
    with SCORECARD.open("a") as fh:
        for name, cfg_factory in FROZEN.items():
            cfg = cfg_factory()
            r = run_strategy(panel, cfg)
            # §10 operational readiness: positions/cash/costs/orders must
            # reconcile BEFORE any scorecard append. A failed reconciliation
            # is a bookkeeping break — refuse to score, never append.
            ok, errors = reconcile_run(panel, r["days"], r["ledger"])
            if not ok:
                print(f"RECONCILE FAILED for {name}; refusing to score:",
                      *(f"  - {e}" for e in errors), sep="\n", file=sys.stderr)
                return 2
            by_session = {d.session: d for d in r["days"]}
            new_rows += append_scorecard_rows(
                fh, panel, name, by_session, sessions, sess_hashes,
                existing, snapshot_hashes, input_hash)
    print(f"scorecard: {new_rows} new row(s); panel through {last}; "
          f"paths: {', '.join(FROZEN)}; reconcile: ok")
    stale = _rf_staleness_note(last)
    if stale:
        print(stale)
    if note:
        print(f"fetch note: {note[:200]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
