"""Advance the unchanged Rotation checkpoint and one separately locked Memory book."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from .. import champion_etf as etf
from .. import champion_forward, etf_inputs
from ..champion_reconcile import reconcile
from ..ridge import model
from ..ridge_rotation import cents
from ..ridge_rotation import replay as parent
from ..ridge_rotation import rule as rotation_rule
from . import comparison, independent, rule

HERE = Path(__file__).resolve().parent
LOCK = HERE / "LOCK.sha256"
START = parent.START.with_name("MEMORY_start.json")


def check_code():
    parent.check_code()
    for line in LOCK.read_text().splitlines():
        expected, name = line.split("  ")
        if etf.digest(HERE / name) != expected:
            raise ValueError(f"Registered file changed: {name}")


def prior(previous, clock, as_of):
    """The two books must advance together from their respective prior histories."""
    if previous is None:
        raise ValueError("Supply the preceding Memory checkpoint")
    doc = json.loads(previous.read_text())
    count = doc["sessions"]
    if (
        doc["registration"] != etf.digest(LOCK)
        or doc["rule"] != "memory"
        or not 0 <= count < len(clock)
        or pd.Timestamp(as_of) <= pd.Timestamp(doc["as_of"])
        or not etf_inputs.completed(doc["as_of"]).equals(clock[:count])
    ):
        raise ValueError("Wrong prior registration or clock")
    if count == 0:
        if etf.digest(previous) != etf.digest(START):
            raise ValueError("Expected the original pending checkpoint")
        return parent.START, None
    other = previous.parent / "rotation" / "checkpoint.json"
    if etf.digest(other) != doc["rotation_checkpoint_sha256"]:
        raise ValueError("Rotation checkpoint changed")
    control = json.loads(other.read_text())
    for key in (
        "sessions",
        "status",
        "as_of",
        "through",
        "inputs",
        "calendar_sha256",
        "checks_sha256",
    ):
        if doc[key] != control[key]:
            raise ValueError(f"Control disagrees on {key}")
    file = previous.with_name("net.csv")
    if etf.digest(file) != doc["net_sha256"]:
        raise ValueError("Prior Memory returns changed")
    history = pd.read_csv(file, index_col="date", parse_dates=True, float_precision="round_trip")
    if list(history) != ["memory"] or not history.index.equals(clock[:count]):
        raise ValueError("Incomplete Memory history")
    return other, history


def evaluate(p, events, rates, clock, development):
    expected = (
        etf_inputs.sessions("2017-01-03", etf.LAST_TEST)
        if development
        else etf_inputs.CALENDAR[: len(clock)]
    )
    if clock.empty or not clock.equals(expected) or not p.loc[clock[0] :].index.equals(clock):
        raise ValueError("Unexpected evaluation dates")
    rotation = rotation_rule.targets(p, model.guard(p, events, model.ridge(p)))
    w = rule.targets(p, rotation)
    report = {"audit_targets": independent.verify(p, rotation, w), "cases": {}}
    closed = development or len(clock) == champion_forward.N
    for case, options in parent.original.SCENARIOS.items():
        kwargs = {"band": 0.08, "liquidate": closed, **options}
        args = p, w, clock[0], clock[-1], events
        daily, orders = etf.simulate(*args, **kwargs)
        audit = reconcile(*args, daily, orders, **kwargs)
        audit["changed_buy_limits"] = cents.verify_limits(p, w, daily, orders, **kwargs)[
            "changed_buy_limits"
        ]
        row = {"audit": audit, "costs": float(daily.cost.sum())}
        if closed:
            row.update(etf.measures(daily, rates))
        report["cases"][case] = row
        if case == "standard":
            net = daily[["ret"]].rename(columns={"ret": "memory"})
    return report, net


def run(paths, output, *, as_of=None, previous=None, checks=None):
    check_code()
    if output.exists():
        raise ValueError("Choose a fresh output path")
    dev = as_of is None
    live = etf_inputs.CALENDAR[:0] if dev else etf_inputs.completed(as_of)
    if not dev and pd.Timestamp(as_of) > pd.Timestamp.now(tz="UTC"):
        raise ValueError("Future observation timestamp")
    if live.empty and (previous is not None or checks is not None):
        raise ValueError("Unexpected forward evidence")
    prev, history = prior(previous, live, as_of) if len(live) else (None, None)
    # Stage both results and publish them locally only if all audits agree.
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "verified"
        stage.mkdir()
        linked = parent.START
        if dev or len(live):
            parent.run(paths, stage / "rotation", as_of=as_of, previous=prev, checks=checks)
            linked = stage / "rotation" / "checkpoint.json"
        control = json.loads(linked.read_text())
        p, events, rates, meta = etf_inputs.load(*paths, live, checks, prev)
        clock = p.loc["2017-01-03":].index if dev else live
        meta.update(
            rule="memory",
            registration=etf.digest(LOCK),
            sessions=len(clock),
            rotation_checkpoint_sha256=etf.digest(linked),
            status=control["status"],
        )
        for key in ("sessions", "through", "inputs", "calendar_sha256", "checks_sha256"):
            if meta.get(key) != control.get(key):
                raise ValueError(f"Rotation and Memory disagree on {key}")
        if not dev:
            meta["as_of"] = as_of
        if previous:
            meta["previous_sha256"] = etf.digest(previous)
        if len(clock):
            summary, net = evaluate(p, events, rates, clock, dev)
            if history is not None:
                pd.testing.assert_frame_equal(
                    history, net.iloc[: len(history)], check_exact=True, check_freq=False
                )
            meta.update(summary)
            if not dev and len(clock) == champion_forward.N:
                ref = control["books"]["reference"]["standard"]
                meta["screen"] = etf.screen(summary["cases"]["standard"], ref)
                base = pd.read_csv(
                    stage / "rotation" / "net.csv",
                    index_col="date",
                    parse_dates=True,
                    float_precision="round_trip",
                )
                pd.testing.assert_index_equal(base.index, net.index)
                paired = base[["reference", "rotation"]].join(net)
                meta["intervals"] = comparison.compare(paired, rates, "memory")
            net.to_csv(stage / "net.csv", float_format="%.17g", lineterminator="\n")
            meta["net_sha256"] = etf.digest(stage / "net.csv")
        (stage / "checkpoint.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True, allow_nan=False) + "\n"
        )
        stage.rename(output)
    print("memory", meta["status"], len(clock), "sessions")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("extension", "distributions", "rates", "output", "checks", "previous"):
        cli.add_argument("--" + key, type=Path, required=key not in ("checks", "previous"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--development", action="store_true")
    mode.add_argument("--as-of", help="Actual observation timestamp with UTC offset")
    a = cli.parse_args()
    run(
        (a.extension, a.distributions, a.rates),
        a.output,
        as_of=a.as_of,
        previous=a.previous,
        checks=a.checks,
    )
