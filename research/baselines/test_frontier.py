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
from research.baselines.report import path_metrics
from research.baselines.runner import run_strategy

# Published terminal NAVs (P3_BASELINES.md, P4_CONTROLLERS.md,
# P5_H3_COMBINED.md, registry addendum). $ tolerance of 1 covers rounding.
PUBLISHED_NAV = {
    "B1": 320686, "B2": 248939, "B4": 284877,
    "A1[a-monthly]": 316328, "A1[b-cost-band]": 284877,
    "A1[c-error-band]": 292673, "A1[d-full]": 294978,
    "A2[uniform]": 337683, "A2[fixed-bands]": 284862,
    "A2[persistence]": 236560,
    "A3[static]": 284877, "A3[vol-only]": 291232,
    "A3[symmetric]": 238353, "A3[asymmetric]": 283529,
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
