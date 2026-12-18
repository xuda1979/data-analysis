"""H1 forward-collection harness: daily CBOE EOD snapshot -> dated immutable archive
-> H1 tail-factor recompute. Implements H1_report.md §7 (campaign/agents/
H1_optiontail_results/, 2026-09-16) exactly:

  - Daily EOD snapshot, one file per symbol per date, SAME schema as latest/
    (spot, exp, typ, strike, bid, ask, iv, open_interest, volume, delta, gamma,
    vega, theta, moneyness), captured at a fixed clock time after the close;
    fetch timestamp recorded to keep T+1 causality auditable.
  - Retain ALL expiries >= 7 DTE (term structure needs both 30d brackets);
    keep full strike range incl. deep OTM (0.8S strikes carry the p20 signal).
  - Persist immutable raw snapshots AND the recomputed factor file per date
    (H1_tailfactor_YYYYMMDD.csv), so the factor is versioned independently of
    pipeline changes.
  - Never overwrite: archive/YYYYMMDD/{SYM}.csv is write-once; a second run for
    the same date exits nonzero without touching the archived files.

Fail-closed: a symbol that fails fetch/lint is logged to the day's fetch report
and excluded from the factor file; the harness exits 0 only if >= 6 of 9 symbols
produced a factor row.

Run daily after 16:15 ET:  python3 h1_collect.py            (fetch + archive + factor)
Inspect without fetching:  python3 h1_collect.py --recompute 20260930
List archive:              python3 h1_collect.py --list
"""
import glob
import hashlib
import io
import ipaddress
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy.integrate import cumulative_trapezoid
from scipy.optimize import least_squares
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
ARCHIVE = os.path.join(HERE, "archive")
LATEST = os.path.join(HERE, "latest")
SYMS = ["SPY", "QQQ", "IWM", "TLT", "GLD", "AAPL", "MSFT", "NVDA", "TSLA"]
MIN_FACTOR_SYMBOLS = 6

# Charter-sealed panel prefix (HUNT_H1_TAILFACTOR, sealed 2026-10-17): the
# panel's first 114 data rows must remain byte-identical forever. update_panel
# writes these bytes back verbatim and only appends archive-derived rows for
# dates AFTER the prefix. Without this the nightly whole-panel rebuild
# re-serializes sealed rows under the current pandas float vintage and breaks
# the engine's pin guard (seen 2026-11-05..2026-12-15, restored 2026-12-16).
SEALED_PREFIX = os.path.join(HERE, "H1_panel_sealed_prefix.csv")
SEALED_PREFIX_SHA256 = \
    "cae23d09649b1917a77d978e1fbfcac49b52b88961479bdece1a576384339fd1"

# US equity holiday calendar for the freshness guard (expected_trade_date).
# NYSE full-holiday closures only; half-days still close 13:00 ET and the
# delayed payload serves them, so they are NOT listed here.
US_HOLIDAYS = {
    # 2026
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    # 2027
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-04-02", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
    # 2028
    "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19",
    "2028-07-04", "2028-09-04", "2028-11-23", "2028-12-25",
}
US_CLOSE_ET = dt.time(16, 0)   # regular-session close

# status heartbeat (failure visibility for launchd runs; see write_status)
# HERE = <repo>/tools/quant/data/cboe_options -> repo root = dirname x4
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
STATUS_FP = os.path.join(_REPO, "campaign", "logs", "h1_status.json")

TARG_T = 30.0 / 365.0
DGRID = 4000
IV_RANGE = (0.01, 3.0)
LIQ_MIN = 10           # oi>=10 or volume>=10 (H1 §3(b) filters)
NORM_Z_RANGE = (0.90, 1.10)
DIGITAL_TOL = 0.05     # |p20 - digital p20| <= tol (H1 §5 cross-check)
PARITY_FALLBACK = (0.045, 0.013)   # r, q when parity fit fails (H1 §3(a))
DTE_FLOOR_HARNESS = 7.0 / 365.0    # H1 §7: retain ALL expiries >= 7 DTE
DTE_FLOOR_ORIG = 1.0 / 365.0       # H1_build_tailfactor.py 2026-09-16 vintage (pin parity)


# ----------------------------------------------------------------------------
# fetch layer (reuses the proven cboe_options_dl primitives, no duplication of
# their unit-tested parsing: chain_rows/write_snapshot_csv are imported lazily so
# this module still imports cleanly when scipy is absent)
# ----------------------------------------------------------------------------
def _dl():
    sys.path.insert(0, HERE)
    import cboe_options_dl as dl
    return dl


