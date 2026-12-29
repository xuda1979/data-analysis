"""Direct window checks, starting at the frozen Response target."""

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as window

from . import check_area, check_pairs

FIRST = "2016-12-29"


def total(a, n):
    return window(a, n, axis=0).sum(axis=-1)


def retention(w, mode, n):
    q = w.to_numpy()
    # At origination i, compare every requested holding with i-1.
    old = q[: -n - 1]
    requests = np.maximum(q[1:-n] - old, 0)
    low = window(q[1:], n + 1, axis=0).min(axis=-1)
    surviving = np.maximum(low - old, 0)
    retained = (0.25 + total(surviving, 126)) / (0.5 + total(requests, 126))
    out = w.copy()
    size = len(retained)
    values = q[-size:].copy()
    if mode == "spare":
        edge = (2 * retained - 1).clip(0, 1)
        growth = np.minimum(edge[:, 0], edge[:, 1])
        gold = edge[:, 2]
        cash = np.clip(0.95 - values.sum(axis=1), 0, 0.2)
        values[:, 0] += np.where(growth > gold, cash * growth, 0)
        values[:, 2] += np.where(gold > growth, cash * gold, 0)
    else:
        part = {"growth": slice(2), "defense": slice(2, None), "all": slice(None)}[mode]
        reduced = 0.5 * (1 - retained) * (values - low[-size:])
        values[:, part] -= reduced[:, part]
    out.iloc[-size:] = values
    return out


def timing(p, w, mode, n):
    x = p[w.columns].to_numpy()
    q = w.to_numpy()
    # Historical instructions i >= 63 with realized marks at i+1 and i+1+n.
    revisions = np.diff(q, axis=0)[62 : -(n + 1)]
    returns = x[1:] / x[:-1] - 1
    risk = window(returns[: -(n + 1)], 63, axis=0).std(axis=-1, ddof=1) * np.sqrt(n)
    score = (x[64 + n :] / x[64:-n] - 1) * np.sign(revisions) - 0.0014
    mass = np.minimum(np.abs(revisions) * 12.5, 1)
    average = total(mass * np.clip(score / risk, -1, 1), 252) / (10 + total(mass, 252))
    signal = total(average, 5) / 5
    size = len(signal)
    new = q[-size:].copy()
    if mode in ("growth", "all"):
        diff = q[-size - 1 : -1] - new
        end = 2 if mode == "growth" else 5
        bad = np.abs(diff) * np.clip(-4 * signal, 0, 1)
        blend = bad[:, :end].sum(axis=1) / (0.04 + np.abs(diff).sum(axis=1))
        new += np.minimum(blend, 0.5)[:, None] * diff
    else:
        a, b = {"smh": (0, 1), "gld": (2, 4)}[mode]
        spread = np.clip(signal[:, a] - signal[:, b], -0.25, 0.25)
        move = spread * np.where(spread > 0, new[:, b], new[:, a])
        new[:, a] += move
        new[:, b] -= move
    out = w.copy()
    out.iloc[-size:] = new
    return out


def apply(p, w, bars, name):
    tag, mode, *rest = name.split("_")
    if tag == "area":
        return check_area.recompute(p, w, name)
    if tag in ("disp", "range"):
        return check_pairs.recompute(p, w, bars, name)
    if tag == "retain":
        return retention(w, mode, int(rest[0]))
    if tag == "wait":
        return timing(p, w, mode, int(rest[0]))
    raise ValueError("Unknown family")


def support(bars, parent, name):
    _, length, kind, source = name.split("_")
    n = int(length)
    high, low = [x[["SMH", "XLV", "XLP"]].to_numpy() for x in bars[1:3]]
    # Accumulate past bars one age at a time. Count touching bars as ties.
    count = np.zeros_like(low[n:])
    for age in range(1, n + 1):
        count += high[n - age : -age] < low[n:]
        count -= low[n - age : -age] > high[n:]
    score = total(count, 5) / (5 * n)
    a, b = score[:, 0], score[:, 1:].mean(axis=1)
    value = {"broad": np.minimum(a, b), "lead": np.minimum(a, a - b), "split": np.minimum(-a, b)}[
        kind
    ]
    out = parent.copy()
    q = parent.to_numpy()[-len(value) :].copy()
    amount = np.maximum(0, value)
    if source == "dollar":
        amount *= q[:, 4] / 4
        q[:, 4] -= amount
    else:
        amount *= np.clip(0.95 - q.sum(axis=1), 0, 0.15)
    q[:, 2 if kind == "split" else 0] += amount
    out.iloc[-len(value) :] = q
    return out


def check(actual, expected):
    if not actual.index.equals(expected.index) or list(actual) != list(expected):
        raise ValueError("Unaligned signals")
    a = actual.loc[FIRST:].to_numpy()
    b = expected.loc[FIRST:].to_numpy()
    if not len(a) or not np.isfinite(a).all():
        raise ValueError("Missing decision history")
    np.testing.assert_allclose(a, b, rtol=0, atol=1e-11, equal_nan=False)
    return float(np.abs(a - b).max())
