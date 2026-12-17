"""§3.4 point-in-time panel contract lock.

Plan §3.4 requires each observation to carry instrument identity, source/
version, observation period, public release time, `available_at`, `fetched_at`
and a source hash. This pins that the on-disk snapshots for the traded
universe actually carry the full PIT field set (so a fetch change that drops
provenance is caught), and that no fabricated bar (null available_at) exists.

Scope: the 8-fund traded universe only. Other panel JSONs (context candidates
like QQQ/IWM) are not admitted sources and are out of this contract.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "research/data/panel"

# per-bar §3.4 provenance fields the fetch adapter must populate
BAR_PIT_FIELDS = {
    "record_id",        # observation id (period)
    "observed_at",      # observation period / market time
    "published_at",     # public release time
    "available_at",     # when the datum was actually available (>= published)
    "fetched_at",       # when we retrieved it
    "source",           # source id
    "source_url",       # source/version locator
    "response_sha256",  # source hash
    "time_basis",       # time semantics label
    "dataset", "entity", "data",
}
BAR_DATA_FIELDS = {"date", "open", "high", "low", "close", "adjclose",
                   "volume", "market_time_utc"}


def _universe():
    from research.baselines.strategies import EQUITY, BONDS, GOLD, RESERVE
    return EQUITY + BONDS + (GOLD, RESERVE)


def test_traded_universe_panels_are_point_in_time_complete():
    syms = _universe()
    assert len(syms) == 8
    missing_files = [s for s in syms if not (PANEL / f"{s}.json").exists()]
    assert not missing_files, f"universe snapshots missing: {missing_files}"

    problems = []
    for sym in syms:
        snap = json.loads((PANEL / f"{sym}.json").read_text())
        # snapshot-level provenance
        if not snap.get("source") or not snap.get("fetched_at"):
            problems.append(f"{sym}: snapshot missing source/fetched_at")
        if not snap.get("bars"):
            problems.append(f"{sym}: no bars")
            continue
        for bar in snap["bars"]:
            miss = BAR_PIT_FIELDS - set(bar)
            if miss:
                problems.append(f"{sym} {bar.get('record_id')}: bar missing {miss}")
                break
            dmiss = BAR_DATA_FIELDS - set(bar["data"])
            if dmiss:
                problems.append(f"{sym} {bar.get('record_id')}: data missing {dmiss}")
                break
            # no fabricated provenance: a real bar must have a real availability
            if bar.get("available_at") is None:
                problems.append(f"{sym} {bar.get('record_id')}: null available_at")
                break
    assert not problems, "PIT contract violations:\n" + "\n".join(problems)


def test_available_at_not_before_published_at():
    """§3.4: a datum cannot be available before it was published. Guards
    against a provider label swap that would create look-ahead access."""
    from datetime import datetime
    syms = _universe()
    for sym in syms:
        snap = json.loads((PANEL / f"{sym}.json").read_text())
        for bar in snap["bars"]:
            pub, avail = bar.get("published_at"), bar.get("available_at")
            if not pub or not avail:
                continue
            p = datetime.fromisoformat(pub.replace("Z", "+00:00"))
            a = datetime.fromisoformat(avail.replace("Z", "+00:00"))
            assert a >= p, f"{sym} {bar.get('record_id')}: available_at {avail} < published_at {pub}"


def test_panel_exposes_no_adjusted_close_as_execution_price():
    """§3.4: 'Adjusted close is not an execution price.' The Panel container
    exposes only raw open/close/volume — no adjclose field — so an adjusted
    price cannot be handed to the ledger as a fill. And the runner fills at
    panel.open, never at an adjusted series. Lock both so a refactor that adds
    an adjclose track and threads it into fills is caught."""
    import dataclasses
    from research.baselines.panel import Panel
    fields = {f.name for f in dataclasses.fields(Panel)}
    assert "adjclose" not in fields, "Panel grew an adjclose field (fill risk)"
    assert {"open", "close", "volume"} <= fields

    runner_src = (ROOT / "research/baselines/runner.py").read_text()
    # the fill price is sourced from the raw open, never an adjusted series
    assert "fill_price=panel.open[sym][i]" in runner_src, \
        "runner fill price no longer sourced from raw panel.open"
    assert "fill_price=panel.adjclose" not in runner_src


def test_coverage_report_covers_universe_with_required_fields():
    """§7 requires 'data coverage' in the reported metric set, and §3.4 requires
    a coverage report. The committed coverage_report.json must cover every
    traded-universe symbol with the fields a reader needs to judge data quality
    (status, bar count, first/last session, gap count, null closes). A stale or
    truncated report would hide a data hole behind a complete-looking NAV."""
    from research.baselines.strategies import EQUITY, BONDS, GOLD, RESERVE
    universe = EQUITY + BONDS + (GOLD, RESERVE)
    rep = json.loads((PANEL / "coverage_report.json").read_text())
    syms = rep["symbols"]
    for s in universe:
        assert s in syms, f"coverage report omits universe symbol {s}"
        need = {"status", "bars", "first", "last", "gaps_over_10d", "null_closes"}
        missing = need - set(syms[s])
        assert not missing, f"{s} coverage entry missing {missing}"
        assert syms[s]["status"] == "OK", f"{s} coverage status is not OK: {syms[s]['status']}"
        assert syms[s]["bars"] > 0
    # the report must record when it was fetched (a frozen report with no stamp
    # could be silently reused across a panel that has since changed)
    assert rep.get("fetched_at")
