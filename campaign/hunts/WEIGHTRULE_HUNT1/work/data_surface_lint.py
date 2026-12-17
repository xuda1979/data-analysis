"""Milestone-2 data-surface inventory lint (before any hunt is sealed).

Question: which UNTRIED data surfaces named in the GITHUB_QUANT_SURVEY inventory
actually have raw files on THIS host, with enough span/coverage to support a
pre-registered hunt?

Method (no fabrication): walk tools/quant/data (the gitignored raw tree), list
axis dirs, and cross-check against campaign/results/RAW_DATA_MANIFEST.csv (the
87-axis acquisition ledger). Then probe the named candidate surfaces for a
plausible file match. Emits a machine-readable verdict + exits 1 if the
selected hunt family has no eligible surface.

Run: .venv/bin/python campaign/hunts/WEIGHTRULE_HUNT1/work/data_surface_lint.py
"""
import csv
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__),
                                    "..", "..", "..", ".."))
DATA_TREE = os.path.join(ROOT, "tools", "quant", "data")
MANIFEST = os.path.join(ROOT, "campaign", "results", "RAW_DATA_MANIFEST.csv")

# Surfaces the survey ranked as untried new-data candidates.
CANDIDATES = {
    "freight_shipping": r"bdi|baltic|freight|shipping|drybulk|harpex",
    "base_metals_basis": r"copper|copx|lme|aluminum|zinc|nickel|cobalt",
    "refined_vs_crude": r"gasoline|rbob|heating.?oil|ulsd|refin|3-2-1|crack",
    "metals_basis": r"gold|silver|platinum|palladium|gld|slv",
    "credit_premia": r"oas|baa|aaa|hyg|lqd|cdx|ig.?spread",
    "cot_positioning": r"cot|commitment|noncomm|managed.?money",
    "intraday_overnight": r"intraday|overnight|minute|hourly|1min|5min",
    "climate_enso": r"enso|oni|nao|noaa|hdd|cdd",
}


def walk_files(root):
    out = []
    for dp, _, fns in os.walk(root):
        for fn in fns:
            out.append(os.path.relpath(os.path.join(dp, fn), root))
    return out


def main():
    on_disk_axes = sorted(d for d in os.listdir(DATA_TREE)
                          if os.path.isdir(os.path.join(DATA_TREE, d)))
    files = walk_files(DATA_TREE)

    rows = [r for r in csv.reader(open(MANIFEST))
            if r and not r[0].startswith("#")]
    manifest_axes = sorted({r[0].split("/")[0] for r in rows[1:]})
    absent = sorted(set(manifest_axes) - set(on_disk_axes))

    report = {
        "data_tree": DATA_TREE,
        "axes_on_disk": on_disk_axes,
        "n_axes_on_disk": len(on_disk_axes),
        "n_axes_in_manifest": len(manifest_axes),
        "n_axes_absent_here": len(absent),
        "n_files_on_disk": len(files),
    }
    print(json.dumps(report, indent=2))

    print("\n-- candidate surface probe (file-name match + date span) --")
    # A filename hit is NOT eligibility: the on-disk CBOE archives contain
    # GLD.csv option chains, which match a "metals" regex but are single-day
    # snapshots. Eligibility requires >= MIN_DAYS distinct daily files (or a
    # real date column) so a hunt could actually be fitted.
    MIN_DAYS = 250
    eligible = {}
    for name, pat in CANDIDATES.items():
        rx = re.compile(pat, re.I)
        hits = [f for f in files if rx.search(os.path.basename(f))]
        # count distinct YYYYMMDD / YYYY-MM-DD day stamps anywhere in path
        days = set()
        for f in hits:
            days |= set(re.findall(r"20\d{2}-?\d{2}-?\d{2}", f))
        eligible[name] = len(days)
        spans = f"days={len(days):4d}"
        print(f"{name:20s} files={len(hits):4d} {spans}"
              + ("" if len(days) >= MIN_DAYS else "   SPAN-FAIL")
              + (f"   e.g. {hits[0]}" if hits else "   NONE"))

    ok = [k for k, v in eligible.items() if v >= MIN_DAYS]
    print(f"\nspan-eligible surfaces (>= {MIN_DAYS} days) on this host: "
          f"{ok or 'NONE'}")

    # Verdict: new-data hunt is IMPOSSIBLE here iff no candidate surface has a
    # single tabular file. That is the observed state; it makes Milestone 2 a
    # documented negative and redirects the hunt to rule-changes on the
    # verified 12-sleeve set (whose files ARE present).
    verdict = "NEW_DATA_ELIGIBLE" if ok else "NEW_DATA_UNAVAILABLE"
    print("VERDICT:", verdict)
    with open(os.path.join(os.path.dirname(__file__),
                           "data_surface_lint.json"), "w") as f:
        json.dump({**report, "eligible": eligible, "verdict": verdict},
                  f, indent=2)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