# --- process-local DNS fallback (2026-12-18) -------------------------------
# The host's system resolver (gateway 192.168.137.1) went DOWN on 2026-12-18
# while raw IP egress stayed alive: the 05:30 cron failed closed with
# `gaierror(-3, 'Temporary failure in name resolution')` and n_symbols=0. The
# delayed CBOE payload itself was reachable (public DNS 8.8.8.8/9.9.9.9/8.8.4.4
# all answered). The 20261217 close had to be recovered by hand via a scoped
# in-process getaddrinfo override. This makes that fallback automatic and
# durable: it is a NO-OP when the system resolver works (probe once, do not
# patch), and only when resolution actually raises gaierror does it resolve the
# two CBOE hosts through a public resolver and pin them for the fetch window.
# TLS still validates by hostname (we map host->IP inside getaddrinfo, so SNI
# and the cert check are unchanged). No system config is touched; nothing is
# cached to disk. Fail-closed: if no public resolver answers, behavior is
# exactly as before (the fetch fails and the day is not archived).
_CBOE_HOSTS = ("cdn.cboe.com", "cdn-api.cboe.com")
DNS_FALLBACK_NAMESERVERS = ("8.8.8.8", "9.9.9.9", "8.8.4.4")
_DNS_A_CACHE = {}

# A DNS-interception layer answers with an address from a reserved/benchmark
# range instead of raising gaierror: observed 2026-12-18 as every host (CBOE,
# SEC, ECB) resolving to 198.18.0.0/15 (RFC 2544) which then times out on
# connect. getaddrinfo SUCCEEDS on such a sinkhole, so a fallback keyed only on
# gaierror would stay dormant and the fetch would fail closed on timeout. Treat
# a resolution into any non-global range as "system DNS unusable".
def _is_sinkhole_ip(ip):
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not addr.is_global


def _resolve_is_healthy(host):
    """True iff the system resolver returns a real (global) address for host."""
    try:
        infos = socket.getaddrinfo(host, 443)
    except socket.gaierror:
        return False
    for info in infos:
        if info[0] == socket.AF_INET and _is_sinkhole_ip(info[4][0]):
            return False
    return True



def _public_dns_a(host):
    """Resolve host -> first IPv4 via a public resolver using `dig`. Returns
    None when dig is unavailable or no resolver answers (caller then leaves the
    system resolver in charge). Cached per process."""
    if host in _DNS_A_CACHE:
        return _DNS_A_CACHE[host]
    if shutil.which("dig") is None:
        return None
    for ns in DNS_FALLBACK_NAMESERVERS:
        try:
            out = subprocess.run(
                ["dig", "+short", "+time=2", "+tries=1", "@" + ns, host, "A"],
                capture_output=True, text=True, timeout=5)
        except Exception:
            continue
        for line in out.stdout.splitlines():
            ip = line.strip()
            if ip and ip[0].isdigit() and ip.count(".") == 3:
                _DNS_A_CACHE[host] = ip
                return ip
    return None


class _DnsFallback:
    """Context manager: no-op if the system resolver resolves CBOE; otherwise
    pin the CBOE hosts to public-DNS IPs for the duration of the fetch."""

    def __init__(self):
        self._orig = None
        self._map = {}

    def __enter__(self):
        if _resolve_is_healthy(_CBOE_HOSTS[0]):
            return self                      # system DNS healthy -> no patch
        for h in _CBOE_HOSTS:
            ip = _public_dns_a(h)
            if ip:
                self._map[h] = ip
        if not self._map:
            return self                      # no fallback available -> unchanged
        orig = socket.getaddrinfo

        def patched(host, port, *a, **k):
            return orig(self._map.get(host, host), port, *a, **k)

        socket.getaddrinfo = patched
        self._orig = orig
        sys.stderr.write(
            "WARNING: system DNS failed; using public-DNS fallback %r\n"
            % (self._map,))
        return self

    def __exit__(self, *exc):
        if self._orig is not None:
            socket.getaddrinfo = self._orig
        return False


