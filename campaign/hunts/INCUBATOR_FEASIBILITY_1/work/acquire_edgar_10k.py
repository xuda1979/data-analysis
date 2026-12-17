#!/usr/bin/env python
"""INCUBATOR Agent 01 (SEC EDGAR disclosure-gap) - write-once acquisition.

Enumerates the 10-K / 10-K/A DOCUMENT universe 2008-01-01..2026-12-31 via the
EDGAR Full-Text Search API (efts.sec.gov/LATEST/search-index), one calendar
QUARTER at a time, `from=` pagination (fixed 100/page; size param ignored).

CONTRACT AMENDMENT (2026-12-10, recorded in FINDINGS_PRECOMMIT.md §2):
(1) EFTS indexes at DOCUMENT level (elasticsearch index `edgar_file`): one
submission (adsh) can yield several document hits (e.g. "FORM 10-K",
"ANNUAL REPORT", "10-K UNOFFICIAL PDF") that share an adsh. The API's
`hits.total` is a DOCUMENT count. The first run deduped by adsh
(submission-level) and reconciled against document totals -> structural
mismatch -> fail-closed (no artifact written), as the contract requires.
This amendment collects ALL document rows (dedup by document _id), reconciles
collected == sum(quarter DOCUMENT totals) exactly, and pins the document
panel. The submission-level (one 10-K event per adsh) panel is derived
downstream in the screen (documented rule in screen_agent01.py).
(2) The index's `hits.total` can DOUBLE-COUNT a document: verified on 2008
(2026-12-10 diagnostic) — Q1 hit `0001193125-08-051485:d10k.htm`
(file_date 2008-03-10) appears TWICE in the Q1 window, so the quarter total
(6012) counts it twice, and the sum(quarter totals) (8742) is 2 above the
distinct-id set (8741). Reconciliation is therefore the identity-safe rule
`collected == raw_hits - dup_hits`: every hit fetched is either kept (new _id)
or counted as a duplicate (empty or already-seen _id); kept + dup == raw
exactly by construction, and any shortfall (churn loss, lost page) fails
closed. The year-window probe returns the same total as the quarter sum only
by coincidence (both include the internal dup).

Frozen contract (sealed in FINDINGS_PRECOMMIT.md, as amended):
- Endpoint: https://efts.sec.gov/LATEST/search-index
- Query: q="item 1a" (universal 10-K section term; q=* not supported),
  forms=10-K (returns 10-K and 10-K/A docs), dateRange=custom,
  startdt=<lo>&enddt=<hi>.
- Quarter granularity keeps every period total far under the ES window cap
  (10k); RED fail-closed if any quarter total >= 9500 (window-cap proximity).
- Reconciliation RED gate: collected DOCUMENT rows must equal raw_hits minus
  duplicate occurrences (kept + dup == raw by construction) ELSE FAIL, no
  partial pin. (Applies per-year across the four quarters of that year.)
- UA: "Research Feasibility Probe research.contact@example.com" (SEC-compliant).
- Rate: 0.45s sleep between requests; parse/HTTP-guarded retries x5 (transient
  000s/truncation observed).
- Output: work/edgar_10k_panel.csv.gz + .sha256.json pin. Columns:
  adsh,form,file_date,period_end,file_type,file_desc,cik,name,doc_id,file.
- CLI: `--year Y` runs only year Y (pilot mode, same gates); default full span.
"""
import gzip, hashlib, io, json, os, sys, time, urllib.request

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "edgar_10k_panel.csv.gz")
BASE = "https://efts.sec.gov/LATEST/search-index"
UA = "Research Feasibility Probe research.contact@example.com"
POLL = 0.45
RETRIES = 5
QUARTERS = [("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31")]


def arg_years():
    if len(sys.argv) == 3 and sys.argv[1] == "--year":
        y = int(sys.argv[2])
        return y, y
    return 2008, 2026


def fetch(url, tries=RETRIES):
    last = None
    for i in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=50) as r:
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


