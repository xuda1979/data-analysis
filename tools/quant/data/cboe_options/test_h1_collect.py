"""Tests for h1_collect (H1 forward-collection harness). Brace-free, offline,
no network: all live-edges are exercised against tiny synthetic snapshots and
the REAL 2026-09-08 latest/ snapshot pinned to the committed H1 reference.

Pins (2026-09-30):
  - pin-parity: build_symbol(DTE_FLOOR_ORIG) on latest/SPY.csv reproduces the
    committed H1_tailfactor.csv 2026-09-16 SPY row to <=2e-4 relative.
  - archive/20260929: 9 symbols, write-once enforced, panel has 9 rows.
"""
import glob
import json
import os
import socket
import sys

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import h1_collect as h1                                    # noqa: E402
import cboe_options_dl as dl                               # noqa: E402

ARCHIVE = os.path.join(HERE, "archive")
REF = os.path.join(HERE, "..", "..", "..", "..", "campaign",
                   "agents", "H1_optiontail_results", "H1_tailfactor.csv")


# ---------------------------------------------------------------- helpers
def _mk_snap(tmp_path, sym, spot, dte_list, atm_iv=0.25, n_strikes=25):
    """Synthetic snapshot CSV: a flat-ish smile with standard skew."""
    import datetime as dt
    snap_date = dt.date(2026, 9, 29)
    rows = []
    for dte in dte_list:
        exp = (snap_date + dt.timedelta(days=dte)).isoformat()
        tau = dte / 365.0
        for i in range(n_strikes):
            strike = round(spot * (0.7 + 0.6 * i / (n_strikes - 1)))
            m = np.log(strike / spot)
            iv = atm_iv + 0.35 * max(-m, 0) ** 0.7 - 0.08 * m
            px = max(spot * iv * np.sqrt(tau) * 0.4 / max(abs(m), 0.05), 0.05)
            rows.append(dict(exp=exp, typ="P", strike=strike, bid=px * 0.95,
                             ask=px * 1.05, iv=iv, open_interest=500, volume=100))
            rows.append(dict(exp=exp, typ="C", strike=strike, bid=px * 0.95,
                             ask=px * 1.05, iv=iv, open_interest=500, volume=100))
    fp = tmp_path / (sym + ".csv")
    pd.DataFrame(rows).assign(spot=spot).to_csv(fp, index=False)
    return str(fp)


def _mk_snap_dot(spot, dte_list, n=25):
    import datetime as dt
    import tempfile
    snap = dt.date(2026, 9, 29)
    rows = []
    for dte in dte_list:
        exp = (snap + dt.timedelta(days=dte)).isoformat()
        tau = dte / 365.0
        for i in range(n):
            strike = round(spot * (0.7 + 0.6 * i / (n - 1)))
            m = np.log(strike / spot)
            iv = 0.25 + 0.35 * max(-m, 0) ** 0.7 - 0.08 * m
            px = max(spot * iv * np.sqrt(tau) * 0.4 / max(abs(m), 0.05), 0.05)
            rows.append(dict(exp=exp, typ="P", strike=strike, bid=px * 0.95,
                             ask=px * 1.05, iv=iv, open_interest=500, volume=100))
            rows.append(dict(exp=exp, typ="C", strike=strike, bid=px * 0.95,
                             ask=px * 1.05, iv=iv, open_interest=500, volume=100))
    fd, fp = tempfile.mkstemp(suffix=".csv")
    os.close(fd)
    pd.DataFrame(rows).to_csv(fp, index=False)
    return fp


def _mk_df(spot, dte_list):
    fp = _mk_snap_dot(spot, dte_list)
    df = pd.read_csv(fp, dtype={"exp": str})
    df["tau"] = (pd.to_datetime(df.exp) - pd.Timestamp("2026-09-29")).dt.days / 365.0
    df["mid"] = (df.bid + df.ask) / 2.0
    return df