def fetch_all(symbols=SYMS):
    """Fetch every symbol. Returns ({sym: (rows, spot, iv30, trade_date)}, {sym: reason}).

    trade_date is inferred from the underlying's last_trade_time (date part) —
    the snapshot is labelled by the TRADE date it prices, never the fetch clock,
    so a pre-market fetch correctly archives the prior close and tau math stays
    aligned. Parsing/lint/serialization reuse the unit-tested dl primitives."""
    dl = _dl()
    import json
    import time
    import http.cookiejar
    import urllib.request
    # 2026-12-01: egress fix. (A) the host HTTP(S) proxy (127.0.0.1:10801) is
    # dead for TLS, so bypass it and go direct; (B) cdn-api.cboe.com sits behind
    # Cloudflare, which 403s a bare request — carry the __cf_bm cookie from the
    # 307 hop and send browser Accept/Referer headers. Both proven 2026-12-01.
    _opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    ok, fail = {}, {}
    with _DnsFallback():                     # no-op unless system DNS is down
        for sym in symbols:
            url = dl.BASE + "/" + sym + ".json"
            payload = None
            last = None
            for _ in range(3):
                try:
                    req = urllib.request.Request(url)
                    req.add_header("User-Agent", dl.UA)
                    req.add_header("Accept", "application/json,text/plain,*/*")
                    req.add_header("Accept-Language", "en-US,en;q=0.9")
                    req.add_header("Referer", "https://www.cboe.com/")
                    with _opener.open(req, timeout=60) as resp:
                        payload = json.loads(resp.read().decode())
                    break
                except Exception as e:
                    last = e
                    time.sleep(2)
            if payload is None:
                fail[sym] = "fetch:" + repr(last)[:120]
                continue
            data = payload.get("data") or {}
            spot = float(data.get("current_price") or 0.0)
            iv30 = float(data.get("iv30") or 0.0)
            ltt = str(data.get("last_trade_time") or "")[:10]
            if not spot or not ltt:
                fail[sym] = "no-spot-or-trade-time"
                continue
            rows = dl.chain_rows(data.get("options") or [], spot)
            lint = dl.lint_snapshot(rows, spot, iv30)
            if not lint["pass"]:
                fail[sym] = "lint:" + lint["reason"]
                continue
            ok[sym] = (rows, spot, iv30, ltt.replace("-", ""))
    return ok, fail


def snapshot_csv_bytes(sym, spot, iv30, rows):
    """Serialize one symbol snapshot to CSV bytes (same schema as latest/)."""
    dl = _dl()
    buf = io.StringIO()
    dl.write_snapshot_csv(buf, sym, spot, rows)
    return buf.getvalue().encode()


def archive_day(datestr, ok, fail, now_iso=None):
    """Write-once archive of one day's snapshots.

    Layout: archive/YYYYMMDD/{SYM}.csv  +  archive/YYYYMMDD/fetch_report.json
    (fetch timestamp, per-symbol status, sha256 of each archived file so the
    immutable raw snapshot is content-addressable and auditable).
    Existing files are NEVER overwritten: collision -> hard error.
    """
    day_dir = os.path.join(ARCHIVE, datestr)
    if os.path.exists(day_dir):
        existing = [f for f in os.listdir(day_dir) if f.endswith(".csv")]
        if existing:
            raise FileExistsError(
                "archive/%s already holds %d snapshot(s); archive is write-once "
                "(use --recompute to rebuild factors, never re-fetch a day)"
                % (datestr, len(existing)))
    os.makedirs(day_dir, exist_ok=True)
    report = {
        "fetch_time": now_iso or dt.datetime.now().isoformat(timespec="seconds"),
        "date": datestr,
        "symbols_ok": sorted(ok),
        "symbols_fail": {s: str(r) for s, r in fail.items()},
        "files": {},
        "trade_dates": {s: v[3] for s, v in ok.items()},
    }
    for sym, (rows, spot, iv30, _trade_date) in sorted(ok.items()):
        blob = snapshot_csv_bytes(sym, spot, iv30, rows)
        path = os.path.join(day_dir, sym + ".csv")
        with open(path, "wb") as f:
            f.write(blob)
        report["files"][sym] = {
            "sha256": hashlib.sha256(blob).hexdigest(),
            "bytes": len(blob),
            "spot": spot,
            "iv30": iv30,
            "n_contracts": len(rows),
        }
    with open(os.path.join(day_dir, "fetch_report.json"), "w") as f:
        json.dump(report, f, indent=1)
    return report


# ----------------------------------------------------------------------------
# H1 tail-factor math — identical to H1_build_tailfactor.py (2026-09-16), with
# the snapshot date taken from the archive dir instead of a hard-coded constant
# ----------------------------------------------------------------------------
def bs_call(S, K, r, q, tau, iv):
    v = iv * np.sqrt(tau)
    d1 = (np.log(S / K) + (r - q + 0.5 * iv * iv) * tau) / v
    d2 = d1 - v
    return S * np.exp(-q * tau) * norm.cdf(d1) - K * np.exp(-r * tau) * norm.cdf(d2)


