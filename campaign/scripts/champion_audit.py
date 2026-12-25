"""Independent ledger and controlled replays of the frozen GOAL100 ITER61 claim.

Run from the repository root with python campaign/scripts/champion_audit.py.
This checks historical arithmetic and constructs diagnostics, never a live book.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "scripts"

from . import rawew13v2_build as b
from .champion_bond import bond_replay_errors, corrected_bond
from .champion_gas import corrected_gas, gas_replay_errors, timing_only_gas
from .champion_jet import historical_jet, corrected_jet
from .champion_oil import corrected_oil, oil_replay_errors, timing_only_oil
from .champion_other import corrected_other, other_replay_errors, timing_only_other

ENERGY = (*b.BRWT_BLOCK, *b.NG_BLOCK, "diescrack")
RECOVERED = (*ENERGY, "QAxasts", "a6r7")
START = pd.Timestamp("2008-03-31")
SEED = 761


def ledger(panel, weights, *, legacy=False, risky=None):
    """Independent dollar holdings, with no optimizer or builder weight formula.

    Allow no negative capital to compound. A sleeve insolvency invalidates a
    complete-path Sharpe. Drift requires no trades in a 1x buy-and-hold book.
    For the proxy charge a one-way initial allocation fee and mark at the end.
    """
    if (panel.empty or not panel.columns.equals(weights.index) or
            not panel.index.is_unique or not panel.index.is_monotonic_increasing or
            panel.index.hasnans or not np.isfinite(panel.to_numpy()).all() or
            not np.isfinite(weights).all() or (weights < 0).any() or
            abs(weights.sum() - 1) > 1e-12):
        raise ValueError("Invalid panel, labels or starting allocation")
    balance = weights.to_numpy(copy=True, dtype=float)
    allocation = np.empty(panel.shape)
    returns = np.empty(len(panel))
    initial = float(weights.loc[list(risky)].sum()) if risky is not None else 1.0
    for i, row in enumerate(panel.to_numpy()):
        before = balance.sum()
        allocation[i] = balance / before
        if (row[balance > 0] <= -1).any():
            raise ValueError(f"Sleeve exhausted on {panel.index[i].date()}")
        balance *= 1 + row
        gross_factor = balance.sum() / before
        if legacy:
            change = abs(allocation[i] - allocation[i-1]).sum() if i else 0.0
            returns[i] = gross_factor - 1 - change * 0.00064
        else:
            returns[i] = gross_factor * (1 - (0.00064 * initial if i == 0 else 0)) - 1
    return (pd.Series(returns, index=panel.index, name="ret"),
            pd.DataFrame(allocation, index=panel.index, columns=weights.index))


def _combine(base, replacements, cash=()):
    # Use the exact original comparison clock. Zero marks stand for inactive
    # sleeves, closed calendars, and explicitly identified missing coverage.
    out = base.copy()
    for name, values in replacements.items():
        x = values.loc[START:b.VINTAGE_END]
        if (x.empty or x.index.hasnans or not x.index.is_monotonic_increasing or
                not x.index.is_unique or not np.isfinite(x).all() or
                not x.index.isin(out.index).all()):
            raise ValueError(f"Invalid or out-of-calendar corrected marks for {name}")
        out[name] = x.reindex(out.index, fill_value=0.0)
    for name in cash:
        out[name] = 0.0
    return out


def corrected_panel(base, lag):
    updates = {**corrected_oil(lag), **corrected_gas(lag), "diescrack": corrected_jet(lag),
               **corrected_other(lag), **corrected_bond(lag)}
    if set(updates) != set(RECOVERED):
        raise ValueError("Unexpected sleeve coverage")
    return _combine(base, updates, cash=set(base) - set(updates))


def sharpe(r, periods=252):
    if len(r) < 2 or not np.isfinite(r).all() or r.std(ddof=1) <= 0:
        raise ValueError("Sharpe needs finite nonconstant returns")
    return float(np.sqrt(periods) * r.mean() / r.std(ddof=1))


def cash_proxy(index):
    """Sensitivity only. Last strictly prior 3-month yield on the 252-row basis."""
    path = Path(__file__).resolve().parents[2] / "research/data/panel/DGS3MO.csv"
    yields = pd.read_csv(path, index_col="observation_date", parse_dates=True)["DGS3MO"].dropna()
    if not yields.index.is_unique or not yields.index.is_monotonic_increasing:
        raise ValueError("Unexpected Treasury calendar")
    before = index - pd.Timedelta(days=1)
    rates = yields.reindex(before, method="ffill", tolerance=pd.Timedelta(days=7))
    if not np.isfinite(rates).all():
        raise ValueError("Missing cash rate")
    return pd.Series(rates.to_numpy() / 25200, index=index)


def metrics(r):
    nav = (1 + r).cumprod()
    months = (1 + r).groupby(r.index.to_period("M")).prod() - 1
    years = (1 + r).groupby(r.index.year).prod() - 1
    return {
        "rows": len(r), "sharpe": sharpe(r), "monthly_sharpe": sharpe(months, 12),
        "sharpe_over_tbill_proxy": sharpe(r - cash_proxy(r.index)),
        "ann_252": float(nav.iloc[-1] ** (252 / len(r)) - 1),
        "drawdown": float((nav / nav.cummax().clip(lower=1) - 1).min()),
        "negative_years": int((years < 0).sum()),
        "lag1": float(r.autocorr(1)),
    }


def interval(r, block=21, draws=10000):
    """Circular block percentile interval conditional on this selected path."""
    x = r.to_numpy()
    rng = np.random.default_rng(SEED)
    chunk = 100
    estimates = np.empty(draws)
    n = len(x)
    for start in range(0, draws, chunk):
        size = min(draws - start, chunk)
        first = rng.integers(n, size=(size, (n + block - 1) // block, 1))
        idx = ((first + np.arange(block)) % n).reshape(size, -1)[:, :n]
        sample = x[idx]
        estimates[start:start+size] = np.sqrt(252) * sample.mean(1) / sample.std(1, ddof=1)
    return np.quantile(estimates, [0.025, 0.975]).tolist()


def _breaches(panel):
    return {n: {"date": str(panel[n].idxmin().date()), "return": float(panel[n].min())}
            for n in panel if panel[n].min() <= -1}


def audit():
    saved, w, original, _, replay_error, refit_drift = b.verify_frozen()
    if START != saved.index[0] or b.VINTAGE_END != saved.index[-1] or len(saved) != 4806:
        raise ValueError("Unexpected frozen calendar")
    base = original.fillna(0)
    frozen, allocation = ledger(base, w, legacy=True)
    err = b.check_series(saved, frozen, "independent dollar ledger")
    jet = b.load(b.PATHS["diescrack"]).loc[:b.VINTAGE_END]
    errors = {**oil_replay_errors(), **gas_replay_errors(), **other_replay_errors(),
              **bond_replay_errors(), "diescrack": b.check_series(jet, historical_jet(), "jet")}
    if set(errors) != set(RECOVERED) or not max(errors.values()) < 1e-12:
        raise ValueError("Raw replay coverage mismatch")
    pnl = (base * allocation).sum()
    report = {
        "status": "historical_arithmetic_reproduced_performance_claim_rejected",
        "annualization": 252, "risk_free": 0, "frozen_sha256": b.PINS,
        "replay_max_abs": replay_error, "independent_max_abs": err,
        "refit_weight_max_abs": refit_drift, "sleeve_replay_max_abs": errors,
        "oil_initial": float(w.loc[list(b.BRWT_BLOCK)].sum()),
        "oil_peak": float(allocation[list(b.BRWT_BLOCK)].sum(axis=1).max()),
        "energy_pnl_share_before_outer_cost": float(pnl[list(ENERGY)].sum() / pnl.sum()),
        "cash_slots": sorted(set(base) - set(RECOVERED)),
        "proxy_cash_initial": float(1 - w.loc[list(RECOVERED)].sum()),
        "breaches": {}, "scenarios": {},
    }
    paths = {"frozen": saved}
    timing = {**timing_only_oil(), **timing_only_gas(), "diescrack": historical_jet(True),
              **timing_only_other()}
    paths["timing_only"] = ledger(_combine(base, timing), w, legacy=True)[0]
    # Isolate the effect of delaying just the Brent/WTI signals and sizing.
    delayed = {**timing, **timing_only_oil(info_lag=1)}
    paths["timing_plus_oil_lag"] = ledger(_combine(base, delayed), w, legacy=True)[0]
    paths["oil_only"] = ledger(_combine(base, corrected_oil(1)), w, legacy=True)[0]
    panel_one = None
    for lag in (0, 1, 2, 5, 10):
        panel = corrected_panel(base, lag)
        key = f"proxy_lag_{lag}"
        breaches = _breaches(panel)
        if breaches:
            report["breaches"][key] = breaches
            continue
        paths[key], allocations = ledger(panel, w, risky=RECOVERED)
        if lag == 1:
            # Same original starting weights, now initialized at the actual
            # split instead of carrying balances simulated over the fit span.
            paths["restart_2017"] = ledger(panel.loc[b.IS_END:], w, risky=RECOVERED)[0]
            panel_one = panel
            report["primary_proxy"] = {
                "lag": lag, "worst_day": str(paths[key].idxmin().date()),
                "worst_return": float(paths[key].min()),
                "last_opening_gas_weight": float(allocations[list(b.NG_BLOCK)].iloc[-1].sum()),
            }
            # Isolate the accounting corrections from parking unrecoverable
            # sleeves in cash. This mixed path still has known vintage defects.
            mixed = base.copy()
            mixed[list(RECOVERED)] = panel[list(RECOVERED)]
            paths["keep_unverified"] = ledger(mixed, w, legacy=True)[0]
    for key, r in paths.items():
        report["scenarios"][key] = {
            "all": metrics(r), "post_2016": metrics(r.loc[b.IS_END:]),
            "annual_returns": {str(y): float((1 + x).prod() - 1) for y, x in r.groupby(r.index.year)},
        }
    report["pre_2017_frozen"] = metrics(saved[saved.index < b.IS_END])
    report["conditional_intervals"] = {
        f"{key}_{size}": interval(paths[key], size)
        for key in ("frozen", "proxy_lag_1") if key in paths for size in (21, 63)
    }
    return report, pd.DataFrame(paths), panel_one


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="new directory for JSON and daily CSV files")
    args = parser.parse_args()
    result, paths, panel = audit()
    text = json.dumps(result, indent=2, allow_nan=False, sort_keys=True)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "audit.json").write_text(text + "\n", encoding="utf-8")
        paths.to_csv(args.output / "daily.csv", index_label="date")
        if panel is not None:
            panel.to_csv(args.output / "proxy_sleeves.csv", index_label="date")
    print(text)


if __name__ == "__main__":
    main()