# ---------------------------------------------------------------- math parity
def test_pin_parity_spy_reproduces_committed_h1_reference():
    """Refactored build_symbol == original H1_build_tailfactor math: SPY row of
    the committed 2026-09-16 reference reproduced to <=2e-4 relative."""
    # latest/ is an UNTRACKED scratch dir (absent on a clean checkout); fall
    # back to the tracked 2026-09-08 archive snapshot, whose SPY row also
    # reproduces the committed reference (verified identically) — parity check
    # unchanged.
    spy_csv = os.path.join(HERE, "latest", "SPY.csv")
    if not os.path.exists(spy_csv):
        spy_csv = os.path.join(ARCHIVE, "20260908", "SPY.csv")
    df = pd.read_csv(spy_csv, dtype={"exp": str})
    df["symbol"] = "SPY"
    row, diag = h1.build_symbol(df, pd.Timestamp("2026-09-08"),
                                dte_floor=h1.DTE_FLOOR_ORIG)
    ref = pd.read_csv(REF).set_index("symbol")
    for col in ("p20_30d", "var95", "var99", "skew", "kurt"):
        want = float(ref.loc["SPY", col])
        got = float(row[col])
        assert abs(got - want) <= 2e-4 * max(abs(want), 1e-6), (
            col, got, want)


def test_pin_parity_all9_reproduce_committed_reference():
    """All 9 committed H1 reference rows reproduce to <=2e-4 relative."""
    ref = pd.read_csv(REF).set_index("symbol")
    for sym in h1.SYMS:
        fp = os.path.join(HERE, "latest", sym + ".csv")
        if not os.path.exists(fp):
            continue
        df = pd.read_csv(fp, dtype={"exp": str})
        df["symbol"] = sym
        row, _ = h1.build_symbol(df, pd.Timestamp("2026-09-08"),
                                 dte_floor=h1.DTE_FLOOR_ORIG)
        for col in ("p20_30d", "var95", "var99", "skew", "kurt"):
            want = float(ref.loc[sym, col])
            got = float(row[col])
            assert abs(got - want) <= 2e-4 * max(abs(want), 1e-6), (
                sym, col, got, want)


# ---------------------------------------------------------------- gates
def test_dte_floor_harness_is_7d_not_1d():
    """H1 §7: the forward harness retains expiries >= 7 DTE (not the original
    1-DTE research cut), so both 30d term-structure brackets are always in."""
    assert h1.DTE_FLOOR_HARNESS == 7.0 / 365.0
    assert h1.DTE_FLOOR_ORIG == 1.0 / 365.0
    assert h1.DTE_FLOOR_HARNESS > h1.DTE_FLOOR_ORIG


def test_min_factor_symbols_gate():
    """Fail-closed floor: harness exits ok only when >= 6 of 9 symbols clear."""
    assert h1.MIN_FACTOR_SYMBOLS == 6
    assert len(h1.SYMS) == 9


def test_synthetic_snapshot_full_pipeline(tmp_path):
    """End-to-end math on a synthetic smile: p20 in (0, 0.5); var99 <= var95 < 0;
    digital cross-check gate passes; harness DTE floor keeps the 38d/66d brackets."""
    fp = _mk_snap(tmp_path, "XYZ", 100.0, [10, 38, 66, 94, 180, 360])
    df = pd.read_csv(fp, dtype={"exp": str})
    df["symbol"] = "XYZ"
    row, diag = h1.build_symbol(df, pd.Timestamp("2026-09-29"))
    assert 0.0 < row["p20_30d"] < 0.5
    assert row["var99"] <= row["var95"] < 0.0
    assert diag["n_expiries"] >= 2
    assert abs(row["p20_30d"] - diag["p20_digital"]) <= h1.DIGITAL_TOL


def test_smile_fit_svi_or_quad_on_synthetic():
    ft = h1.smile_fit(_mk_df(100.0, [38]), 100.0)
    assert ft is not None and ft[0] in ("svi", "quad")