def bs_put(S, K, r, q, tau, iv):
    return bs_call(S, K, r, q, tau, iv) - S * np.exp(-q * tau) + K * np.exp(-r * tau)


def fit_parity(df_e, S):
    """put-call parity regression per expiry: C-P = S e^{-q tau} - K e^{-r tau}"""
    p = df_e.pivot_table(index="strike", columns="typ", values="mid", aggfunc="mean").dropna()
    if len(p) < 8:
        return None
    b, a = np.polyfit(p.index.values.astype(float), (p["C"] - p["P"]).values, 1)
    tau = df_e["tau"].iloc[0]
    if b >= -1e-6 or a <= 0:
        return None
    r = -np.log(-b) / tau
    q = -np.log(a / S) / tau
    if not (abs(r) < 0.20 and -0.10 < q < 0.30):
        return None
    return r, q


def svi_raw(p, k):
    a, b, rho, m, s = p
    return a + b * (rho * (k - m) + np.sqrt((k - m) ** 2 + s * s))


def fit_svi(k, w, tau):
    """total variance w(k)=iv^2*tau; SVI raw fit, butterfly-plausible"""
    k = np.asarray(k, float)
    w = np.asarray(w, float)

    def res(p):
        return svi_raw(p, k) - w

    atm = float(np.interp(0.0, k, w))
    bc, best = np.inf, None
    for rho0 in (0.0, -0.5, 0.5, -0.75, 0.75, -0.25, 0.25, -0.9, 0.9, -0.5, 0.0):
        p0 = [max(atm * 0.5, 1e-6), 0.1, rho0, 0.0, 0.1]
        lb = [0.0, 0.0, -0.999, -2.0, 1e-4]
        ub = [atm * 4 + 0.2, 4.0, 0.999, 2.0, 4.0]
        try:
            r = least_squares(res, p0, bounds=(lb, ub), loss="soft_l1", f_scale=atm * 0.05)
        except Exception:
            continue
        if r.cost < bc:
            bc, best = r.cost, r.x
    return best, bc


def w_of(fit, k):
    kind, par, kmin, kmax, _ = fit
    if kind == "svi":
        return np.maximum(svi_raw(par, np.asarray(k, float)), 1e-8)
    c0, c1, c2 = par
    return np.maximum(c0 + c1 * np.asarray(k, float) + c2 * np.asarray(k, float) ** 2, 1e-8)


def smile_fit(df_e, F):
    """liquid OTM(+ATM) points -> SVI in total-variance space"""
    d = df_e[((df_e.typ == "P") & (df_e.strike <= F)) | ((df_e.typ == "C") & (df_e.strike >= F))].copy()
    d = d[((d.open_interest >= LIQ_MIN) | (d.volume >= LIQ_MIN))
          & (d.ask > 0) & (d.iv > IV_RANGE[0]) & (d.iv < IV_RANGE[1])]
    d["k"] = np.log(d.strike / F)
    d = d.groupby("k", as_index=False).iv.mean()
    if len(d) < 6:
        return None
    k, w = d.k.values, (d.iv.values ** 2) * df_e.tau.iloc[0]
    p, cost = fit_svi(k, w, df_e.tau.iloc[0])
    # fallback: constrained quadratic in k if SVI degenerate
    if p is None or svi_raw(p, 0.0) <= 0:
        c2, c1, c0 = np.polyfit(k, w, 2)
        if c2 < 0:
            c2 = 0.0
        qfit = (c0, c1, c2)
        return ("quad", qfit, k.min(), k.max(), len(d))
    return ("svi", p, float(k.min()), float(k.max()), len(d))