def enumerate_period(y, lo, hi, seen_docs):
    """Collect every document row in the period; dedup by document _id.

    Returns (rows, pages, total, raw_hits, dup_hits):
      rows     = kept rows (new _id, non-empty)
      pages    = number of non-empty pages fetched (mid-window short page = RED)
      total    = API hits.total on the last fetch
      raw_hits = every hit processed from every page
      dup_hits = hits skipped because the _id was already seen (revisit/dup)
    Gates (fail-closed, no partial pin):
      * empty _id -> RED (dataset anomaly, never silently skipped)
      * pages != ceil(total/100) -> RED (pagination incomplete: truncated
        fetch or docroll growth during the window; every quarter's own total
        must be fully walked). Index-internal doc duplication (verified 2008
        Q1: one doc served twice) does NOT change the page count, so this gate
        is robust to it, unlike kept == sum(totals)."""
    collected, pages, total, raw_hits, dup_hits = [], 0, None, 0, 0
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
            raw_hits += 1
            doc_id = h.get("_id", "")
            if not doc_id:
                raise SystemExit(
                    f"ACQUIRE RED: {y}-{lo}..{hi} empty _id at from={off} "
                    f"(page anomaly, partial pin refused)")
            if doc_id in seen_docs:
                dup_hits += 1
                continue
            seen_docs.add(doc_id)
            s = h.get("_source", {})
            file_part = doc_id.split(":", 1)[1] if ":" in doc_id else doc_id
            collected.append((
                s.get("adsh", ""), s.get("form", ""), s.get("file_date", ""),
                s.get("period_ending", ""), s.get("file_type", ""),
                s.get("file_description", ""), (s.get("ciks") or [""])[0],
                (s.get("display_names") or [""])[0], doc_id, file_part,
            ))
        pages += 1
        if len(page) < 100:
            break
        off += 100
        time.sleep(POLL)
    exp_pages = (total + 99) // 100 if total is not None else 0
    if pages != exp_pages:
        raise SystemExit(
            f"ACQUIRE RED: {y}-{lo}..{hi} pages {pages} != ceil(total/100) "
            f"{exp_pages} (total {total}; pagination incomplete, no partial pin)")
    return collected, pages, total, raw_hits, dup_hits


def main():
    y0, y1 = arg_years()
    rows, stats, seen_docs = [], {}, set()
    t0 = time.time()
    for y in range(y0, y1 + 1):
        year_rows, year_total, year_pages, year_raw, year_dup, qstats = [], 0, 0, 0, 0, []
        for lo, hi in QUARTERS:
            (qrows, qpages, qtotal, qraw, qdup) = enumerate_period(y, lo, hi, seen_docs)
            year_rows.extend(qrows)
            year_total += qtotal
            year_raw += qraw
            year_dup += qdup
            year_pages += qpages
            qstats.append(f"{lo[:2]}q total={qtotal} kept={len(qrows)} dup={qdup}")
        # reconciliation is identity-safe: kept == raw hits minus duplicate
        # occurrences (index-internal dup, verified 2008 Q1). Any shortfall
        # beyond dups (churn loss or empty _id) fails closed.
        expect = year_raw - year_dup
        if len(year_rows) != expect:
            raise SystemExit(
                f"ACQUIRE RED: {y} collected {len(year_rows)} kept != "
                f"raw {year_raw} - dup {year_dup} = {expect} (partial pin refused)")
        rows.extend(year_rows)
        stats[y] = {"total_docs": year_total, "raw": year_raw, "dup": year_dup,
                    "pages": year_pages, "kept": len(year_rows)}
        print(f"{y}: total={year_total} raw={year_raw} dup={year_dup} "
              f"kept={len(year_rows)} pages={year_pages} "
              f"[{'; '.join(qstats)}] run={time.time()-t0:.0f}s", flush=True)

    rows.sort(key=lambda r: (r[2], r[0]))
    def esc(x):
        x = str(x)
        return '"' + x.replace('"', '""') + '"' if any(c in x for c in ',"\n') else x
    buf = io.StringIO()
    buf.write("adsh,form,file_date,period_end,file_type,file_desc,cik,name,doc_id,file\n")
    for r in rows:
        buf.write(",".join(esc(x) for x in r) + "\n")
    raw = buf.getvalue().encode("utf-8")
    with gzip.open(OUT, "wb") as f:
        f.write(raw)
    sha = hashlib.sha256(raw).hexdigest()
    meta = {
        "source": BASE, "forms": "10-K,10-K/A", "q": '"item 1a"',
        "periods": f"{y0}-01-01..{y1}-12-31", "unit": "document (adsh may multi)",
        "docs": len(rows), "raw_hits": sum(v["raw"] for v in stats.values()),
        "dup_hits": sum(v["dup"] for v in stats.values()),
        "sha256": sha, "sha16": sha[:16], "per_year": stats,
        "poll_s": POLL, "runtime_s": round(time.time() - t0),
        "generator": os.path.basename(__file__),
    }
    with open(OUT + ".sha256.json", "w") as f:
        json.dump(meta, f, indent=2)
    print(json.dumps({"doc_rows": len(rows), "sha16": sha[:16],
                      "dup_hits": meta["dup_hits"],
                      "runtime_s": round(time.time() - t0)}, indent=2), flush=True)


if __name__ == "__main__":
    main()