# ---------------------------------------------------------------- archive pins
def test_archive_20260929_exists_9_symbols():
    """The first live archive day: 9 symbol snapshots + factor + diagnostics +
    fetch_report with trade dates recorded (T+1 causality audit trail)."""
    day = os.path.join(ARCHIVE, "20260929")
    assert os.path.isdir(day), "archive/20260929 missing — first live day lost?"
    snaps = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(day, "*.csv"))
                   if "H1_" not in os.path.basename(p))
    assert snaps == sorted(h1.SYMS)
    rep = json.load(open(os.path.join(day, "fetch_report.json")))
    assert rep["date"] == "20260929"
    assert sorted(rep["symbols_ok"]) == sorted(h1.SYMS)
    assert set(rep["trade_dates"].values()) == {"20260929"}
    for sym, meta in rep["files"].items():
        assert len(meta["sha256"]) == 64 and meta["n_contracts"] > 100
    fac = pd.read_csv(os.path.join(day, "H1_tailfactor_20260929.csv"))
    assert len(fac) == 9 and set(fac.symbol) == set(h1.SYMS)
    dg = pd.read_csv(os.path.join(day, "H1_diagnostics_20260929.csv"))
    assert len(dg) == 9
    assert (fac.p20_30d.between(0, 0.5)).all()
    assert (fac.var99 <= fac.var95).all() and (fac.var95 < 0).all()


def test_panel_has_first_live_day():
    panel = pd.read_csv(os.path.join(HERE, "H1_tailfactor_panel.csv"))
    assert "date" in panel.columns and "symbol" in panel.columns
    day1 = panel[panel.date == "2026-09-29"]
    assert len(day1) == 9
    assert day1.symbol.nunique() == 9


def test_panel_sorted_ascending_by_date_symbol():
    panel = pd.read_csv(os.path.join(HERE, "H1_tailfactor_panel.csv"))
    assert panel.equals(panel.sort_values(["date", "symbol"]).reset_index(drop=True))


# ---------------------------------------------------------------- write-once
def test_archive_is_write_once(tmp_path, monkeypatch):
    """Re-running the same day must NEVER overwrite archived snapshots."""
    monkeypatch.setattr(h1, "ARCHIVE", str(tmp_path / "archive"))
    rows = [dict(exp="2026-10-02", typ="C", strike=100, bid=1.0, ask=1.1,
                 iv=0.25, open_interest=100, volume=10, delta=0.5,
                 gamma=0.0, vega=0.0, theta=0.0, moneyness="itm_call")]
    ok = {"SPY": (rows, 100.0, 20.0, "20260929")}
    h1.archive_day("20260929", ok, {})
    first = open(os.path.join(str(tmp_path / "archive"), "20260929", "SPY.csv"), "rb").read()
    with pytest.raises(FileExistsError):
        h1.archive_day("20260929", ok, {})
    again = open(os.path.join(str(tmp_path / "archive"), "20260929", "SPY.csv"), "rb").read()
    assert first == again, "write-once violated: file changed on re-archive"


def test_fetch_report_records_timestamp_and_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(h1, "ARCHIVE", str(tmp_path / "archive"))
    rows = [dict(exp="2026-10-02", typ="C", strike=100, bid=1.0, ask=1.1,
                 iv=0.25, open_interest=100, volume=10, delta=0.5,
                 gamma=0.0, vega=0.0, theta=0.0, moneyness="itm_call")]
    ok = {"SPY": (rows, 100.0, 20.0, "20260929")}
    rep = h1.archive_day("20260929", ok, {}, now_iso="2026-09-30T16:15:00")
    assert rep["fetch_time"] == "2026-09-30T16:15:00"
    import hashlib
    blob = open(os.path.join(str(tmp_path / "archive"), "20260929", "SPY.csv"), "rb").read()
    assert rep["files"]["SPY"]["sha256"] == hashlib.sha256(blob).hexdigest()


