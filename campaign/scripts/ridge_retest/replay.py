"""Advance Retest separately, only after the existing Response evidence is available."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs as inputs
from ..ridge_review import canonical
from ..ridge_review import replay as legacy
from . import audit, bars, engine

HERE = Path(__file__).resolve().parent
LOCK = HERE / "LOCK.sha256"
START = legacy.START.with_name("RETEST_start.json")
ALL = bars.DATES


def check_code():
    legacy.check_code()
    if len(engine.CLOCK) != 252 or not ALL[:-2].equals(legacy.ALL):
        raise ValueError("Calendar changed")
    start = json.loads(START.read_text())
    if (
        start["registration"] != etf.digest(LOCK)
        or start["calendar_sha256"] != calendar_hash()
        or start["rule"] != audit.PICK
        or start["inputs"] != json.loads(legacy.START.read_text())["inputs"]
        or start["warmup"] != ALL[: engine.WARMUP].strftime("%Y-%m-%d").tolist()
        or start["first"] != str(engine.CLOCK[0].date())
        or start["last"] != str(engine.CLOCK[-1].date())
        or pd.Timestamp(start["as_of"]) >= pd.Timestamp("2026-12-29T21:00:00Z")
    ):
        raise ValueError("Unexpected Retest registration")
    for line in LOCK.read_text().splitlines():
        digest, name = line.split("  ")
        if etf.digest(HERE / name) != digest:
            raise ValueError("Retest lock mismatch " + name)


def calendar_hash():
    return inputs.sha(ALL.to_frame(name="date").to_csv(index=False, lineterminator="\n").encode())


def completed(stamp):
    done = legacy.completed(stamp)
    for day in ALL[-2:]:
        if pd.Timestamp(stamp) >= (day + pd.Timedelta(hours=16)).tz_localize("America/New_York"):
            done = done.append(pd.DatetimeIndex([day]))
    return done


def status(k):
    if k <= engine.WARMUP:
        return "warmup"
    return "complete" if k == len(ALL) else "provisional"


def check_prior(previous, stamp, live, root, paths, checks):
    doc = json.loads(previous.read_text())
    k = doc["observations"]
    if (
        doc["registration"] != etf.digest(LOCK)
        or doc["rule"] != audit.PICK
        or doc["calendar_sha256"] != calendar_hash()
        or not 0 <= k < len(live)
        or doc["sessions"] != max(0, k - engine.WARMUP)
        or pd.Timestamp(doc["as_of"]) >= pd.Timestamp(stamp)
    ):
        raise ValueError("Invalid prior Retest registration, time or count")
    # The study was registered before the first signal close, with the first
    # warmup already closed but still missing admissible evidence.
    if not k:
        if etf.digest(previous) != etf.digest(START):
            raise ValueError("Use the original pending Retest file")
        return None
    end = live[k - 1]
    if (
        not completed(doc["as_of"]).equals(live[:k])
        or doc["status"] != status(k)
        or doc["through"] != str(end.date())
        or doc["inputs"] != inputs.fingerprints(*paths, end)
        or doc["checks_sha256"] != inputs.prefix(checks, "date", end)
        or doc["bars"] != bars.hashes(root, end)
    ):
        raise ValueError("Retest input vintage changed")
    if k <= engine.WARMUP:
        return None
    path = previous.with_name("net.csv")
    if doc["net_sha256"] != etf.digest(path):
        raise ValueError("Prior Retest returns changed")
    old = pd.read_csv(path, index_col="date", parse_dates=True, float_precision="round_trip")
    if not old.index.equals(live[engine.WARMUP : k]) or list(old) != engine.BOOKS:
        raise ValueError("Incomplete Retest history")
    return old


def check_children(folder, stamp, live, paths, checks):
    overlap = live[: len(inputs.CALENDAR)]
    end = overlap[-1]
    memory = json.loads((folder / "checkpoint.json").read_text())
    rotation = folder / "rotation" / "checkpoint.json"
    control = json.loads(rotation.read_text())
    if (
        memory["rule"] != "memory"
        or control["rules"] != legacy.parent.parent.BOOKS
        or memory["rotation_checkpoint_sha256"] != etf.digest(rotation)
        or memory["as_of"] != control["as_of"]
        or pd.Timestamp(memory["as_of"]) > pd.Timestamp(stamp)
        or not inputs.completed(memory["as_of"]).equals(overlap)
    ):
        raise ValueError("Mismatched Memory and Rotation evidence")
    for doc, module, root in (
        (memory, legacy.parent, folder),
        (control, legacy.parent.parent, rotation.parent),
    ):
        if (
            doc["registration"] != etf.digest(module.LOCK)
            or doc["calendar_sha256"] != inputs.calendar_hash()
            or doc["sessions"] != len(overlap)
            or doc["status"] != ("complete" if len(overlap) == 252 else "provisional")
            or doc["through"] != str(end.date())
            or doc["inputs"] != inputs.fingerprints(*paths, end)
            or doc["checks_sha256"] != inputs.prefix(checks, "date", end)
            or doc["net_sha256"] != etf.digest(root / "net.csv")
        ):
            raise ValueError("Mismatched nested registration or evidence")


def check_response(path, stamp, live, paths, checks):
    # Compare only evidence identity. No evaluation return enters the signal.
    doc = json.loads(path.read_text())
    overlap = live[: len(legacy.ALL)]
    end = overlap[-1]
    k = len(overlap)
    expected = "warmup" if k == 1 else "complete" if k == 253 else "provisional"
    if (
        doc["rule"] != legacy.rule.PICK
        or doc["registration"] != etf.digest(legacy.LOCK)
        or doc["calendar_sha256"] != legacy.calendar_hash()
        or doc["observations"] != k
        or doc["sessions"] != k - 1
        or doc["status"] != expected
        or doc["through"] != str(end.date())
        or pd.Timestamp(doc["as_of"]) > pd.Timestamp(stamp)
        or not legacy.completed(doc["as_of"]).equals(overlap)
        or doc["inputs"] != inputs.fingerprints(*paths, end)
        or doc["checks_sha256"] != inputs.prefix(checks, "date", end)
        or doc["legacy"] != legacy.links(path.parent / "memory")
        or (k > 1 and etf.digest(path.with_name("net.csv")) != doc["net_sha256"])
    ):
        raise ValueError("Expected the verified matching Response output tree")
    check_children(path.parent / "memory", doc["as_of"], live, paths, checks)


def read_panel(paths, checks, live):
    end = live[-1]
    for path, columns in (
        (paths[0], canonical.PRICES),
        (paths[1], canonical.ACTIONS),
        (checks, canonical.CHECKS),
    ):
        canonical._rows(path, columns, end)
    canonical._rates(paths[2], "2026-12-14", end - pd.Timedelta(days=2))
    # Reuse all original archive, data and code pins even on sessions beyond
    # the original clock. Never modify or extend the original replay calendar.
    with TemporaryDirectory() as folder:
        prefix = []
        for i, path in enumerate(paths):
            stop = etf.LAST_TEST - pd.Timedelta(days=2 if i == 2 else 0)
            file = Path(folder) / str(i)
            header, *lines = path.read_bytes().splitlines(keepends=True)
            file.write_bytes(
                header + b"".join(x for x in lines if x.split(b",")[0] <= str(stop.date()).encode())
            )
            prefix.append(file)
        inputs.load(*prefix, inputs.CALENDAR[:0])
    p = etf.read_prices(paths[0])
    e = etf.actions(paths[1])
    y = inputs.treasury(paths[2], end)
    if not p.index.equals(inputs.sessions("2007-03-01", end)) or not set(e).issubset(p.index):
        raise ValueError("Incomplete panel or invalid action date")
    inputs.cross_check(p, e, live, checks)
    return p, e, y


def run(root, checks, response, previous, output, as_of):
    check_code()
    live = completed(as_of)
    if live.empty or pd.Timestamp(as_of) > pd.Timestamp.now(tz="UTC") or output.exists():
        raise ValueError("Require completed sessions, an observed timestamp and fresh output")
    paths = tuple(root / name for name in ("extension.csv", "actions.csv", "rates-tail.csv"))
    p, e, y = read_panel(paths, checks, live)
    check_response(response, as_of, live, paths, checks)
    ohlc = bars.load(root, p, live, checks)
    history = check_prior(previous, as_of, live, root, paths, checks)
    end = live[-1]
    clock = live[engine.WARMUP :]
    meta = {
        "registration": etf.digest(LOCK),
        "rule": audit.PICK,
        "calendar_sha256": calendar_hash(),
        "status": status(len(live)),
        "sessions": len(clock),
        "observations": len(live),
        "through": str(end.date()),
        "as_of": as_of,
        "inputs": inputs.fingerprints(*paths, end),
        "checks_sha256": etf.digest(checks),
        "bars": bars.hashes(root, end),
        "previous_sha256": etf.digest(previous),
        "response_sha256": etf.digest(response),
    }
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        if len(clock):
            report, net = engine.evaluate(p, e, y, ohlc, clock)
            if history is not None:
                pd.testing.assert_frame_equal(
                    history, net.iloc[: len(history)], check_exact=True, check_freq=False
                )
            net.to_csv(stage / "net.csv", float_format="%.17g", lineterminator="\n")
            meta.update(report, net_sha256=etf.digest(stage / "net.csv"))
        (stage / "checkpoint.json").write_text(
            json.dumps(meta, sort_keys=True, indent=2, allow_nan=False) + "\n"
        )
        stage.rename(output)
    print("Retest", meta["status"], len(clock), "sessions")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "checks", "response", "previous", "output"):
        a.add_argument("--" + key, type=Path, required=True)
    a.add_argument("--as-of", required=True)
    run(**vars(a.parse_args()))