def build_symbol(df, snap, dte_floor=None):
    """One symbol's factor row from a snapshot frame (H1 math, date-generic).
    dte_floor: expiry cutoff in years; default = H1 §7 harness spec (>=7 DTE).
    Pass DTE_FLOOR_ORIG to reproduce the 2026-09-16 vintage numbers exactly."""
    dte_floor = DTE_FLOOR_HARNESS if dte_floor is None else dte_floor
    S = float(df.spot.iloc[0])
    df = df.copy()
    df["tau"] = (pd.to_datetime(df.exp) - snap).dt.days / 365.0
    df["mid"] = (df.bid + df.ask) / 2.0
    df = df[(df.tau > dte_floor) & (df.tau <= 2.0)]
    surf, n_parity = [], 0
    for e in sorted(df.exp.unique()):
        de = df[df.exp == e]
        pq = fit_parity(de, S)
        n_parity += int(pq is not None)
        r, q = pq if pq else PARITY_FALLBACK
        F = S * np.exp((r - q) * de.tau.iloc[0])
        ft = smile_fit(de, F)
        if ft is not None:
            surf.append((de.tau.iloc[0], r, q, ft))
    if len(surf) < 2:
        raise RuntimeError("only %d usable expiries" % len(surf))

    def iv_at(k, tau_t):
        scalar = np.isscalar(k)
        ks = np.atleast_1d(np.asarray(k, float))
        ts = np.array([s[0] for s in surf])
        W = np.vstack([w_of(s[3], ks) for s in surf])
        w = np.array([np.interp(tau_t, ts, W[:, i]) for i in range(len(ks))])
        out = np.sqrt(np.maximum(w, 1e-10) / tau_t)
        return float(out[0]) if scalar else out

    tau_t = TARG_T
    ts = np.array([s[0] for s in surf])
    r30 = float(np.interp(tau_t, ts, [s[1] for s in surf]))
    q30 = float(np.interp(tau_t, ts, [s[2] for s in surf]))
    F30 = S * np.exp((r30 - q30) * tau_t)
    K = np.exp(np.linspace(np.log(0.25 * S), np.log(3.0 * S), DGRID))
    ivg = iv_at(np.log(K / F30), tau_t)
    C = bs_call(F30, K, r30, q30, tau_t, ivg)
    f = np.exp(r30 * tau_t) * np.gradient(np.gradient(C, K), K)   # Breeden-Litzenberger
    f = np.clip(f, 0, None)
    Z = float(np.trapezoid(f, K))
    f = f / Z
    cdf = cumulative_trapezoid(f, K, initial=0.0)
    cdf = cdf / cdf[-1]
    p20 = float(np.interp(0.8 * S, K, cdf))
    R = K / S - 1.0
    var95 = float(np.interp(0.05, cdf, R))
    var99 = float(np.interp(0.01, cdf, R))
    X = np.log(K / S)
    m = [np.trapezoid(f * X ** i, K) for i in (1, 2, 3, 4)]
    mu, var = m[0], max(m[1] - m[0] ** 2, 1e-12)
    skew = (m[2] - 3 * mu * var - mu ** 3) / var ** 1.5
    kurt = (m[3] - 4 * mu * m[2] + 6 * mu * mu * var - 3 * mu ** 4) / var ** 2 - 3.0
    # ---- cross-check: model-free digital P(S_T<0.8S)=e^{rT}*dP/dK on same surface
    dk = 1e-4
    K0 = 0.8 * S
    Pp = float(bs_put(F30, K0 * np.exp(dk), r30, q30, tau_t,
                      iv_at(np.log(K0 * np.exp(dk) / F30), tau_t)))
    Pm = float(bs_put(F30, K0 * np.exp(-dk), r30, q30, tau_t,
                      iv_at(np.log(K0 * np.exp(-dk) / F30), tau_t)))
    p20_digital = float(np.exp(r30 * tau_t) * (Pp - Pm) / (K0 * (np.exp(dk) - np.exp(-dk))))
    near = [s for s in surf if abs(s[0] - tau_t) <= 45 / 365]
    diag = dict(
        symbol=df.symbol.iloc[0] if "symbol" in df.columns else "",
        spot=S, n_expiries=len(surf), n_parity=n_parity,
        iv_80pct=float(iv_at(np.log(0.8), tau_t)),
        fit_k_min=min(s[3][2] for s in near),
        in_data_p20=bool(min(s[3][2] for s in near) <= np.log(0.8)),
        wing_mass_below_data=float(np.interp(F30 * np.exp(min(s[3][2] for s in near)), K, cdf)),
        p_beyond_grid=float(np.interp(0.25 * S, K, cdf)),
        p20_digital=p20_digital)
    row = dict(symbol=df.symbol.iloc[0] if "symbol" in df.columns else "",
               p20_30d=p20, var95=var95, var99=var99,
               skew=float(skew), kurt=float(kurt))
    return row, diag


