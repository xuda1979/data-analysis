"""Retrospective V7.1 deployment comparison. Never writes the frozen ledger."""

from pathlib import Path

import numpy as np
import pandas as pd

SPLIT = pd.Timestamp("2017-01-01")
GROSS = 1.6
COST = 6.4e-4
CALL = 0.053
SPREADS = (
    "brwt7", "RB_hobr_crack", "inter_gasreg", "calendar_vixterm_",
    "crack_crack321", "inter_dieseljet", "diescrack", "cnpair_", "D_xlu_ief",
)


def inputs(root=Path("campaign")):
    path = root / "work_backtest_oos"
    a, b = (pd.read_csv(path / f"OPT_20V{v}_weights.csv", index_col=0)["w"]
            for v in ("7", "71"))
    if not a.index.equals(b.index) or len(a) != 20 or not a.index.is_unique:
        raise ValueError("Expected aligned V7.0 and V7.1 weights")
    data = {}
    for name in a.index:
        raw = pd.read_csv(root / name, index_col=0, parse_dates=True)
        r = raw["ret"] if "ret" in raw else raw.iloc[:, 0]
        data[name] = r.replace([np.inf, -np.inf], np.nan).dropna()
    panel = pd.DataFrame(data).sort_index().loc["2009":].fillna(0.0)
    return panel, a.to_numpy(), b.to_numpy()


def project(scores):
    """Proportional redistribution subject to a 0.5% floor and 15% cap."""
    if (scores.ndim != 2 or not 7 <= scores.shape[1] < 200 or
            not np.isfinite(scores).all() or np.any(scores <= 0)):
        raise ValueError("Need a feasible number of sleeves and finite positive scores")
    scores = scores / scores.sum(axis=1, keepdims=True)
    lo = np.zeros((len(scores), 1))
    # At the upper bound at least seven sleeves hit 15%, bracketing unit mass.
    hi = .15 / np.partition(scores, -7, axis=1)[:, -7, None]
    for _ in range(50):
        m = (lo + hi) / 2
        less = np.clip(scores * m, .005, .15).sum(axis=1, keepdims=True) < 1
        lo, hi = np.where(less, m, lo), np.where(less, hi, m)
    return np.clip(scores * hi, .005, .15)


def rotation(panel, *, activity=True, recycle=True, lag=1):
    """All decisions after the fit window are adapted to the lagged panel."""
    if (not panel.index.is_monotonic_increasing or not panel.index.is_unique
            or not np.isfinite(panel.to_numpy()).all()):
        raise ValueError("Need a finite chronological panel")
    train = panel[panel.index < SPLIT]
    if train.empty or lag < 1:
        raise ValueError("Need pre-2017 history and positive lag")
    losses = -panel.clip(upper=0)
    mean_loss = -train.clip(upper=0).mean()
    smoothed = panel.ewm(halflife=252).mean().shift(lag).fillna(train.mean())
    prior = (.75 * train.mean() + .25 * smoothed).clip(lower=1e-7) ** 1.5
    if activity:
        recent = losses.ewm(halflife=10).mean().shift(lag).fillna(mean_loss)
        prior *= np.exp(((recent - mean_loss) / .002).clip(-2, 2))
    base = pd.DataFrame(project(prior.to_numpy()), index=panel.index, columns=panel.columns)
    shadow = base.ewm(halflife=2).mean()
    if not recycle:
        return shadow.to_numpy()
    pnl = (GROSS * shadow * panel).rolling(21, min_periods=1).sum().shift(lag).fillna(0)
    decay = np.exp(-(pnl / .0125 - 1).clip(0, 2))
    return project((shadow * decay).to_numpy())


def incumbent(panel, a, b):
    """Historic V7.1 rule with monthly rebalance and normalized daily drift."""
    target = np.empty(panel.shape, dtype=float)
    current = a.copy()
    prev = None
    for i, (d, r) in enumerate(zip(panel.index, panel.to_numpy())):
        if (d.year, d.month) != prev:
            current = a if d < pd.Timestamp("2024-10-01") else b
        target[i] = current
        current = current * (1 + r) / (1 + current @ r)
        prev = d.year, d.month
    return target


