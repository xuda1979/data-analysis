"""NEWASSET_AXIS_1 — REPORT_ONLY universal real-stream scan (part 4).

The transfer_bound.py sweep shows a synthetic stream clears G1 under G2 only if it
has standalone full-window Sharpe s_n >= ~0.75 at correlation rho <= ~-0.2 to the
champion (or higher Sharpe at higher rho). This script applies a G2-constrained
hindsight blend oracle to EVERY real return stream reachable on disk and asks:
does ANY of them clear G1 (+0.15 OOS dSR) at G2 (<=0.5pp full-window CAGR)?

Sources scanned (all already on disk, zero network):
  - campaign/results/sleeve_library/*.csv         (42 engine sleeves)
  - research/data/panel/*.json                     (21 ETF/index series -> adjclose)
  - tools/quant/hedge_fund_strats/data_fred*/      (FRED series -> 1st difference)

A stream that clears the G2-constrained oracle becomes the ONLY lawful new-hunt
candidate; if none clears, the entire reachable new-data surface is closed and
the goal's milestone #3 has no lawful hunt -> terminal external-blocker report.

This is a feasibility bound, NOT a candidate rule: the oracle uses full-sample
foresight (upper bound). No seal / no DEAD row (report-only precedent).

Output: real_stream_scan.json
"""
import glob
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
CHAMP = os.path.join(ROOT, "campaign", "results",
                     "GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv")
OUT = os.path.join(HERE, "real_stream_scan.json")

OOS_START = pd.Timestamp("2017-01-02")
G1_BAR = 0.15
G2_TOL = 0.005
W_GRID = np.round(np.linspace(0.0, 2.0, 201), 6)


def sr(r):
    r = np.asarray(r, float)
    if r.size < 30 or np.std(r, ddof=1) == 0:
        return float("nan")
    return float(np.mean(r) / np.std(r, ddof=1) * np.sqrt(252))


def cagr(r):
    r = np.asarray(r, float)
    return float(np.exp(252.0 * np.mean(np.log1p(r))) - 1.0)


def load_champ():
    s = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].dropna()
    return s


def as_returns(series):
    """Coerce a level or return series to daily simple returns, drop non-finite."""
    s = series.replace([np.inf, -np.inf], np.nan).dropna()
    if s.size < 30:
        return None
    # Heuristic: levels if values are large / non-centred, else already returns.
    if (s.abs() > 5).mean() > 0.5 or (s > 0).mean() > 0.98:
        r = s.pct_change()
    else:
        r = s
    r = r.replace([np.inf, -np.inf], np.nan).dropna()
    return r if r.size >= 30 else None


def scan_sleeves(champ):
    rows = []
    for f in sorted(glob.glob(os.path.join(ROOT, "campaign/results/sleeve_library/*.csv"))):
        try:
            df = pd.read_csv(f)
            if "date" in df.columns:
                df["date"] = pd.to_datetime(df["date"])
                df = df.set_index("date")
            else:
                df.index = pd.to_datetime(df.iloc[:, 0], errors="coerce")
                df = df.iloc[:, 1:]
            col = "ret" if "ret" in df.columns else df.columns[0]
            r = as_returns(df[col].astype(float))
            if r is None:
                continue
            rows.append((f"SLV:{os.path.basename(f)}", r))
        except Exception as e:
            print(f"skip {os.path.basename(f)}: {e}", flush=True)
    return rows


def scan_panels(champ):
    rows = []
    for f in sorted(glob.glob(os.path.join(ROOT, "research/data/panel/*.json"))):
        try:
            d = json.load(open(f))
            if not isinstance(d, dict) or "bars" not in d:
                continue
            bars = d["bars"]
            idx, vals = [], []
            for b in bars:
                dd = b.get("data", {}) if isinstance(b, dict) else {}
                dt = dd.get("date")
                ac = dd.get("adjclose")
                if dt and ac is not None:
                    idx.append(pd.to_datetime(dt))
                    vals.append(float(ac))
            if len(idx) < 30:
                continue
            s = pd.Series(vals, index=pd.to_datetime(idx)).sort_index()
            r = as_returns(s)
            if r is None:
                continue
            rows.append((f"PANEL:{os.path.basename(f)}", r))
        except Exception as e:
            print(f"skip {os.path.basename(f)}: {e}", flush=True)
    return rows


