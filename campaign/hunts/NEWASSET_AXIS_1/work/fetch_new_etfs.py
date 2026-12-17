"""NEWASSET_AXIS_1 — REPORT_ONLY reachability probe (part 1: fetch).

Fetch a DISJOINT new-asset-class ETF universe via the keyless Yahoo v8 chart
path (world_trader.sources.eod.daily). None of these tickers are champion
sleeves nor in the FRONTIER_BOUNDS_3 20-ETF set. Purpose: determine whether a
genuinely new *asset class* axis (convertibles, loans, EM/muni/local debt,
factor/sector/commodity/FX breadth) has the reachability to clear the sealed
gate family G1(OOS dSR>=+0.15)@G2(<=0.5pp CAGR), BEFORE spending a sealed hunt.

Output: new_etf_panel.json  {symbol: {dates:[...], adjclose:[...], first,last,n}}
No candidate weights, no gate statistic on a tradeable rule (report-only).
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")))
from world_trader.sources import eod
from world_trader.store import Store
from world_trader.transport import JsonClient

START = "2008-01-01"
END = "2026-08-31"

# Disjoint from champ sleeves (brwt/C5ng/C5ngsum) and from BB3 20-ETF set.
SYMS = [
    # intl / EM equity breadth
    "FXI", "EWT", "EWZ", "EWW", "ILF", "EZA", "EWA", "EPI", "EWY", "EWG",
    # US sectors
    "XLE", "XLF", "XLK", "XLU", "XLV", "XLI", "XLP", "XLY", "XLB", "XME", "XBI",
    # commodity breadth
    "GSG", "USO", "UNG", "DBA",
    # currencies
    "FXE", "FXY", "FXA", "FXB", "FXF",
    # new debt classes
    "EMB", "PCY", "EMLC", "MUB", "JNK", "AGG", "BND",
    # mlp / infra / reit
    "AMLP", "IGF", "VNQ", "REM",
]

OUT = os.path.join(os.path.dirname(__file__), "new_etf_panel.json")


def main():
    cl = JsonClient(Store(":memory:"), offline=False, timeout=40, attempts=3)
    panel = {}
    for s in SYMS:
        try:
            recs = eod.daily(cl, s, start=START, end=END)
        except Exception as e:  # transient network; record and skip
            print(f"{s}: FETCH_FAIL {e}", flush=True)
            continue
        bars = {}
        for r in recs:
            if r.dataset != "daily_bars":
                continue
            d = r.data.get("date")
            c = r.data.get("adjclose")
            if d and c is not None:
                bars[d] = float(c)
        dates = sorted(bars)
        if not dates:
            print(f"{s}: EMPTY", flush=True)
            continue
        panel[s] = {
            "dates": dates,
            "adjclose": [bars[d] for d in dates],
            "first": dates[0],
            "last": dates[-1],
            "n": len(dates),
        }
        print(f"{s}: n={len(dates)} {dates[0]}..{dates[-1]}", flush=True)
        time.sleep(0.3)
    with open(OUT, "w") as f:
        json.dump(panel, f)
    print(f"WROTE {OUT} ({len(panel)} symbols)")


if __name__ == "__main__":
    main()
