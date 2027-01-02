"""Describe the two standard leaders after selection. No rule fitting or scoring."""

import csv
import json
import math
from itertools import groupby
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[2] / "results"
PARENT = "event_surrender_shift_raw"


def _read(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    days = [r["date"] for r in rows]
    if (
        len(days) != 2427
        or days != sorted(set(days))
        or (days[0], days[-1]) != ("2017-01-03", "2026-08-28")
    ):
        raise ValueError("Wrong development dates")
    return rows


def _episode(days, values):
    top = nav = 1.0
    worst = 0.0
    last = peak = trough = None
    for day, x in zip(days, values, strict=True):
        if not math.isfinite(x) or x <= -1:
            raise ValueError("Invalid daily return")
        nav *= 1 + x
        if nav >= top:
            last, top = day, nav
        if 1 - nav / top > worst:
            worst, peak, trough = 1 - nav / top, last, day
    return {"peak": peak, "trough": trough, "drawdown": worst}


def compare(results=RESULTS):
    prior = _read(results / "FUNDING_paths_daily.csv")
    dates = [r["date"] for r in prior]
    y = [float(r[PARENT]) for r in prior]
    report = {PARENT: _episode(dates, y)}
    for stage in ("core", "intraday"):
        path = "SURVIVAL_" + stage + "_"
        rows = _read(results / (path + "daily.csv"))
        key = json.loads((results / (path + "decision.json")).read_text())["highest_standard"]
        for a, b in zip(rows, prior, strict=True):
            if any(
                a[k] != b[k] for k in ("date", "reference", "retest", "increment", "metal", "event")
            ):
                raise ValueError("Mismatched control or session")
        x = [float(r[key]) for r in rows]
        relative = [math.log1p(a) - math.log1p(b) for a, b in zip(x, y, strict=True)]
        total = math.fsum(relative)
        annual = {}
        for year, group in groupby(range(len(rows)), key=lambda i: dates[i][:4]):
            ix = list(group)
            gain = math.fsum(relative[i] for i in ix)
            annual[year] = {
                "sessions": len(ix),
                "relative_wealth_return": math.expm1(gain),
                "relative_return_excluding_year": math.expm1(total - gain),
            }
        report[key] = _episode(dates, x) | {
            "relative_wealth_return": math.expm1(total),
            "vs_previous": annual,
        }
    return report


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2, allow_nan=False))