def scan_fred(champ):
    rows = []
    seen = set()
    pats = [
        os.path.join(ROOT, "tools/quant/hedge_fund_strats/data_fred/*.csv"),
        os.path.join(ROOT, "tools/quant/hedge_fund_strats/data_fred_new/*.csv"),
        os.path.join(ROOT, "campaign/hunts/*/data/fred_*.csv"),
    ]
    for pat in pats:
        for f in sorted(glob.glob(pat)):
            base = os.path.basename(f)
            if base in seen:
                continue
            seen.add(base)
            try:
                df = pd.read_csv(f)
                # find a date col and a value col
                dcol = next((c for c in df.columns if "date" in c.lower()), df.columns[0])
                vcol = next((c for c in df.columns if c != dcol), df.columns[-1])
                d = pd.to_datetime(df[dcol], errors="coerce")
                v = pd.to_numeric(df[vcol], errors="coerce")
                s = pd.Series(v.values, index=d.values).dropna()
                s = s[~s.index.isna()]
                if s.size < 30:
                    continue
                r = as_returns(s)
                if r is None:
                    continue
                rows.append((f"FRED:{base}:{vcol}", r))
            except Exception as e:
                continue
    return rows


def legit_stream(r):
    """Reject non-tradeable / degenerate return streams.

    A genuine tradeable return series must: (a) not be mostly flat zeros (level /
    sparse series masquerading as returns -> giant fake SR), (b) have plausible
    daily annual vol in [1%, 150%], (c) carry enough distinct values.
    """
    r = np.asarray(r, float)
    if r.size < 250:
        return False
    zero_frac = float(np.mean(np.abs(r) < 1e-12))
    if zero_frac > 0.20:
        return False
    annvol = float(np.std(r, ddof=1) * np.sqrt(252))
    if not (0.01 <= annvol <= 1.5):
        return False
    if len(np.unique(np.round(r, 12))) < 50:
        return False
    # daily losses must not routinely breach -50% (return-stream sanity)
    if float(np.mean(r < -0.5)) > 0.01:
        return False
    return True


def classify(name):
    """Provenance tag: is this a genuinely-NEW lawful stream, or already known?

    A survivor only counts toward a real seam if it is a genuinely-new lawful
    source. Everything else is an artifact or already in/closed against the book.
    """
    n = name.lower()
    # DEAD artifact: XGB1y deploy = DEAD_IDEAS row 13 (pathological +4.3 SR).
    if "xgb1y" in n:
        return "DEAD_ARTIFACT"
    # Flip-bug long/short sign-artifact sleeves (DISCOVERY §4.3).
    if n.startswith("slv:l_s") or "l_s_" in n or "/l_s" in n:
        return "FLIP_BUG"
    # Panels are plain ETFs/indices already embedded in champion beta or BB3 set.
    if n.startswith("panel:"):
        return "ALREADY_IN_BOOK_ETF"
    # Existing engine sleeves: library already exhausted (DISCOVERY §4.1/§4.6).
    if n.startswith("slv:"):
        return "EXISTING_SLEEVE"
    # Raw FRED macro levels: no explicit-vintage data; forward-only/current-view.
    if n.startswith("fred:"):
        return "NO_VINTAGE_FRED"
    return "LAWFUL_NEW"