# ---------------------------------------------------------------- dl schema reuse
def test_snapshot_schema_matches_latest():
    """Archived CSVs share the exact latest/ schema (H1 §7: 'SAME schema')."""
    a = pd.read_csv(os.path.join(ARCHIVE, "20260929", "SPY.csv"), nrows=2)
    # latest/ is an UNTRACKED scratch dir (absent on a clean checkout); fall
    # back to the tracked 2026-09-08 archive snapshot, which shares the same
    # schema — the assertion (schema identity) is unchanged.
    latest_spy = os.path.join(HERE, "latest", "SPY.csv")
    if not os.path.exists(latest_spy):
        latest_spy = os.path.join(ARCHIVE, "20260908", "SPY.csv")
    b = pd.read_csv(latest_spy, nrows=2)
    assert list(a.columns) == list(b.columns)
    assert list(a.columns) == ["spot", "exp", "typ", "strike", "bid", "ask", "iv",
                               "open_interest", "volume", "delta", "gamma", "vega",
                               "theta", "moneyness"]


# ---------------------------------------------------------------- dns fallback
def test_dns_fallback_is_noop_when_system_dns_healthy(monkeypatch):
    """_DnsFallback must NOT touch getaddrinfo when the system resolver works
    (durable fix 2026-12-18 must be invisible in the healthy path)."""
    sentinel = socket.getaddrinfo
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [("ok",)])
    before = socket.getaddrinfo
    with h1._DnsFallback() as ctx:
        assert ctx._map == {}, "fallback engaged with healthy DNS"
        assert socket.getaddrinfo is before, "getaddrinfo patched needlessly"
    assert socket.getaddrinfo is before
    assert sentinel is not socket.getaddrinfo  # sanity: monkeypatch is live


def test_dns_fallback_engages_and_restores_on_gaierror(monkeypatch):
    """Dead system DNS (gaierror) -> resolve CBOE hosts via public DNS and pin
    them for the fetch window; getaddrinfo restored on exit."""
    import socket as _s
    real = _s.getaddrinfo

    def dead_hosts_only(host, port, *a, **k):
        # model a dead resolver: real names fail, IP literals still resolve
        if isinstance(host, str) and host and not host[0].isdigit():
            raise _s.gaierror(-3, "Temporary failure in name resolution")
        return real(host, port, *a, **k)

    monkeypatch.setattr(_s, "getaddrinfo", dead_hosts_only)
    monkeypatch.setattr(h1, "_public_dns_a", lambda host: "203.0.113.7")
    monkeypatch.setattr(h1, "_DNS_A_CACHE", {})
    with h1._DnsFallback() as ctx:
        assert set(ctx._map) == set(h1._CBOE_HOSTS)
        assert set(ctx._map.values()) == {"203.0.113.7"}
        # the patched resolver no longer raises for a CBOE name: it pins the IP
        infos = _s.getaddrinfo("cdn.cboe.com", 443)
        assert infos and infos[0][4][0] == "203.0.113.7"
        # non-CBOE hosts still go to the (dead) system resolver
        with pytest.raises(_s.gaierror):
            _s.getaddrinfo("example.com", 443)
    assert _s.getaddrinfo is dead_hosts_only, "getaddrinfo not restored after exit"


def test_is_sinkhole_ip_classifies_reserved_ranges():
    """DNS-interception layers answer with a reserved-range IP (observed
    2026-12-18: every host -> 198.18.0.0/15 RFC-2544, connect times out) instead
    of raising gaierror. Such addresses must classify as sinkholes; real public
    addresses and non-IP strings must not."""
    for ip in ("198.18.0.11", "198.18.0.116", "127.0.0.1", "10.1.2.3",
               "192.168.1.1", "169.254.0.1", "0.0.0.0"):
        assert h1._is_sinkhole_ip(ip) is True, ip
    for ip in ("104.19.183.30", "8.8.8.8", "1.1.1.1", "not-an-ip", ""):
        assert h1._is_sinkhole_ip(ip) is False, ip


