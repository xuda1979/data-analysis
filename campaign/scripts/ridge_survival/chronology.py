"""Offline audit of the development forecast chronology. No prospective inputs."""

from unittest.mock import patch

import numpy as np

from scripts import champion_etf as etf
from scripts.ridge import model as ridge
from scripts.ridge.screen import bars as archive_bars
from scripts.ridge_funding import joint, paths
from scripts.ridge_memory import rule as memory
from scripts.ridge_resources import energy, follow, panel, spot
from scripts.ridge_resources import rule as resources
from scripts.ridge_retest import rule as retest
from scripts.ridge_review import rule as response
from scripts.ridge_rotation import rule as rotation
from scripts.ridge_survival import rule as survival
from scripts.ridge_transfer import increment, model


def _through(core, bars, data, marks, end):
    """Actually remove every later mark, ex-date, volume and decision."""
    p, v, _, events, _ = data
    p = p.loc[:end].copy()
    v = v.loc[:end].copy()
    core = core.loc[:end].copy()
    bars = [frame.loc[:end].copy() for frame in bars]
    marks = marks.loc[:end].copy()
    e = {d: rows for d, rows in events.items() if d <= end}
    original = {d: [row for row in rows if row[0] in etf.TRADED] for d, rows in e.items()}
    decisions = panel.DECISIONS[panel.DECISIONS <= end]
    reference = etf.signals(core, baseline=True)
    guard = ridge.guard(core, original, ridge.ridge(core))
    base = memory.targets(core, rotation.targets(core, guard))
    prior = response.targets(core, base)
    candidate = retest.overlay(
        retest.auction(core, prior, bars), retest.pressure(bars, "open", 42), "rotation"
    ).loc[decisions]
    transfer = next(
        w for key, w in increment.proposals(p, original, candidate) if key == "difference_42_free"
    )
    parents = {"retest": candidate, "increment": transfer}
    metal = next(w for key, w in resources.proposals(p, v, e, parents) if key == follow.METAL)
    books = {k: w.reindex(columns=panel.ASSETS, fill_value=0.0) for k, w in parents.items()}
    books["metal"] = metal
    books["event"] = next(w for key, w in spot.proposals(marks, books) if key == energy.EVENT)
    books["reference"] = reference.loc[decisions].reindex(columns=panel.ASSETS, fill_value=0.0)
    clock = decisions[3:]
    # The research modules request a complete fixed calendar. Shorten
    # only their lookup calendar for a single-threaded offline prefix replay.
    with patch.object(paths, "CLOCK", clock), patch.object(joint, "CLOCK", clock):
        x, y, s = paths.forecasts(p, e, candidate)
        z = joint.labels(p, e, candidate)
        common = joint.forecasts(x, z)
        score = s | common
        labels = y | z
        books[joint.PREVIOUS] = paths.switch(books["event"], s["surrender"], "shift")
        with patch.object(survival, "CLOCK", clock):
            features = survival.features(p, e, candidate)
            outcomes = survival.responses(p, e)
            forecasts = survival.fit(features, outcomes)
            books.update(survival.proposals(p, e, books["event"], forecasts))
            labels["lasting"] = outcomes["lasting"]
            score.update({"_".join(key): v for key, v in forecasts.items()})
    return books, labels, score


def _compare(before, after):
    if not before.index.equals(after.index) or list(before) != list(after):
        raise ValueError("Unmatched prefix")
    if not np.isfinite(before).all().all():
        raise ValueError("Missing prefix")
    np.testing.assert_allclose(before, after, rtol=0, atol=1e-12, equal_nan=False)
    return float(np.max(abs(before.to_numpy() - after.to_numpy())))