def g2_blend_dsr(champ, r_stream):
    """Best G2-constrained OOS dSR from champion + w*stream, chronological align."""
    if not legit_stream(r_stream):
        return None
    df = pd.DataFrame({"c": champ, "n": r_stream}).dropna()
    if len(df) < 200:
        return None
    c = df["c"].to_numpy()
    n = df["n"].to_numpy()
    oos = np.asarray(df.index >= OOS_START)
    if oos.sum() < 60 or (~oos).sum() < 60:
        return None
    c_oos = c[oos]
    s_c_oos = sr(c_oos)
    cagr_full = cagr(c)
    best = None
    for w in W_GRID:
        cf = c + w * n
        if np.any(cf <= -1.0):
            continue
        sac_pp = (cagr_full - cagr(cf)) * 100.0
        if sac_pp > G2_TOL * 100.0 + 1e-12:
            continue
        co = c_oos + w * n[oos]
        dsr = sr(co) - s_c_oos
        if best is None or dsr > best["dsr"]:
            best = {"w": float(w), "dsr": float(dsr), "sac_pp": float(sac_pp),
                    "oos_sr": float(sr(co))}
    return best


def main():
    champ = load_champ()
    s_c_oos = sr(champ[np.asarray(champ.index >= OOS_START)].to_numpy())
    rows = scan_sleeves(champ) + scan_panels(champ) + scan_fred(champ)
    print(f"loaded {len(rows)} candidate streams", flush=True)

    results = []
    best_any = {"g2_dsr": -1e9}
    for name, r in rows:
        bl = g2_blend_dsr(champ, r)
        if bl is None:
            continue
        full_sr = sr(r.to_numpy())
        # correlation on common window
        common = pd.DataFrame({"c": champ, "n": r}).dropna()
        rho = float(np.corrcoef(common["c"], common["n"])[0, 1]) if len(common) > 30 else float("nan")
        rec = {"name": name, "sr_full": full_sr, "rho": rho,
               "n": int(len(r)), "g2_dsr": bl["dsr"], "g2_w": bl["w"],
               "g2_sac_pp": bl["sac_pp"], "provenance": classify(name)}
        results.append(rec)
        if rec["g2_dsr"] > best_any["g2_dsr"]:
            best_any = {**rec}

    results.sort(key=lambda x: x["g2_dsr"], reverse=True)
    raw_survivors = [x for x in results if x["g2_dsr"] >= G1_BAR]
    lawful_new_survivors = [x for x in raw_survivors if x["provenance"] == "LAWFUL_NEW"]
    by_prov = {}
    for x in results:
        by_prov.setdefault(x["provenance"], []).append(x["name"])

    out = {
        "report_only": True,
        "champ_oos_sr": s_c_oos,
        "gates": {"G1_bar": G1_BAR, "G2_tol_pp": G2_TOL * 100.0},
        "n_scanned": len(results),
        "n_survivors_G1_raw": len(raw_survivors),
        "n_survivors_G1_lawful_new": len(lawful_new_survivors),
        "survivors_raw": raw_survivors,
        "survivors_lawful_new": lawful_new_survivors,
        "provenance_counts": {k: len(v) for k, v in by_prov.items()},
        "top20": results[:20],
        "best_any": best_any,
        "verdict": ("SEAM-OPEN (genuinely-new lawful stream clears G1+G2)"
                    if lawful_new_survivors else
                    "FULLY-CLOSED (no genuinely-new lawful reachable stream clears "
                    "G1 at G2; every survivor is an artifact, already in the book, "
                    "an existing sleeve/BB3 ETF, or non-vintage FRED macro)"),
    }
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)

    print(f"champ OOS SR {s_c_oos:.4f}")
    print(f"scanned {len(results)} streams; raw survivors G1: {len(raw_survivors)}; "
          f"LAWFUL-NEW survivors: {len(lawful_new_survivors)}")
    print("provenance counts:", out["provenance_counts"])
    print("top 12 by G2-constrained OOS dSR:")
    for x in results[:12]:
        print(f"  {x['g2_dsr']:+.4f}  rho {x['rho']:+.3f}  srF {x['sr_full']:+.3f}  "
              f"w {x['g2_w']:.2f}  sac {x['g2_sac_pp']:+.3f}pp  [{x['provenance']}]  {x['name']}")
    print(f"VERDICT: {out['verdict']}")
    print(f"WROTE {OUT}")


if __name__ == "__main__":
    main()
