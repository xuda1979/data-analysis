"""Run Memory on its original calendar, plus a separate December 29 comparison."""

import argparse
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs as inputs
from ..ridge_memory import replay as parent
from . import canonical, engine, rule

HERE = Path(__file__).resolve().parent
LOCK = HERE / "LOCK.sha256"
START = parent.START.with_name("RESPONSE_start.json")
ALL = engine.ALL


def check_code():
    parent.check_code()
    if len(ALL) != 253 or not ALL[:-1].equals(inputs.CALENDAR):
        raise ValueError("Recheck the two exchange calendars")
    for entry in LOCK.read_text().splitlines():
        expected, name = entry.split("  ")
        if etf.digest(HERE / name) != expected:
            raise ValueError("Changed registered file " + name)


def completed(as_of):
    original = inputs.completed(as_of)
    # Both cohorts have the identical early close on 2027-11-26.
    extra = (ALL[-1] + pd.Timedelta(hours=16)).tz_localize("America/New_York")
    return ALL if pd.Timestamp(as_of) >= extra else original


def calendar_hash():
    return inputs.sha(ALL.to_frame(name="date").to_csv(index=False, lineterminator="\n").encode())


def links(folder):
    files = ["checkpoint.json", "net.csv", "rotation/checkpoint.json", "rotation/net.csv"]
    return {key: etf.digest(folder / key) for key in files}


def prior(previous, live, stamp, paths, checks):
    if not previous:
        raise ValueError("Supply previous Response checkpoint")
    doc = json.loads(previous.read_text())
    k = doc["observations"]
    if (
        doc["rule"] != rule.PICK
        or doc["registration"] != etf.digest(LOCK)
        or doc["calendar_sha256"] != calendar_hash()
        or not 0 <= k < len(live)
        or doc["sessions"] != max(k - 1, 0)
        or pd.Timestamp(doc["as_of"]) >= pd.Timestamp(stamp)
        or not completed(doc["as_of"]).equals(live[:k])
    ):
        raise ValueError("Wrong prior registration or clock")
    if not k:
        if etf.digest(previous) != etf.digest(START):
            raise ValueError("Expected the original Response checkpoint")
        return parent.START, None
    end = live[k - 1]
    old = previous.parent / "memory"
    if (
        doc["status"] != ("warmup" if k == 1 else "provisional")
        or doc["through"] != str(end.date())
        or doc["inputs"] != inputs.fingerprints(*paths, end)
        or doc["checks_sha256"] != inputs.prefix(checks, "date", end)
        or doc["legacy"] != links(old)
    ):
        raise ValueError("Previous observations or Memory evidence changed")
    control = json.loads((old / "checkpoint.json").read_text())
    for key in ("through", "inputs", "as_of", "checks_sha256"):
        if doc[key] != control[key]:
            raise ValueError("Divergent Memory history")
    if control["sessions"] != k:
        raise ValueError("Divergent Memory session count")
    history = None
    if k > 1:
        file = previous.with_name("net.csv")
        if etf.digest(file) != doc["net_sha256"]:
            raise ValueError("Previous daily returns changed")
        history = pd.read_csv(
            file, index_col="date", parse_dates=True, float_precision="round_trip"
        )
        if not history.index.equals(live[1:k]) or list(history) != engine.BOOKS:
            raise ValueError("Incomplete prior series")
    return old / "checkpoint.json", history


def original_window(paths, checks, folder):
    """Only at observation 253, isolate the unchanged old cohort's exact cutoffs."""
    copies = []
    for i, path in enumerate((*paths, checks)):
        stop = ALL[-2] - pd.Timedelta(days=2 if i == 2 else 0)
        copy = folder / f"prefix-{i}.csv"
        header, *rows = path.read_bytes().splitlines(keepends=True)
        cutoff = stop.date().isoformat().encode()
        copy.write_bytes(header + b"".join(row for row in rows if row.split(b",")[0] <= cutoff))
        copies.append(copy)
    return tuple(copies[:3]), copies[3]


