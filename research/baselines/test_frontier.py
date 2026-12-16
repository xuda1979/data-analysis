"""Frozen-frontier regression: the consolidated replay must reproduce the
published P3/P4/P5 terminal NAVs exactly (stop_condition #3 deliverable).

If any frozen constant, runner timing, or config wiring drifts, these
assertions fail loudly — the frontier table is only trustworthy while it
reconciles with the per-phase records it summarizes.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines.frontier import END, configs, gate_status
from research.baselines.panel import load_panel
from research.baselines.report import b0_references, path_metrics
from research.baselines.runner import run_strategy

# Published terminal NAVs (P3_BASELINES.md, P4_CONTROLLERS.md,
# P5_H3_COMBINED.md, registry addendum). $ tolerance of 1 covers rounding.
#
# 2026-12-15 restatement, 2026-12-16 addendum: the panel refresh restored
# provider dividend history on BIL/IEF/TIP/TLT (in-window records added
# since 2026-11-04, old snapshots unrecoverable). NAVs re-pinned to the
# restated replay (B2 prices unchanged -- blame isolated to dividends).
PUBLISHED_NAV = {
    "B1": 321286, "B2": 248939, "B3-minvar": 232359, "B3-ivvol": 236570,
    "B4": 285330,
    "A1[a-monthly]": 317096, "A1[b-cost-band]": 285330,
    "A1[c-error-band]": 293102, "A1[d-full]": 295369,
    "A2[uniform]": 338207, "A2[fixed-bands]": 285316,
    "A2[persistence]": 237278,
    "A3[static]": 285330, "A3[vol-only]": 291769,
    "A3[symmetric]": 238926, "A3[asymmetric]": 284223,
}

# B0 bookkeeping references: published CAGR (P3_BASELINES.md §B0).
PUBLISHED_B0_CAGR = {
    "B0-cash": 0.00, "B0-BIL": -0.03, "B0-SPY": 8.82, "B0-6040": 5.81,
}


@pytest.fixture(scope="module")
def replay():
    panel = load_panel(end=END)
    out = {}
    for label, cfg in configs():
        r = run_strategy(panel, cfg)
        out[label] = path_metrics(panel, r["days"], r["ledger"])
    return out


@pytest.mark.parametrize("label,expected", sorted(PUBLISHED_NAV.items()))
def test_terminal_nav_reconciles(replay, label, expected):
    assert abs(round(replay[label]["nav_end"]) - expected) <= 1, \
        f"{label}: replay ${replay[label]['nav_end']:,.0f} != published ${expected:,}"


def test_no_config_passes_all_gates(replay):
    """The published result: no development config clears every §1 gate
    jointly, so the frontier constraint is retained (stop_condition #3)."""
    passing = [k for k, m in replay.items() if gate_status(m)["ALL_JOINT"]]
    assert passing == [], f"unexpected joint pass(es): {passing}"


def test_b0_references_reconcile():
    """B0 bookkeeping references must match the published CAGRs
    (P3_BASELINES.md §B0). These are context indices, not gate candidates,
    but the consolidated frontier quotes them, so they are locked here."""
    panel = load_panel(end=END)
    b0 = b0_references(panel)
    assert set(b0) == set(PUBLISHED_B0_CAGR), \
        f"B0 set drift: {sorted(b0)} != {sorted(PUBLISHED_B0_CAGR)}"
    for name, expected in PUBLISHED_B0_CAGR.items():
        got = round(b0[name]["cagr"] * 100, 2)
        assert abs(got - expected) <= 0.01, \
            f"{name}: replay CAGR {got}% != published {expected}%"