def _maturity(data, target):
    """Remove the decision close and every subsequent return before reconstructing labels."""
    p, _, _, e, _ = data
    clock = panel.CLOCK
    refits = {}
    error = 0.0
    for day in range(504, len(clock), 21):
        yesterday = clock[day - 1]
        events = {d: rows for d, rows in e.items() if d <= yesterday}
        with (
            patch.object(paths, "CLOCK", clock[:day]),
            patch.object(survival, "CLOCK", clock[:day]),
        ):
            labels = survival.responses(p.loc[:yesterday].copy(), events)
        stop = day - 44
        first = max(126, stop - 1008)
        end = stop - 1
        if end + 42 + 2 != day - 1:
            raise ValueError("Training exit crossed the decision boundary")
        for name, value in labels.items():
            if value.shape != (day, 5) or not np.isnan(value[stop:]).all():
                raise ValueError("Incomplete label mask")
            diff = np.abs(value[first:stop] - target[name][first:stop])
            if not np.isfinite(diff).all() or diff.max() > 1e-12:
                raise ValueError("Truncated training value mismatch")
            error = max(error, float(diff.max()))
        refits[str(clock[day].date())] = {
            "first_origin": str(clock[first].date()),
            "last_origin": str(clock[end].date()),
            "last_exit": str(yesterday.date()),
        }
    return {"refits": len(refits), "max_abs_error": error, "cutoffs": refits}


def audit(core_dir, data, marks, expected):
    """Expected contains the full-clock controls and any checked proposals."""
    full = etf.read_prices(core_dir / "extension.csv")
    bars = archive_bars(full, core_dir / "session.csv")
    full = full.loc[: etf.CUTOFF]
    bars = [frame.loc[: etf.CUTOFF] for frame in bars]
    if not full.loc[panel.HISTORY, etf.TRADED].equals(data[0].loc[:, etf.TRADED]):
        raise ValueError("Mismatched core history")
    first = panel.CLOCK[504]
    cuts = [
        panel.CLOCK[503],
        first,
        panel.CLOCK[524],
        panel.CLOCK[525],
        *np.array(["2020-03-23", "2023-05-05", "2024-05-28", "2026-06-02"], dtype="datetime64[ns]"),
        panel.CLOCK[504::21][-1],
    ]
    all_books, target, scores = _through(full, bars, data, marks, panel.CLOCK[-1])
    if len(all_books) != 42 or len(scores) != 23 or len(target) != 6:
        raise ValueError("Expected five controls, prior leader and 36 survival books")
    error = max(_compare(v, expected[k]) for k, v in all_books.items())
    keys = set(all_books)
    del all_books
    result = {}
    for end in cuts:
        end = panel.CLOCK[panel.CLOCK.get_loc(end)]
        books, labels, forecast = _through(full, bars, data, marks, end)
        if set(books) != keys:
            raise ValueError("Changed prefix family")
        delta = max(_compare(v, expected[k].loc[:end]) for k, v in books.items())
        n = len(books["event"]) - 3
        for key, y in labels.items():
            last = n - paths.H - 2
            if not np.isnan(y[last:]).all() or not np.isfinite(y[62:last]).all():
                raise AssertionError("Wrong label boundary")
            np.testing.assert_allclose(y[:last], target[key][:last], rtol=0, atol=1e-12)
        for key in scores:
            np.testing.assert_allclose(
                forecast[key], scores[key][:n], rtol=0, atol=1e-12, equal_nan=False
            )
        result[str(end.date())] = {"decisions": n + 3, "max_target_error": delta}
        del books, labels, forecast
    # Change the strategy context on the same observations. This is an
    # attribution test only and has no trading, trial selection or scoring.
    p, _, _, e, _ = data
    e = {d: [a for a in rows if a[0] in model.NAMES] for d, rows in e.items()}
    reduced = []
    for name in ("retest", "reference"):
        x, _ = model.observations(p, e, expected[name], paths.H)
        reduced.append(x["price"][126:])
    count = np.sum(np.abs(reduced[0] - reduced[1]) > 1e-12, axis=(0, 1))
    if np.any(count[:5]) or not np.all(count[5:] > 0):
        raise AssertionError("Unexpected portfolio sensitivity in controls")
    return {
        "maturity": _maturity(data, target),
        "reduced_columns_changed_when_swapping_strategy": count.tolist(),
        "full_rebuild_max_error": error,
        "prefixes": result,
        "targets_per_prefix": len(keys),
        "first_fit": str(first.date()),
        "label_types": list(target),
        "score_count": len(scores),
    }