def advance(paths, checks, live, stamp, prev, stage):
    # The frozen evaluator sees precisely its own observations, never the extra day.
    old, review = paths, checks
    if len(live) == 253:
        old, review = original_window(paths, checks, stage.parent)
    legacy = stage / "memory"
    if len(live) == 253 and json.loads(prev.read_text())["sessions"] == 252:
        # The older comparison already liquidated. Carry its verified files unchanged.
        for key in links(prev.parent):
            (legacy / key).parent.mkdir(parents=True, exist_ok=True)
            copyfile(prev.parent / key, legacy / key)
    else:
        parent.run(old, legacy, as_of=stamp, checks=review, previous=prev)
    doc = json.loads((legacy / "checkpoint.json").read_text())
    p, e, y, meta = inputs.load(*old, live[:252], review, parent.START)
    for key in ("through", "inputs", "sessions", "calendar_sha256", "checks_sha256"):
        if doc[key] != meta[key]:
            raise ValueError("Memory disagrees on " + key)
    if len(live) == 253:
        # Check the extra day against the same archive, calendar and second source.
        p, e, y = (
            etf.read_prices(paths[0]),
            etf.actions(paths[1]),
            inputs.treasury(paths[2], live[-1]),
        )
        if not p.index.equals(inputs.sessions("2007-03-01", live[-1])) or not set(e).issubset(
            p.index
        ):
            raise ValueError("Missing session or invalid distribution date")
        inputs.cross_check(p, e, live, checks)
    return p, e, y


def run(paths, output, *, as_of=None, previous=None, checks=None):
    check_code()
    if output.exists():
        raise ValueError("Use a fresh output directory")
    dev = as_of is None
    live = ALL[:0] if dev else completed(as_of)
    if not dev and pd.Timestamp(as_of) > pd.Timestamp.now(tz="UTC"):
        raise ValueError("Future observation timestamp")
    if live.empty and (checks is not None or previous is not None):
        raise ValueError("Unexpected forward evidence")
    canonical.check(paths, live, checks)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "verified"
        stage.mkdir()
        history = None
        meta = {
            "registration": etf.digest(LOCK),
            "rule": rule.PICK,
            "calendar_sha256": calendar_hash(),
        }
        if len(live):
            prev, history = prior(previous, live, as_of, paths, checks)
            p, e, y = advance(paths, checks, live, as_of, prev, stage)
            meta.update(
                legacy=links(stage / "memory"),
                previous_sha256=etf.digest(previous),
                checks_sha256=etf.digest(checks),
            )
        else:
            p, e, y, _ = inputs.load(*paths, live)
        end = p.index[-1]
        clock = p.loc["2017-01-03":].index if dev else live[1:]
        status = "development_only" if dev else "pending"
        if not dev:
            meta.update(as_of=as_of, observations=len(live))
            if len(live):
                status = (
                    "warmup"
                    if len(live) == 1
                    else "complete"
                    if len(clock) == 252
                    else "provisional"
                )
        meta.update(
            through=str(end.date()),
            inputs=inputs.fingerprints(*paths, end),
            sessions=len(clock),
            status=status,
        )
        if len(clock):
            summary, net = engine.evaluate(p, e, y, clock, development=dev)
            if history is not None:
                pd.testing.assert_frame_equal(
                    history, net.iloc[: len(history)], check_exact=True, check_freq=False
                )
            net.to_csv(stage / "net.csv", float_format="%.17g", lineterminator="\n")
            meta.update(summary, net_sha256=etf.digest(stage / "net.csv"))
        (stage / "checkpoint.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True, allow_nan=False) + "\n"
        )
        stage.rename(output)
    print("Response", status, len(clock), "sessions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("extension", "distributions", "rates", "output", "previous", "checks"):
        parser.add_argument("--" + flag, required=flag not in ("previous", "checks"), type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--as-of")
    mode.add_argument("--development", action="store_true")
    args = parser.parse_args()
    run(
        (args.extension, args.distributions, args.rates),
        args.output,
        as_of=args.as_of,
        previous=args.previous,
        checks=args.checks,
    )
