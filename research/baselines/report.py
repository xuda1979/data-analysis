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

import csv
import math
from datetime import date

from research.baselines.folds import build_folds
from research.baselines.metrics import compute_metrics
from research.baselines.panel import PANEL_DIR, Panel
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
        # slice_days prepends the session BEFORE the window to carry the
        # entering NAV; that mark is not itself a scored session. Count only
        # in-window sessions: a fold needs >= 2 of them to form a return, or
        # path_metrics divides by zero instead of disclosing the failure.
        n_in_window = sum(1 for d in sl if f.outer[0] <= d.session <= f.outer[1])
        if n_in_window < 2:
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


def _6040_constraint_matched_days(panel: Panel,
                                  account_size: float = 100_000.0) -> list:
    """Constraint-matched 60/40 reference (plan §8: 'publish ... a
    constraint-matched version where appropriate; a conventional 60/40
    benchmark may exceed the candidate's single-ETF cap and must be labelled
    accordingly').

    The standard B0-6040 holds 60% in SPY, which breaches the protocol's
    per-non-cash-ETF cap of 35%. This variant keeps the same 60% aggregate
    equity / 40% Treasury intent but splits the equity sleeve across three
    panel ETFs inside every cap: 35% SPY + 15% VEA + 10% VWO = 60% equity
    (each <= 35%, aggregate equity <= 60%), 40% IEF. Monthly re-weighted at
    the first close, no costs — a reference index, not a tradable strategy."""
    weights = {"SPY": 0.35, "VEA": 0.15, "VWO": 0.10, "IEF": 0.40}
    dollars = {sym: 0.0 for sym in weights}
    days = []
    decided = None
    for i, s in enumerate(panel.sessions):
        mk = (s[:4], s[5:7])
        if mk != decided:
            decided = mk
            total = sum(dollars.values()) or account_size
            for sym, w in weights.items():
                dollars[sym] = w * total
        for sym in weights:
            r = panel.close[sym][i] / panel.close[sym][i - 1] - 1 if i else 0.0
            dollars[sym] *= 1.0 + r
        nav = sum(dollars.values())
        days.append(DayRecord(s, nav, 0.0, 0.60, panel.rf_daily[i], 0.0))
    return days


def _nav_metrics(panel: Panel, sessions: list, nav: list) -> dict:
    """§1 metrics for a synthetic NAV path (no fills, no costs)."""
    rf = [panel.rf_daily[panel.idx(s)] for s in sessions]
    return compute_metrics(sessions, nav, rf).to_dict()


CPI_PATH = PANEL_DIR / "CPIAUCSL.csv"


def load_cpi(path=None) -> list:
    """Monthly CPI-U (CPIAUCSL) from the keyless FRED fredgraph.csv snapshot,
    stored beside the DGS3MO risk-free file. Returns [(YYYY-MM-01, float)]
    sorted; blank/non-numeric rows skipped. Public source, ex-post only."""
    path = path if path is not None else CPI_PATH
    out = {}
    with path.open() as fh:
        for row in csv.DictReader(fh):
            val = row["value"].strip()
            if val in ("", ".", "NaN"):
                continue
            out[row["date"][:7] + "-01"] = float(val)
    return sorted(out.items())


def real_cagr_report(sessions: list, nav: list, cpi=None) -> dict:
    """Plan §1 (lines 68-69): report real CAGR against a public inflation
    series as an EX-POST diagnostic; revised inflation never feeds back into
    decisions.

    CPI is monthly while NAV is daily, so: (a) the window is truncated to the
    span the CPI snapshot covers on both boundary months (a carried or zero
    inflation assumption beyond coverage is NOT used), and (b) the nominal CAGR
    is recomputed over that same truncated span so the deflation is
    like-for-like. The month-level index is applied to the month containing
    each boundary date (a ~half-month approximation, disclosed)."""
    cpi = cpi if cpi is not None else load_cpi()
    cmap = dict(cpi)
    covered = [i for i, s in enumerate(sessions)
               if cmap.get(s[:7] + "-01") is not None]
    if len(covered) < 2:
        return {"error": "CPI coverage does not span two sessions"}
    i0, i1 = covered[0], covered[-1]
    c0 = cmap[sessions[i0][:7] + "-01"]
    c1 = cmap[sessions[i1][:7] + "-01"]
    n0, n1 = nav[i0], nav[i1]
    days = (date.fromisoformat(sessions[i1])
            - date.fromisoformat(sessions[i0])).days
    years = days / 365.25
    if years <= 0 or n0 <= 0 or n1 <= 0 or c0 <= 0:
        return {"error": "degenerate span"}
    nominal = (n1 / n0) ** (1.0 / years) - 1.0
    real_ratio = (n1 / n0) * (c0 / c1)
    real = real_ratio ** (1.0 / years) - 1.0 if real_ratio > 0 else None
    infl = (c1 / c0) ** (1.0 / years) - 1.0
    return {
        "nominal_cagr": nominal,
        "real_cagr": real,
        "inflation_annualized": infl,
        "start_session": sessions[i0],
        "end_session": sessions[i1],
        "cpi_start": c0,
        "cpi_end": c1,
        "span_years": years,
        "truncated": (i0 != 0 or i1 != len(sessions) - 1),
        "cpi_last_month": cpi[-1][0] if cpi else None,
        "cpi_source": "FRED CPIAUCSL (keyless fredgraph.csv snapshot)",
        "note": ("ex-post diagnostic (plan §1 line 69). Monthly CPI applied to "
                 "the month containing each boundary date; window truncated to "
                 "CPI coverage with nominal CAGR reported over the same span. "
                 "Revised inflation never feeds back into decisions."),
    }


