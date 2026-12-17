"""P3 reporting: fold-sliced and whole-path §1 metrics + B0 references.

Folds slice one continuous funded path for reporting only (plan §7.4: holdings
carry through every boundary; no per-fold reset). B0 references are bookkeeping
paths that need no strategy runner: zero-interest cash, the Treasury reserve
(BIL) buy-and-hold, equity (SPY) buy-and-hold, and a conventional 60/40
(60% SPY / 40% IEF, monthly re-weighted at close with no costs — a reference
index, not a tradable strategy; disclosed).

Every failed fold and every partial/rejected fill is disclosed, never skipped.
Pre-T0 outer intervals are retrospective development diagnostics.
"""
from __future__ import annotations

from research.baselines.folds import build_folds
from research.baselines.metrics import compute_metrics
from research.baselines.panel import Panel
from research.baselines.runner import DayRecord, run_strategy


def path_metrics(panel: Panel, days: list, ledger=None, cost_total: float = None,
                 commission_total: float = None) -> dict:
    """§1 metrics on a runner day path (whole window or a fold slice)."""
    sessions = [d.session for d in days]
    nav = [d.nav for d in days]
    rf = [panel.rf_daily[panel.idx(s)] for s in sessions]
    tau = [d.tau for d in days]
    ge = [d.gross_exposure for d in days]
    return compute_metrics(
        sessions, nav, rf, tau=tau, gross_exposure=ge,
        cost_total=(ledger.cost_total if ledger is not None and cost_total is None
                    else (cost_total or 0.0)),
        commission_total=(ledger.commission_total if ledger is not None and commission_total is None
                          else (commission_total or 0.0)),
        trades=(sum(1 for f in ledger.fills if f.shares_filled > 0)
                if ledger is not None else 0),
    ).to_dict()


def slice_days(days: list, start_iso: str, end_iso: str) -> list:
    """DayRecords with start_iso <= session <= end_iso. The pre-interval mark
    convention (metrics.py) needs the session BEFORE the window to carry the
    entering NAV, so the slice includes the last session before start_iso when
    present (folds report the same continuous path, not a reset account)."""
    out = [d for d in days if start_iso <= d.session <= end_iso]
    if out:
        i0 = next(j for j, d in enumerate(days) if d is out[0])
        if i0 > 0:
            prev = days[i0 - 1]
            if prev.session < start_iso:
                out = [prev] + out
    return out


def turnover_breakdown(days: list) -> dict:
    """§6.4: report establishment and terminal-liquidation turnover SEPARATELY
    (they stay included in the all-in totals — this is a decomposition, not an
    exclusion).

      * establishment = the first session with any fill (g=1 from cash ->
        tau ~0.5); its tau and cost delta are isolated.
      * terminal liquidation = a fill session whose session is the final
        recorded session AND the ledger ends flat (all shares sold), which is
        the runner's post-liquidation mark. Its tau and cost delta are isolated.
      * ongoing = everything else (all-in minus the two isolated legs).

    Returns tau and cost deltas (USD) for each leg plus the running totals, so
    a reader can see the all-in number decomposes exactly. Establishment and
    liquidation can coincide only on a degenerate single-fill path; they are
    then reported once and ongoing stays 0."""
    taus = [d.tau for d in days]
    costs = [d.cost_total for d in days]

    def cost_delta(i):
        return costs[i] - (costs[i - 1] if i > 0 else 0.0)

    fill_idx = [i for i, t in enumerate(taus) if t > 1e-12]
    establish = fill_idx[0] if fill_idx else None
    # terminal liquidation: last session has fills and the book ends flat
    liq = None
    if fill_idx and fill_idx[-1] == len(days) - 1:
        if not days[-1].positions:      # no shares left -> liquidation session
            liq = fill_idx[-1]

    total_tau = sum(taus)
    total_cost = costs[-1] if costs else 0.0
    est_tau = taus[establish] if establish is not None else 0.0
    est_cost = cost_delta(establish) if establish is not None else 0.0
    liq_tau = liq_cost = 0.0
    if liq is not None and liq != establish:
        liq_tau = taus[liq]
        liq_cost = cost_delta(liq)
    elif liq is not None and liq == establish:
        # degenerate: same session establishes and liquidates; book it once
        liq_tau = liq_cost = 0.0

    return {
        "establishment_tau": est_tau,
        "establishment_cost_usd": est_cost,
        "terminal_liquidation_tau": liq_tau,
        "terminal_liquidation_cost_usd": liq_cost,
        "ongoing_tau": total_tau - est_tau - liq_tau,
        "ongoing_cost_usd": total_cost - est_cost - liq_cost,
        "all_in_tau": total_tau,
        "all_in_cost_usd": total_cost,
        "establishment_session": days[establish].session if establish is not None else None,
        "terminal_liquidation_session": days[liq].session if liq is not None else None,
    }