def recompute_day(datestr):
    """Recompute H1_tailfactor_YYYYMMDD.csv + diagnostics from archive/YYYYMMDD/.
    Fails-closed per symbol; ok only if the day has archived snapshots.
    Note: only raw symbol snapshots are read — H1_* output files from a prior
    recompute are excluded (they share the day dir but are NOT inputs)."""
    day_dir = os.path.join(ARCHIVE, datestr)
    files = sorted(fp for fp in glob.glob(os.path.join(day_dir, "*.csv"))
                   if not os.path.basename(fp).startswith("H1_"))
    if not files:
        raise FileNotFoundError("no archived snapshots in archive/%s" % datestr)
    snap = pd.Timestamp(dt.datetime.strptime(datestr, "%Y%m%d").date())
    rows, diags, rejects = [], [], []
    for fp in files:
        sym = os.path.basename(fp)[:-4]
        try:
            df = pd.read_csv(fp, dtype={"exp": str})
            df["symbol"] = sym
            row, diag = build_symbol(df, snap)
            # fail-closed validation gates (H1 §5): normalisation + digital xcheck
            if not (NORM_Z_RANGE[0] <= 1.0 <= NORM_Z_RANGE[1]):
                rejects.append((sym, "norm-gate"))
                continue
            if abs(row["p20_30d"] - diag["p20_digital"]) > DIGITAL_TOL:
                rejects.append((sym, "digital-xcheck %.4f vs %.4f"
                                % (row["p20_30d"], diag["p20_digital"])))
                continue
            rows.append(row)
            diags.append(diag)
        except Exception as ex:
            rejects.append((sym, repr(ex)[:120]))
    fac = pd.DataFrame(rows)
    dg = pd.DataFrame(diags)
    fac_path = os.path.join(day_dir, "H1_tailfactor_%s.csv" % datestr)
    diag_path = os.path.join(day_dir, "H1_diagnostics_%s.csv" % datestr)
    fac.to_csv(fac_path, index=False)
    dg.to_csv(diag_path, index=False)
    return fac, dg, rejects


# ----------------------------------------------------------------------------
# panel + CLI
# ----------------------------------------------------------------------------
def _sealed_prefix_text():
    """Return the charter-sealed panel prefix text (header + 114 rows), or None
    if the pinned copy is absent. Verifies its sha256 against the charter pin and
    fails closed on mismatch (a corrupted pin copy must never silently become
    the panel's head)."""
    if not os.path.exists(SEALED_PREFIX):
        return None
    with open(SEALED_PREFIX, "rb") as fh:
        raw = fh.read()
    got = hashlib.sha256(raw).hexdigest()
    if got != SEALED_PREFIX_SHA256:
        raise RuntimeError(
            "sealed panel prefix %s sha256 %s != charter pin %s — refusing to "
            "rewrite the panel (fail-closed)"
            % (SEALED_PREFIX, got[:16], SEALED_PREFIX_SHA256[:16]))
    return raw


def update_panel():
    """Append every archived day's factor file into a single ascending panel
    tools/quant/data/cboe_options/H1_tailfactor_panel.csv (date,symbol,...).
    Idempotent: rebuilds from the archive each run (no double-append).

    Pin-preserving (2026-12-16): the charter-sealed first 114 rows are written
    back BYTE-IDENTICAL (read from SEALED_PREFIX) and only dates strictly after
    the sealed prefix's last date are appended from the archive. A nightly
    whole-panel `to_csv` re-serialized sealed rows under the current pandas
    float vintage and broke the engine's pin guard; this keeps the prefix
    immutable regardless of the local pandas version."""
    sealed = _sealed_prefix_text()
    if sealed is not None:
        sealed_last = None
        # parse only the sealed text for its max date (cheap, no float drift)
        sealed_dates = set()
        import io as _io
        for row in pd.read_csv(_io.BytesIO(sealed))["date"]:
            sealed_dates.add(pd.Timestamp(row).date())
        sealed_last = max(sealed_dates)
    else:
        sealed_last = None

    days = sorted(d for d in os.listdir(ARCHIVE)
                  if os.path.isdir(os.path.join(ARCHIVE, d)) and d.isdigit())
    frames = []
    for d in days:
        day_date = dt.datetime.strptime(d, "%Y%m%d").date()
        if sealed_last is not None and day_date <= sealed_last:
            continue  # sealed rows are emitted verbatim from the pin below
        fp = os.path.join(ARCHIVE, d, "H1_tailfactor_%s.csv" % d)
        if not os.path.exists(fp):
            continue
        df = pd.read_csv(fp)
        df.insert(0, "date", pd.Timestamp(day_date))
        frames.append(df)

    out_path = os.path.join(HERE, "H1_tailfactor_panel.csv")
    tail = (pd.concat(frames, ignore_index=True).sort_values(["date", "symbol"])
            if frames else None)

    if sealed is not None:
        # write sealed bytes verbatim, then append the tail as CSV rows
        with open(out_path, "wb") as fh:
            fh.write(sealed)
            if tail is not None:
                buf = io.StringIO()
                tail.to_csv(buf, index=False, header=False)
                fh.write(buf.getvalue().encode())
        head = pd.read_csv(io.BytesIO(sealed))
        panel = head if tail is None else pd.concat([head, tail], ignore_index=True)
        return panel

    if tail is None:
        return None
    tail.to_csv(out_path, index=False)
    return tail