def _maxdd(nav: list) -> float:
    peak, dd = nav[0], 0.0
    for v in nav:
        peak = max(peak, v)
        dd = max(dd, 1.0 - v / peak)
    return dd


def matched_static_cash_blend(panel: Panel, candidate_days: list,
                              static_days: list,
                              static_label: str = "B4") -> dict:
    """Plan §8 (line 544-545): a matched static cash blend at comparable
    realized volatility, as an explanatory diagnostic.

    "Static" = the strongest simple control path (B4 for every A-family
    candidate, per plan §8's A1-A3 = "B4 + Hx"); "cash" = the zero-interest
    settlement sleeve (plan §3.2: the ledger credits no interest). The blend
    holds w in the control and (1-w) in cash, re-weighted every session
    (daily rebalanced, no band, no costs — a diagnostic, not a strategy).

    Primary match: realized volatility. w_vol = sqrt(var_c / var_s), clipped
    to [0, 1] — the constant cash/risky mix whose daily-return variance
    equals the candidate's (the plan's "comparable realized volatility").
    Also reported: w_dd, the weight whose whole-path MaxDD equals the
    candidate's (the H3 pre-registration rejection test), and the blend's own
    CAGR / Sharpe / MaxDD at w_vol.

    Its hindsight risk match is not an investable selection rule (plan §8,
    disclosed). Returns error dicts on degenerate inputs.
    """
    sessions = [d.session for d in candidate_days]
    sd = {d.session: d.nav for d in static_days}
    if any(s not in sd for s in sessions):
        return {"error": "static path does not cover the candidate sessions"}
    cand_nav = [d.nav for d in candidate_days]
    if len(sessions) < 3 or cand_nav[0] <= 0:
        return {"error": "candidate path too short"}

    r_c = [cand_nav[i] / cand_nav[i - 1] - 1.0 for i in range(1, len(cand_nav))]
    base = [sd[s] for s in sessions]
    r_s = [base[i] / base[i - 1] - 1.0 for i in range(1, len(base))]

    n = len(r_c)
    mean_c = sum(r_c) / n
    var_c = sum((x - mean_c) ** 2 for x in r_c) / (n - 1) if n > 1 else 0.0
    mean_s = sum(r_s) / n
    var_s = sum((x - mean_s) ** 2 for x in r_s) / (n - 1) if n > 1 else 0.0
    if var_s <= 0:
        return {"error": "static control path has zero return variance"}

    w_vol = math.sqrt(var_c / var_s)
    w_vol_clipped = min(1.0, max(0.0, w_vol))

    def blend_nav(w: float) -> list:
        nav = [cand_nav[0]]
        for i in range(n):
            nav.append(nav[-1] * (1.0 + w * r_s[i]))
        return nav

    target_dd = _maxdd(cand_nav)
    w_dd = None
    if _maxdd(blend_nav(1.0)) > target_dd > 0.0:
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if _maxdd(blend_nav(mid)) < target_dd:
                lo = mid
            else:
                hi = mid
        w_dd = 0.5 * (lo + hi)
    elif target_dd >= _maxdd(blend_nav(1.0)):
        w_dd = 1.0

    bm = _nav_metrics(panel, sessions, blend_nav(w_vol_clipped))
    return {
        "static_sleeve": static_label,
        "risky_weight_vol_matched": w_vol_clipped,
        "risky_weight_vol_matched_unclipped": w_vol,
        "risky_weight_maxdd_matched": w_dd,
        "blend_cagr": bm["cagr"],
        "blend_sharpe": bm["sharpe"],
        "blend_maxdd": bm["maxdd"],
        "blend_vol": bm["vol"],
        "candidate_vol": math.sqrt(var_c * 252.0),
        "candidate_maxdd": target_dd,
        "control_maxdd": _maxdd(base),
        "note": ("daily-rebalanced w*(" + static_label + ") + (1-w)*zero-"
                 "interest cash. w_vol matches the candidate's realized "
                 "volatility (plan §8 line 545); w_dd matches whole-path "
                 "MaxDD (the H3 rejection test). Explanatory only; its "
                 "hindsight risk match is not an investable selection rule."),
    }


