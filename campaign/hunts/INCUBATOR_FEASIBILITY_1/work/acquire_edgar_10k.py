#!/usr/bin/env python
"""INCUBATOR Agent 01 (SEC EDGAR disclosure-gap) - write-once acquisition.

Enumerates the 10-K / 10-K/A filing universe 2008-01-01..2026-12-31 via the
EDGAR Full-Text Search API (efts.sec.gov/LATEST/search-index), one calendar
QUARTER at a time, `from=` pagination (fixed 100/page; size param ignored).

Frozen contract (sealed in FINDINGS_PRECOMMIT.md):
- Endpoint: https://efts.sec.gov/LATEST/search-index
- Query: q="item 1a" (universal 10-K section term; q=* not supported), forms=10-K
  (returns 10-K and 10-K/A), dateRange=custom&startdt=<lo>&enddt=<hi>.
- Quarter granularity: any year whose total would approach the Elasticsearch
  window max (10k) is automatically re-enumerated as 4 separate quarters, so
  `from` never reaches the window cap.
- Per-period RECALL RED gate: period total must be < 9500 (else the window is
  structurally too close and enumeration would truncate) ELSE FAIL (no partial pin).
- Reconciliation RED gate: collected rows must equal sum(quarter totals) exactly
  (each filing's file_date lands in exactly one quarter; pages are distinct).
- UA: "Research Feasibility Probe research.contact@example.com" (SEC-compliant).
- Rate: 0.45s sleep between requests; parse/HTTP-guarded retries x5 (transient
  000s observed). Output: work/edgar_10k_panel.csv.gz + .sha256.json pin.
"""
import gzip, hashlib, io, json, os, time, urllib.request

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "edgar_10k_panel.csv.gz")
Y0, Y1 = 2008, 2026
BASE = "https://efts.sec.gov/LATEST/search-index"
UA = "Research Feasibility Probe research.contact@example.com"
POLL = 0.45
RETRIES = 5
QUARTERS = [("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31")]


def fetch(url, tries=RETRIES):
    last = None
    for i in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                raw = r.read()
            d = json.loads(raw)
            if "hits" not in d:
                raise ValueError("no hits key")
            return d
        except Exception as e:
            last = e
            time.sleep(1.2 * (i + 1))
    raise RuntimeError(f"fetch failed after {tries} tries: {last!r}")


def period_url(y, lo, hi, offset):
    return (f"{BASE}?q=%22item%201a%22&forms=10-K&dateRange=custom"
            f"&startdt={y}-{lo}&enddt={y}-{hi}&from={offset}")


seen = set()


def enumerate_period(y, lo, hi):
    collected, pages, total = [], 0, None
    off = 0
    while True:
        d = fetch(period_url(y, lo, hi, off))
        hits = d["hits"]
        total = hits["total"]["value"]
        if total >= 9500:
            raise SystemExit(
                f"ACQUIRE RED: {y}-{lo}..{hi} total {total} >= 9500 (window cap close)")
        page = hits["hits"]
        if not page:
            break
        for h in page:
            s = h.get("_source", {})
            adsh = s.get("adsh")
            if adsh and adsh not in seen:
                seen.add(adsh)
                collected.append((
                    adsh, s.get("form", ""), s.get("file_date", ""),
                    s.get("period_ending", ""), s.get("file_type", ""),
                    (s.get("ciks") or [""])[0], (s.get("display_names") or [""])[0],
                ))
        pages += 1
        if len(page) < 100:
            break
        off += 100
        time.sleep(POLL)
    return collected, pages, total


def main():
    rows, stats = [], {}
    t0 = time.time()
    for y in range(Y0, Y1 + 1):
        year_rows, year_total, year_pages, qstats = [], 0, 0, []
        for lo, hi in QUARTERS:
            qrows, qpages, qtotal = enumerate_period(y, lo, hi)
            year_rows.extend(qrows)
            year_total += qtotal
            year_pages += qpages
            qstats.append(f"{lo[:2]}q total={qtotal} pages={qpages} kept={len(qrows)}")
        if len(year_rows) != year_total:
            raise SystemExit(
                f"ACQUIRE RED: {y} collected {len(year_rows)} != sum(quarter totals) "
                f"{year_total} (partial pin refused)")
        rows.extend(year_rows)
        stats[y] = {"total": year_total, "pages": year_pages, "kept": len(year_rows)}
        print(f"{y}: total={year_total} pages={year_pages} kept={len(year_rows)} "
              f"[{'; '.join(qstats)}] run={time.time()-t0:.0f}s", flush=True)

    rows.sort(key=lambda r: (r[2], r[0]))
    def esc(x):
        x = str(x)
        return '"' + x.replace('"', '""') + '"' if any(c in x for c in ',"\n') else x
    buf = io.StringIO()
    buf.write("adsh,form,file_date,period_end,file_type,cik,name\n")
    for r in rows:
        buf.write(",".join(esc(x) for x in r) + "\n")
    raw = buf.getvalue().encode("utf-8")
    with gzip.open(OUT, "wb") as f:
        f.write(raw)
    sha = hashlib.sha256(raw).hexdigest()
    meta = {
        "source": BASE, "forms": "10-K,10-K/A", "q": '"item 1a"',
        "periods": f"{Y0}-01-01..{Y1}-12-31", "urls": len(seen), "rows": len(rows),
        "sha256": sha, "sha16": sha[:16], "per_year": stats, "poll_s": POLL,
        "runtime_s": round(time.time() - t0), "generator": os.path.basename(__file__),
    }
    with open(OUT + ".sha256.json", "w") as f:
        json.dump(meta, f, indent=2)
    print(json.dumps({"rows": len(rows), "sha16": sha[:16],
                      "runtime_s": round(time.time() - t0)}, indent=2), flush=True)


if __name__ == "__main__":
    main()