def fold_table(panel: Panel, days: list, ledger) -> list:
    """Per-outer-fold §1 metrics slicing the continuous path."""
    rows = []
    for f in build_folds(panel):
        sl = slice_days(days, f.outer[0], f.outer[1])
        if len(sl) < 2:
            rows.append({"fold": f.k, "outer": list(f.outer),
                         "partial": f.partial, "error": "insufficient sessions"})
            continue
        m = path_metrics(panel, sl, ledger, cost_total=0.0, commission_total=0.0)
        m.update(fold=f.k, outer=list(f.outer), partial=f.partial)
        rows.append(m)
    return rows


def _bh_days(panel: Panel, symbol: str, account_size: float = 100_000.0) -> list:
    """Buy-and-hold reference path: all-in at the first close, no costs."""
    days = []
    shares = None
    for i, s in enumerate(panel.sessions):
        px = panel.close[symbol][i]
        if shares is None and px:
            shares = account_size / px
        nav = shares * px if shares else account_size
        days.append(DayRecord(s, nav, 0.0, 1.0 if shares else 0.0,
                              panel.rf_daily[i], 0.0))
    return days


def _cash_days(panel: Panel, account_size: float = 100_000.0) -> list:
    return [DayRecord(s, account_size, 0.0, 0.0, panel.rf_daily[i], account_size)
            for i, s in enumerate(panel.sessions)]


def _6040_days(panel: Panel, account_size: float = 100_000.0) -> list:
    """60% SPY / 40% IEF, re-weighted at each month's first close. No costs,
    no band — a reference index, not a tradable strategy (disclosed)."""
    days = []
    spy = ief = 0.0  # dollar values
    decided = None
    for i, s in enumerate(panel.sessions):
        mk = (s[:4], s[5:7])
        if mk != decided:
            decided = mk
            total = spy + ief or account_size
            spy, ief = 0.6 * total, 0.4 * total
        rs = panel.close["SPY"][i] / panel.close["SPY"][i - 1] - 1 if i else 0.0
        rb = panel.close["IEF"][i] / panel.close["IEF"][i - 1] - 1 if i else 0.0
        spy *= 1.0 + rs
        ief *= 1.0 + rb
        nav = spy + ief
        days.append(DayRecord(s, nav, 0.0, 1.0, panel.rf_daily[i], 0.0))
    return days


def b0_references(panel: Panel) -> dict:
    """B0 bookkeeping references (plan §8): zero-interest cash, Treasury
    reserve buy-and-hold, equity buy-and-hold, conventional 60/40."""
    out = {}
    for name, days in (("B0-cash", _cash_days(panel)),
                       ("B0-BIL", _bh_days(panel, "BIL")),
                       ("B0-SPY", _bh_days(panel, "SPY")),
                       ("B0-6040", _6040_days(panel))):
        out[name] = path_metrics(panel, days, ledger=None,
                                 cost_total=0.0, commission_total=0.0)
    return out


def run_report(panel: Panel, config) -> dict:
    """Full P3 report for one strategy config: whole-path metrics, per-fold
    table, B0 references, and honest disclosures."""
    r = run_strategy(panel, config)
    days, ledger = r["days"], r["ledger"]
    report = {
        "strategy": config.strategy,
        "config": {"reserve": config.reserve, "band": config.band,
                   "commission_schedule": config.commission_schedule,
                   "liquidate_at_end": config.liquidate_at_end},
        "path": path_metrics(panel, days, ledger),
        "folds": fold_table(panel, days, ledger),
        "b0_references": b0_references(panel),
        "turnover_breakdown": turnover_breakdown(days),
        "disclosure": {
            "failed_fills": r["failed"],
            "warnings": r["warnings"],
            "partial_fills": [
                {"session": str(f.order.session), "symbol": f.order.symbol,
                 "side": f.order.side, "filled": f.shares_filled,
                 "requested": f.order.shares, "reason": f.resize_reason}
                for f in ledger.fills if f.status == "partial"],
            "rejected_fills": [
                {"session": str(f.order.session), "symbol": f.order.symbol,
                 "side": f.order.side, "requested": f.order.shares}
                for f in ledger.fills if f.status == "rejected"],
            "terminal_liquidation": (
                "included" if not any(p.shares > 0 for p in ledger.positions.values())
                else "skipped: panel ends at last mark (NAV pre-liquidation; "
                     "the next session does not exist yet)"),
            "pre_t0_status": ("retrospective development diagnostic; "
                              "not confirmation evidence"),
        },
    }
    return report