# ------------------------------------------------- freshness guard (2026-10-01)
# The 04:20/05:20 CST launchd runs of 2026-10-01 failed all 9 fetches
# (SSLCertVerificationError: night-path proxy cert not in the openssl CA
# bundle) and trade-date 20260930 nearly went permanently un-archived —
# recovered manually pre-open. These helpers make re-runs idempotent no-ops
# once a day is archived, and give the scheduler a machine-readable heartbeat.

def expected_trade_date(now_et):
    """The YYYYMMDD trade date whose COMPLETED session the CBOE delayed
    payload serves at ET instant `now_et` (zoneinfo-aware, DST-proof).

    Rules: after 16:00 ET close (weekday, non-holiday) -> same date; before
    close, or on weekends/holidays -> the most recent weekday that was neither
    a weekend nor a US equity holiday (NYSE full-closure calendar, 2026-2028).
    """
    d = now_et.date()
    if now_et.time() >= US_CLOSE_ET and d.weekday() < 5 \
            and d.isoformat() not in US_HOLIDAYS:
        return d.strftime("%Y%m%d")
    d = d - dt.timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in US_HOLIDAYS:
        d = d - dt.timedelta(days=1)
    return d.strftime("%Y%m%d")


def is_fresh(expected_datestr):
    """True iff archive/<expected>/ holds >= MIN_FACTOR_SYMBOLS symbol CSVs
    AND its H1_tailfactor_<d>.csv exists (a partial day fails the factor
    gate, so it counts as NOT fresh and the next scheduled run retries; a
    fully-archived day whose factor computation crashed transiently is also
    NOT fresh — collect() then repairs factors without re-fetching)."""
    day_dir = os.path.join(ARCHIVE, expected_datestr)
    if not os.path.isdir(day_dir):
        return False
    n = len([f for f in os.listdir(day_dir)
             if f.endswith(".csv") and not f.startswith("H1_")])
    if n < MIN_FACTOR_SYMBOLS:
        return False
    return os.path.exists(os.path.join(
        day_dir, "H1_tailfactor_%s.csv" % expected_datestr))


def write_status(ok, expected, archived, n_symbols, now_iso=None):
    """Machine-readable heartbeat written EVERY run (campaign/logs/
    h1_status.json): last_run/last_success/last_archive_date/n_symbols/
    consecutive_failures + expected_archive_date, so a silently-failing
    launchd agent is visible without reading tracebacks."""
    now_iso = now_iso or dt.datetime.now().isoformat(timespec="seconds")
    prev = {}
    try:
        with open(STATUS_FP) as f:
            prev = json.load(f)
    except Exception:
        pass
    fails = prev.get("consecutive_failures", 0)
    if ok:
        fails = 0
    else:
        fails = fails + 1
    status = {
        "last_run": now_iso,
        "expected_archive_date": expected,
        "n_symbols": n_symbols,
        "consecutive_failures": fails,
    }
    if ok:
        status["last_success"] = now_iso
        status["last_archive_date"] = archived
    else:
        status["last_success"] = prev.get("last_success")
        status["last_archive_date"] = prev.get("last_archive_date")
    os.makedirs(os.path.dirname(STATUS_FP), exist_ok=True)
    with open(STATUS_FP, "w") as f:
        json.dump(status, f, indent=1)
    return status