def replay(panel, w, cost=COST, legacy=False):
    if w.shape != panel.shape or np.any(w < 0) or not np.allclose(w.sum(1), 1, rtol=0, atol=1e-10):
        raise ValueError("Invalid outer allocations")
    r = panel.to_numpy()
    pnl = (w * r).sum(1)
    drift = w * (1 + r) / (1 + pnl[:, None])
    traded = abs(w - np.vstack([np.zeros_like(w[0]), drift[:-1]]))
    if legacy:
        # The old deployment script misses every spread, skips opening and
        # charges turnover on unscaled weights. For reproduction only.
        traded[0] = 0
    else:
        legs = np.array([1 + Path(n).stem.startswith(SPREADS) for n in panel.columns])
        traded *= GROSS * legs
    return pd.Series(GROSS * pnl - (GROSS - 1) * CALL / 252 - cost * traded.sum(1),
                     index=panel.index)


def stats(r):
    m = (1 + r).resample("ME").prod() - 1
    nav = (1 + r).cumprod()
    return [12 * m.mean(), np.sqrt(12) * m.mean() / m.std(),
            (nav / nav.cummax().clip(lower=1) - 1).min(),
            (m < 0).sum(), ((1 + r).resample("YE").prod() < 1).sum()]


def paired(base, new, block=6, draws=20000):
    """Paired circular moving blocks of compounded calendar months."""
    if (not base.index.equals(new.index) or base.empty or
            base.isna().any() or new.isna().any()):
        raise ValueError("Both series must cover the same dates")
    m = (1 + pd.concat([base, new], axis=1)).resample("ME").prod().to_numpy() - 1
    n = len(m)
    rng = np.random.default_rng(713)
    start = rng.integers(n, size=(draws, (n + block - 1) // block, 1))
    indices = (start + np.arange(block)).reshape(draws, -1)[:, :n] % n
    x = m[indices]
    ann = x.mean(1) * 12
    sr = ann / (x.std(1, ddof=1) * np.sqrt(12))
    # Allow for five inspected challenger paths, each with two outcomes.
    tail = .025 / 10
    return np.quantile(np.column_stack([ann[:, 1] - ann[:, 0], sr[:, 1] - sr[:, 0]]),
                       [tail, .025, .975, 1 - tail], axis=0)


def main():
    panel, a, b = inputs()
    print("Panel", panel.index.min(), panel.index.max(), len(panel))
    print("Net annual arithmetic, monthly Sharpe, daily drawdown, losing months and years")
    print("Interval rows: adjusted low, nominal low, nominal high, adjusted high")
    print("Interval columns: annual arithmetic return difference, monthly Sharpe difference")
    for omit_c4 in [False, True]:
        if omit_c4:
            keep = [Path(n).stem != "C4_construct_v2" for n in panel.columns]
            panel = panel.loc[:, keep]
            a, b = (w[keep] / w[keep].sum() for w in (a, b))
        v = incumbent(panel, a, b)
        arms = {"V7.1": v, "rotation": rotation(panel),
                "no recycling": rotation(panel, recycle=False),
                "prior only": rotation(panel, activity=False, recycle=False)}
        if not omit_c4:
            arms.update({"V7.0": incumbent(panel, a, a),
                         "no activity": rotation(panel, activity=False),
                         "lag 2": rotation(panel, lag=2)})
            legacy = replay(panel, v, legacy=True).loc[SPLIT:]
            print("V7.1 historic cost convention", np.round(stats(legacy), 6))
        for k in [1, 2]:
            print("omit C4", omit_c4, "cost multiple", k)
            paths = {name: replay(panel, w, cost=k*COST) for name, w in arms.items()}
            for name, r in paths.items():
                print(name, "fit", np.round(stats(r[r.index < SPLIT]), 6),
                      "2017+", np.round(stats(r.loc[SPLIT:]), 6))
                if name not in ("rotation", "no recycling", "prior only"):
                    continue
                if name == "no recycling" and not omit_c4 and k == 1:
                    delta = paired(paths["prior only"].loc[SPLIT:], r.loc[SPLIT:])
                    print("Increment over prior only", np.round(delta, 6))
                for block in ([6] if omit_c4 or k == 2 else [3, 6, 12]):
                    ci = paired(paths["V7.1"].loc[SPLIT:], r.loc[SPLIT:], block)
                    print("block", block, np.round(ci, 6))


if __name__ == "__main__":
    main()