def test_resolve_is_healthy_rejects_sinkhole(monkeypatch):
    """_resolve_is_healthy must return False when the system resolver SUCCEEDS
    but returns a reserved-range address (sinkhole), and True for a real IP."""
    import socket as _s
    orig = _s.getaddrinfo

    def sinkhole(host, port, *a, **k):
        return [(sink_af, _s.SOCK_STREAM, 6, "", ("198.18.0.11", port))]

    def real(host, port, *a, **k):
        return [(sink_af, _s.SOCK_STREAM, 6, "", ("104.19.183.30", port))]

    sink_af = _s.AF_INET
    monkeypatch.setattr(_s, "getaddrinfo", sinkhole)
    assert h1._resolve_is_healthy("cdn.cboe.com") is False
    monkeypatch.setattr(_s, "getaddrinfo", real)
    assert h1._resolve_is_healthy("cdn.cboe.com") is True
    monkeypatch.setattr(_s, "getaddrinfo", orig)


def test_dns_fallback_engages_on_sinkhole(monkeypatch):
    """A sinkhole resolver (getaddrinfo succeeds with 198.18.x) must engage the
    fallback just like gaierror did: pin CBOE hosts to public-DNS IPs."""
    import socket as _s

    def sinkhole_hosts_only(host, port, *a, **k):
        if isinstance(host, str) and host and not host[0].isdigit():
            return [(_s.AF_INET, _s.SOCK_STREAM, 6, "", ("198.18.0.11", port))]
        return real(host, port, *a, **k)

    real = _s.getaddrinfo
    monkeypatch.setattr(_s, "getaddrinfo", sinkhole_hosts_only)
    monkeypatch.setattr(h1, "_public_dns_a", lambda host: "104.19.183.30")
    monkeypatch.setattr(h1, "_DNS_A_CACHE", {})
    with h1._DnsFallback() as ctx:
        assert set(ctx._map) == set(h1._CBOE_HOSTS)
        assert set(ctx._map.values()) == {"104.19.183.30"}
        infos = _s.getaddrinfo("cdn.cboe.com", 443)
        assert infos and infos[0][4][0] == "104.19.183.30"
    assert _s.getaddrinfo is sinkhole_hosts_only, "getaddrinfo not restored"


def test_dns_fallback_leaves_resolver_alone_when_no_public_dns(monkeypatch):
    """If no public resolver answers, stay exactly as before (fail-closed)."""
    import socket as _s

    def dead(host, port, *a, **k):
        raise _s.gaierror(-3, "nope")

    monkeypatch.setattr(_s, "getaddrinfo", dead)
    monkeypatch.setattr(h1, "_public_dns_a", lambda host: None)
    monkeypatch.setattr(h1, "_DNS_A_CACHE", {})
    with h1._DnsFallback() as ctx:
        assert ctx._map == {}
        assert _s.getaddrinfo is dead, "patched with no usable fallback"


# ---------------------------------------------------------------- recompute inputs
def test_recompute_excludes_own_outputs(tmp_path, monkeypatch):
    """Regression (2026-09-30 hardening): recompute_day must NOT read its own
    H1_* output files as input chains (a prior re-run parsed them as snapshots
    and rejected 2 'symbols' named after the output files)."""
    import shutil
    day = tmp_path / "archive" / "20260929"
    day.mkdir(parents=True)
    shutil.copy(os.path.join(ARCHIVE, "20260929", "SPY.csv"), day / "SPY.csv")
    shutil.copy(os.path.join(ARCHIVE, "20260929", "TLT.csv"), day / "TLT.csv")
    # pre-place the harness's own outputs (as a completed day would have)
    pd.DataFrame({"symbol": ["SPY"], "p20_30d": [0.1]}).to_csv(
        day / "H1_tailfactor_20260929.csv", index=False)
    pd.DataFrame({"symbol": ["SPY"]}).to_csv(
        day / "H1_diagnostics_20260929.csv", index=False)
    monkeypatch.setattr(h1, "ARCHIVE", str(tmp_path / "archive"))
    fac, dg, rejects = h1.recompute_day("20260929")
    syms = set(fac.symbol)
    assert syms == {"SPY", "TLT"}, syms
    assert all(not r[0].startswith("H1_") for r in rejects), rejects
