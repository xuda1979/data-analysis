"""Plan §6.2 acceptance-gate-2 deliverable: "report all folds" for EVERY
registered development config.

The P3 record published only B1's per-fold table and left the rest untracked
(`.tmp/p3_reports.json`). Gate 2 explicitly requires reporting all folds for
the frontier, so this script replays the same registered configs as
frontier.py and emits one tracked artifact with each config's per-outer-fold
§1 metrics (CAGR, Sharpe, MaxDD, turnover) on the continuous path.

Pure replay of the frozen runner on the frozen panel; no parameter or gate
changes. Every fold is retrospective development data on
2007-07-26..2026-11-03 (pre-T0 per the data-exposure registry) — never
confirmation evidence. Partial folds (truncated by the panel edge) are
disclosed, never skipped (§7.4).

Run: .venv/bin/python research/baselines/run_fold_report.py
Emits: research/baselines/FOLD_REPORT.json (tracked, locked by test_fold_report.py)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines.folds import build_folds
from research.baselines.frontier import END, configs
from research.baselines.panel import load_panel
from research.baselines.report import fold_table
from research.baselines.runner import run_strategy

OUT = ROOT / "research/baselines/FOLD_REPORT.json"


def main() -> int:
    panel = load_panel(end=END)
    folds = build_folds(panel)
    report = {
        "end": END,
        "n_configs": 0,
        "n_folds": len(folds),
        "folds": [
            {"fold": f.k, "outer": list(f.outer),
             "outer_sessions": f.outer_sessions, "partial": f.partial}
            for f in folds
        ],
        "configs": {},
    }
    for label, cfg in configs():
        r = run_strategy(panel, cfg)
        rows = fold_table(panel, r["days"], r["ledger"])
        report["configs"][label] = rows
    report["n_configs"] = len(report["configs"])
    OUT.write_text(json.dumps(report, indent=1, sort_keys=True))
    print(f"fold report: {report['n_configs']} configs x {report['n_folds']} folds "
          f"-> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