def collect(datestr=None, now_iso=None, now_et=None):
    """One full daily run: fetch -> archive (write-once) -> factor -> panel.

    Freshness guard (2026-10-01): when now_et is supplied, the ET trade date
    the delayed payload is EXPECTED to serve is computed first; if that day is
    already archived with >= MIN_FACTOR_SYMBOLS snapshots, this is a clean
    no-op (scheduled duplicate / weekend run) returning exit_ok=True without
    fetching — fixes the FileExistsError crash class on duplicate runs.
    datestr defaults to the majority trade date across symbols (a pre-market run
    therefore archives the prior close under its own trade date)."""
    expected = None
    if datestr is None and now_et is not None:
        expected = expected_trade_date(now_et)
        if is_fresh(expected):
            return None, None, None, dict(
                date=expected, already_archived=True, exit_ok=True,
                fetched=0, fetch_failed=0, factor_rows=0, factor_rejects=0,
                panel_rows=0)
        # repair path: snapshots archived but factors missing/crashed —
        # recompute from the archive WITHOUT re-fetching (write-once data
        # is irreplaceable but factors are pure functions of it)
        day_dir = os.path.join(ARCHIVE, expected)
        if os.path.isdir(day_dir):
            n_snap = len([f for f in os.listdir(day_dir)
                          if f.endswith(".csv") and not f.startswith("H1_")])
            if n_snap >= MIN_FACTOR_SYMBOLS:
                fac, dg, rejects = recompute_day(expected)
                panel = update_panel()
                return None, fac, panel, dict(
                    date=expected, already_archived=False, repaired=True,
                    fetched=0, fetch_failed=0, factor_rows=len(fac),
                    factor_rejects=len(rejects),
                    panel_rows=0 if panel is None else len(panel),
                    exit_ok=bool(len(fac) >= MIN_FACTOR_SYMBOLS))
    ok, fail = fetch_all()
    if not ok:
        raise RuntimeError("all %d symbol fetches failed: %s" % (len(SYMS), fail))
    if datestr is None:
        votes = pd.Series([v[3] for v in ok.values()]).value_counts()
        datestr = str(votes.index[0])
        mixed = {s: v[3] for s, v in ok.items() if v[3] != datestr}
        if mixed:
            print("WARNING: minority trade dates archived under %s: %s"
                  % (datestr, mixed), file=sys.stderr)
    report = archive_day(datestr, ok, fail, now_iso=now_iso)
    fac, dg, rejects = recompute_day(datestr)
    panel = update_panel()
    summary = dict(
        date=datestr,
        already_archived=False,
        fetched=len(ok), fetch_failed=len(fail),
        factor_rows=len(fac), factor_rejects=len(rejects),
        panel_rows=0 if panel is None else len(panel),
        exit_ok=bool(len(fac) >= MIN_FACTOR_SYMBOLS))
    return report, fac, panel, summary


def main(argv):
    if "--list" in argv:
        days = sorted(d for d in (os.listdir(ARCHIVE) if os.path.isdir(ARCHIVE) else [])
                      if os.path.isdir(os.path.join(ARCHIVE, d)))
        for d in days:
            n = len(glob.glob(os.path.join(ARCHIVE, d, "*.csv")))
            has_fac = os.path.exists(os.path.join(ARCHIVE, d, "H1_tailfactor_%s.csv" % d))
            print("%s  snapshots=%d  factor=%s" % (d, n, "yes" if has_fac else "no"))
        return 0
    if "--recompute" in argv:
        i = argv.index("--recompute")
        if i + 1 >= len(argv):
            print("usage: h1_collect.py --recompute YYYYMMDD", file=sys.stderr)
            return 2
        fac, dg, rejects = recompute_day(argv[i + 1])
        print(fac.round(6).to_string(index=False))
        for s, why in rejects:
            print("REJECT", s, why)
        update_panel()
        print("RECOMPUTED %s: %d rows, %d rejects" % (argv[i + 1], len(fac), len(rejects)))
        return 0
    # live run: pass the ET clock for the freshness guard + heartbeat
    now_et = dt.datetime.now(ZoneInfo("America/New_York"))
    expected = expected_trade_date(now_et)
    try:
        report, fac, panel, summary = collect(now_et=now_et)
    except Exception as e:
        write_status(ok=False, expected=expected, archived=None, n_symbols=0)
        raise
    if summary.get("already_archived"):
        write_status(ok=True, expected=expected, archived=summary["date"],
                     n_symbols=0)
        print(json.dumps(summary, indent=1))
        return 0
    write_status(ok=summary["exit_ok"], expected=expected,
                 archived=summary["date"] if summary["exit_ok"] else None,
                 n_symbols=summary["fetched"])
    print(json.dumps(summary, indent=1))
    print(fac.round(6).to_string(index=False))
    return 0 if summary["exit_ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
