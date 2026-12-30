"""Require both venues and both coins at both ends of each measured hour."""

from itertools import product

import numpy as np
import pandas as pd

from ..ridge_resources import digital
from ..ridge_resources.panel import CLOCK
from . import hourly

DESIGN = list(
    product(("raw", "half"), ("pressure", "reversal"), (3, 7), ("growth", "defense", "joint"))
)
NAMES = [f"event_{b}_{kind}_{n}_{use}" for b, kind, n, use in DESIGN]
LAGS = (5, 21, 63, 126)


def signals(marks):
    if (
        not marks.index.equals(hourly.CLOCK[: len(marks)])
        or list(marks) != digital.COLUMNS
        or not len(marks)
    ):
        raise ValueError("Unaligned hourly series")
    a = marks.to_numpy()
    if np.any(np.isinf(a)) or np.any(a <= 0):
        raise ValueError("Invalid hourly price")
    ok = marks.notna().all(axis=1)
    for coin in ("BTC", "ETH"):
        pair = marks.filter(like="_" + coin)
        ok &= pair.max(axis=1) <= 1.005 * pair.min(axis=1)
    valid = ok & ok.shift(1, fill_value=False)
    change = np.log(marks / marks.shift())
    agreed = change.min(axis=1).clip(lower=0) + change.max(axis=1).clip(upper=0)
    measured = agreed.where(valid)

    def power(n):
        # Compute directly. Tiny positive residues after a move leaves a
        # rolling sum can create spurious signs at a square-root boundary.
        padded = np.pad(measured.to_numpy(), (n - 1, 0), constant_values=np.nan)
        chunks = np.lib.stride_tricks.sliding_window_view(padded, n)
        result = np.sqrt(np.nansum(np.maximum(chunks, 0.0) ** 2, axis=1))
        result -= np.sqrt(np.nansum(np.minimum(chunks, 0.0) ** 2, axis=1))
        return pd.Series(result, index=marks.index)

    complete = valid.rolling(12).sum() >= 8
    usable = complete & complete.shift(12, fill_value=False)
    pulse = power(24) / 0.03
    late = power(12)
    early = late.shift(12)
    reversal = (np.sign(late) * np.minimum(early.abs(), late.abs()) / 0.015).where(
        early * late < 0, 0.0
    )
    ends = marks.index[marks.index.hour == 16]
    days = ends.normalize()
    signals = {}
    for kind, raw in (("pressure", pulse), ("reversal", reversal)):
        event = raw.where(usable, 0.0).loc[ends].clip(-1, 1)
        event.index = days
        if not np.isfinite(event).all():
            raise ValueError("Invalid event")
        for n in (3, 7):
            score = event.rolling(n, min_periods=1).sum() / n
            signals[kind, n] = score.reindex(CLOCK, fill_value=0.0)
    return signals, {
        "usable_marks": int(ok.sum()),
        "valid_hours": int(valid.sum()),
        "eligible_days": int(usable.loc[ends].sum()),
        "observed_days": len(ends),
        "eligible_us_days": int(usable.loc[ends].to_numpy()[days.isin(CLOCK)].sum()),
        "possible_us_days": int(days.isin(CLOCK).sum()),
    }


def apply(target, score, use):
    if (
        not score.index.equals(CLOCK)
        or not np.isfinite(score).all()
        or score.abs().max() > 1 + 1e-12
    ):
        raise ValueError("Invalid event series")
    out = target.copy()
    w = target.loc[CLOCK]
    if use in ("joint", "growth"):
        growth = w[["SMH", "QQQ"]]
        pair = growth.sum(axis=1)
        spare = (0.95 - w.sum(axis=1)).clip(lower=0)
        change = 0.30 * (score.clip(lower=0) * spare + score.clip(upper=0) * pair)
        out.loc[CLOCK, ["SMH", "QQQ"]] = growth.mul(1 + change / pair.where(pair > 0, 1.0), axis=0)
    if use in ("joint", "defense"):
        move = 0.30 * (score.clip(lower=0) * w.UUP + score.clip(upper=0) * w.GLD)
        out.loc[CLOCK, "GLD"] = w.GLD + move
        out.loc[CLOCK, "UUP"] = w.UUP - move
    return out


def proposals(parents, scores):
    for name, (b, kind, n, use) in zip(NAMES, DESIGN, strict=True):
        yield name, apply(parents[b], scores[kind, n], use)