def b0_references(panel: Panel) -> dict:
    """B0 bookkeeping references (plan §8): zero-interest cash, Treasury
    reserve buy-and-hold, equity buy-and-hold, conventional 60/40, and a
    constraint-matched 60/40 (the conventional one breaches the 35%
    per-ETF cap; plan §8 line 529-531 requires both, labelled)."""
    out = {}
    for name, days in (("B0-cash", _cash_days(panel)),
                       ("B0-BIL", _bh_days(panel, "BIL")),
                       ("B0-SPY", _bh_days(panel, "SPY")),
                       ("B0-6040", _6040_days(panel)),
                       ("B0-6040-capped", _6040_constraint_matched_days(panel))):
        out[name] = path_metrics(panel, days, ledger=None,
                                 cost_total=0.0, commission_total=0.0)
    return out


def report_list_stats(panel: Panel, days: list, ledger) -> dict:
    """Plan §8 report-list fields not already in the §1 metric contract:
    cash weight/return, trade count/size, and market/rate beta exposure.

    Reporting only — no promotion gate reads these. Computed on the whole path
    (the slices share one continuous ledger, so per-fold cash/trade notional is
    not separable without a per-fold account; disclose that here).

    - mean_cash_weight: mean over sessions of (settled cash + unsettled) / NAV.
    - cash_return_annualized: the cash sleeve's own return. The ledger credits
      NO interest on idle settlement cash by design (plan §3.2/§6.3), so this is
      0.0; the risk-free carry enters only through a reserve holding (e.g. BIL),
      whose return is already in NAV. Disclosed, not silently omitted.
    - trade count is path["trades"]; here we add notional sizes of filled orders.
    - beta_spy / beta_ief: OLS slope of daily strategy return on SPY / IEF daily
      return over the same sessions (raw, not excess — standard market beta);
      r2_spy is the fit's R². None when the benchmark has zero return variance."""
    sessions = [d.session for d in days]
    nav = [d.nav for d in days]

    cw = [(d.settled_cash + d.unsettled) / d.nav
          for d in days if d.nav > 0]
    mean_cash_weight = sum(cw) / len(cw) if cw else None

    notionals = [f.shares_filled * f.fill_price
                 for f in ledger.fills if f.shares_filled > 0]
    mean_trade_notional = sum(notionals) / len(notionals) if notionals else None
    median_trade_notional = None
    if notionals:
        s = sorted(notionals)
        m = len(s)
        median_trade_notional = (s[m // 2] if m % 2 else 0.5 * (s[m // 2 - 1] + s[m // 2]))

    betas = {"beta_spy": None, "beta_ief": None, "r2_spy": None}
    if len(days) >= 3:
        rets = [nav[i] / nav[i - 1] - 1.0 for i in range(1, len(nav))]
        n = len(rets)
        mean_r = sum(rets) / n
        var_r = sum((x - mean_r) ** 2 for x in rets)
        for bench, key in (("SPY", "beta_spy"), ("IEF", "beta_ief")):
            b = []
            for i in range(1, len(days)):
                j, jp = panel.idx(sessions[i]), panel.idx(sessions[i - 1])
                b.append(panel.close[bench][j] / panel.close[bench][jp] - 1.0)
            mean_b = sum(b) / n
            var_b = sum((x - mean_b) ** 2 for x in b)
            if var_b > 0:
                cov = sum((rets[k] - mean_r) * (b[k] - mean_b) for k in range(n))
                beta = cov / var_b
                betas[key] = beta
                if bench == "SPY" and var_r > 0:
                    betas["r2_spy"] = (cov * cov) / (var_r * var_b)

    return {
        "mean_cash_weight": mean_cash_weight,
        "cash_return_annualized": 0.0,
        "cash_return_note": ("ledger credits no interest on idle settlement "
                             "cash by design; reserve carry is in NAV"),
        "trade_count": sum(1 for f in ledger.fills if f.shares_filled > 0),
        "mean_trade_notional": mean_trade_notional,
        "median_trade_notional": median_trade_notional,
        "beta_spy": betas["beta_spy"],
        "beta_ief": betas["beta_ief"],
        "r2_spy": betas["r2_spy"],
        "scope_note": ("whole path only; per-fold slices share one continuous "
                       "ledger so cash weight / trade notional are not separable"),
    }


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
        "report_list": report_list_stats(panel, days, ledger),
        "real_cagr": real_cagr_report([d.session for d in days],
                                      [d.nav for d in days]),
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
