"""Matched daily replay for the sealed RAWEW13v2 research book."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RESULTS = ROOT / "campaign/results"
SPLIT = pd.Timestamp("2017-01-01")
PINS = {
    "brwt10": "b0a0bd99338e2bb4", "brwt7": "680c5468856361c8",
    "brwt5": "ca5151f346524469", "C5ng": "3d2b80691ef7a448",
    "C5ngsum": "0f572f6f8fea2c0d", "A5r2": "7ec85336e7f7d00f",
    "a6r7": "e281e8c4cc5682fb", "QAxasts": "c40d008ddbf7c579",
    "carryv2": "03f4d0e099da9759", "dualmom": "7462a8dfa391b18f",
    "diescrack": "1b07ad09049b0b11", "CFX4": "0e448b301fba08c7",
}
WINDOWS = [
    ("2023-12-28", "2024-01-11"), ("2018-06-20", "2018-06-25"),
    ("2026-03-10", "2026-03-17"),
]


def check(path, digest):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if not actual.startswith(digest):
        raise ValueError(f"Unexpected SHA256 for {path}: {actual}")


def pinned(path, digest):
    check(path, digest)
    frame = pd.read_csv(path, index_col=0, parse_dates=True)
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError(f"Invalid dates in {path}")
    return frame["ret"] if "ret" in frame else frame.iloc[:, 0]


def prices():
    path = ROOT / "tools/quant/hedge_fund_strats/data_fred"

    def price(name, digest):
        x = pinned(path / f"{name}.csv", digest)
        return x[x > 0]

    return (price("brent", "d976280fea7b31c1"), price("wti_full", "b6a2341fada3232e"),
            price("natgas", "e107c359d2fde668"))


def drift(returns, fit, lag=1):
    if lag < 1:
        raise ValueError("Weights must precede the scored return")
    capital = (1 + returns).cumprod().shift(lag, fill_value=1).mul(fit)
    return capital.div(capital.sum(axis=1), axis=0)


def net(returns, weights, bps=6.4):
    if not (returns.index.equals(weights.index) and returns.columns.equals(weights.columns)):
        raise ValueError("Mismatched return and weight axes")
    w = weights.to_numpy()
    if (not np.isfinite(w).all() or not np.isfinite(returns.to_numpy()).all()
            or w.min() < 0 or np.max(abs(w.sum(axis=1) - 1)) > 1e-12
            or weights["CFX4"].ne(0).any()):
        raise ValueError("Invalid portfolio or input")
    # Exactly the benchmark convention, including free opening inventory.
    cost = weights.diff().abs().sum(axis=1) * bps / 1e4
    return (returns * weights).sum(axis=1) - cost, cost


SEALS = {
    "FINDINGS_PRECOMMIT.md": "afbfa08d824ccdd63ba786749fa70a713d2495a354fe0f4beecd73d9e34e3054",
    "RESERVE_PRECOMMIT.md": "48d29bb72b0e68f170e1080c37f147222b65cb51a600748d3547a72354cdfa26",
    "LEG_PRECOMMIT.md": "2e3be9cab274c4fcea8cec6635704617d0ad1968a75fbef90a08c163e09ecc4f",
    "DIVERSITY_PRECOMMIT.md": "64400cddaa3f18ecf205ffa4aae7c849f536a22db68435dd43ad89fdb72b6f87",
}


def inputs():
    for name, seal in SEALS.items():
        check(HERE / name, seal)

    from campaign.scripts.rawew13v2_build import PATHS

    weights = RESULTS / "RAWEW13v2_IS_SR_weights.csv"
    check(weights, "2b0f5fbc43113149")
    fit = pd.read_csv(weights, index_col=0).iloc[:, 0].loc[list(PINS)]
    frozen = pinned(RESULTS / "GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv",
                    "a8ed233bd0f6fd5d")
    panel = {k: pinned(ROOT / PATHS[k], digest).dropna() for k, digest in PINS.items()}
    panel["C5ngsum"] = panel["C5ngsum"].loc[:"2026-08-24"]
    r = pd.DataFrame(panel).loc["2008-03-31":"2026-08-28"].fillna(0)
    c = drift(r, fit)
    baseline, _ = net(r, c)
    if not baseline.index.equals(frozen.index) or abs(baseline - frozen).max() >= 1e-12:
        raise ValueError("Benchmark reconstruction failed")
    return r, fit, c, frozen


def sharpe(r):
    return float(np.sqrt(252) * r.mean() / r.std(ddof=1))


def stats(r):
    if not np.isfinite(r).all() or (r <= -1).any():
        raise ValueError("Invalid return path")
    log = np.log1p(r)
    wealth = (1 + r).cumprod()
    annual = np.expm1(log.groupby(r.index.year).sum())
    return dict(n=len(r), sr=sharpe(r), ann=float(np.expm1(252 * log.mean())),
                mdd=float((wealth / wealth.cummax() - 1).min()),
                worst_year=float(annual.min()), negative_years=int((annual < 0).sum()))


def drag(cost, reference):
    inc = (cost - reference) * 1e4
    return dict(extra_bp=float(inc.mean() * 252),
                rolling_bp=float(inc.rolling(252).sum().max()))


def paired(a, b, length, draws=10_000, seed=20261223, alpha=.05):
    """Circular block pairs. Sum block moments instead of allocating draws × sessions."""
    if not a.index.equals(b.index) or not 1 <= length <= len(a):
        raise ValueError("Invalid pairing or block length")
    n = len(a)
    x, y = a.to_numpy(), b.to_numpy()
    moments = np.column_stack([x, x*x, np.log1p(x), y, y*y, np.log1p(y)])
    total = np.vstack([np.zeros(6), np.tile(moments, (2, 1)).cumsum(axis=0)])
    per_draw = (n + length - 1) // length
    widths = np.full(per_draw, length)
    widths[-1] = n - (per_draw - 1) * length
    rng = np.random.default_rng(seed)
    chunks = []
    for i in range(0, draws, 256):
        start = rng.integers(n, size=(min(draws-i, 256), per_draw))
        chunks.append((total[start + widths] - total[start]).sum(axis=1))
    s1, ss1, l1, s2, ss2, l2 = np.vstack(chunks).T

    def sr(s, ss):
        return s / n * np.sqrt(252 * (n - 1) / (ss - s*s/n))

    delta = sr(s1, ss1) - sr(s2, ss2)
    growth = np.exp(l1 * 252 / n) - np.exp(l2 * 252 / n)
    return {key: np.quantile(v, [alpha / 2, 1 - alpha / 2]).tolist()
            for key, v in [("sr", delta), ("ann", growth)]}


def evaluate(r, books, primary="M"):
    after = r.index >= SPLIT
    no20 = after & (r.index.year != 2020)
    returns, fees, scores = {}, {}, {}
    for key, w in books.items():
        returns[key], fees[key] = net(r, w)
    c = returns["C"]
    for key, x in returns.items():
        scores[key] = dict(full=stats(x), evaluation=stats(x[after]),
                           ex2020=sharpe(x[no20]) - sharpe(c[no20]),
                           dsr=sharpe(x[after]) - sharpe(c[after]),
                           **drag(fees[key], fees["C"]))
    m = scores[primary]
    x = returns[primary]
    windows = [float((x - c).loc[u:v].sum()) for u, v in WINDOWS]
    ci = {str(k): paired(x[after], c[after], k) for k in [5, 21, 63]}
    gates = dict(
        G0=max(windows) > 0, G1=m["dsr"] >= .15,
        G2=m["full"]["ann"] >= max(.20, scores["C"]["full"]["ann"] - .005),
        G3=m["full"]["mdd"] >= scores["C"]["full"]["mdd"] - .01,
        G4=m["extra_bp"] <= 50, G5=m["rolling_bp"] <= 75,
        G6=max(scores[k]["dsr"] for k in ["P", "N"]) < .15,
        G7=m["dsr"] - scores["V"]["dsr"] >= .05,
        ex2020=m["ex2020"] >= .15, years=m["full"]["negative_years"] == 0,
        interval=ci["21"]["sr"][0] > 0,
    )
    omitted = {}
    for year in sorted(set(r.index[after].year)):
        mask = after & (r.index.year != year)
        omitted[str(year)] = sharpe(x[mask]) - sharpe(c[mask])
    doubled = sharpe((x - fees[primary])[after]) - sharpe((c - fees["C"])[after])
    return dict(arms=scores, windows=windows, gates=gates, intervals=ci,
                omit_year=omitted, double_cost_dsr=doubled)
