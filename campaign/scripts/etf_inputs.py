"""Input and time checks shared by the PR #5 ETF replays."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.tseries.holiday import (
    AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday, sunday_to_monday,
)

from . import champion_etf as trial, champion_forward as forward

HERE = Path(__file__).resolve().parent
FRED = trial.ROOT / "research/data/panel/DGS3MO.csv"
LOCK = HERE.parent / "results/ETF_validation.json"
PINS = {
    LOCK: "733d91d6ec54d3c74355c7c5e0303125fbebb1109414d41c25f9d1238b56bf6a",
    FRED: "9cbaa5321b6e406d90755321350d141c535947b358000d8da2a9f739236734bb",
    HERE / "champion_drawdown.py": "4dc33e15d01b13f1ee582013afe8816e296248f4f0870864a455168395cf6df5",
    HERE / "champion_etf.py": "85ecdbf065a8f417f3dbfd0cc985cbb55df1a22663cff89a4f596e66e20389a6",
    HERE / "champion_forward.py": "2f12d8f12e25dc6d1bf806b566e8eed1fb0a2a9474904029f765bf80ca6b7c51",
    HERE / "etf_dollar.py": "e197a471fbcb5820a16eb956d6223ef8157a74d49f71c6cb7449a7a42000190b",
}
FRED_TAIL = "9715f6dd9c004a5dc6280988ed0e26a473380352a3837df0f4ee38ac20d1a498"


class ExchangeHolidays(AbstractHolidayCalendar):
    # Check announced NYSE and Nasdaq closures before each run. Includes
    # Sandy and the two days of mourning within the historical warmup.
    rules = [Holiday("New Year", month=1, day=1, observance=sunday_to_monday),
             USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay,
             Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01",
                     observance=nearest_workday),
             Holiday("Independence", month=7, day=4, observance=nearest_workday),
             USLaborDay, USThanksgivingDay,
             Holiday("Christmas", month=12, day=25, observance=nearest_workday)]


def sessions(start, end):
    holidays = ExchangeHolidays().holidays(start, end)
    special = pd.to_datetime(["2012-10-29", "2012-10-30", "2018-12-05", "2025-01-09"])
    return pd.bdate_range(start, end).difference(holidays.union(special))


CALENDAR = sessions(forward.START, "2027-12-31")[:forward.N]


def completed(as_of):
    stamp = pd.Timestamp(as_of)
    if stamp.tzinfo is None or pd.isna(stamp):
        raise ValueError("Specify a timezone-aware observation cutoff")
    local = stamp.tz_convert("America/New_York").tz_localize(None)
    hours = np.where(CALENDAR == pd.Timestamp("2027-11-26"), 13, 16)
    return CALENDAR[CALENDAR + pd.to_timedelta(hours, unit="h") <= local]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def calendar_hash():
    return sha(CALENDAR.to_frame(name="date").to_csv(index=False, lineterminator="\n").encode())


def prefix(path, field, end):
    """Hash normalized rows as supplied, preserving precision, order and LF."""
    lines = path.read_bytes().splitlines(keepends=True)
    if not lines or lines[0].split(b",")[0] != field.encode():
        raise ValueError(f"Bad date column in {path.name}")
    key = end.date().isoformat().encode()
    return sha(lines[0] + b"".join(x for x in lines[1:] if x.split(b",")[0] <= key))


def fingerprints(extension, distributions, rates, end):
    return {"extension": prefix(extension, "date", end),
            "distributions": prefix(distributions, "ex_date", end),
            "rates": prefix(rates, "observation_date", end - pd.Timedelta(days=2))}


def treasury(path, end):
    df = pd.read_csv(path, na_values=["."], parse_dates=["observation_date"])
    if list(df) != ["observation_date", "DGS3MO"]:
        raise ValueError("Unexpected FRED columns")
    series = df.set_index("observation_date").DGS3MO
    required = pd.bdate_range("2026-12-14", end - pd.Timedelta(days=2))
    # Retain any published FRED '.' holiday rows. A holiday may also be
    # absent at the right edge of the latest release.
    holidays = ExchangeHolidays().holidays(required[0], required[-1])
    holidays = holidays.union(pd.to_datetime(["2027-10-11", "2027-11-11"]))
    if (not series.index.is_monotonic_increasing or not series.index.is_unique
            or len(series.index.difference(required)) or not np.isfinite(series.dropna()).all()
            or len(required.difference(holidays).difference(series.dropna().index))):
        raise ValueError("Missing, duplicate or future Treasury observations")
    return series.dropna()


def cross_check(prices, events, live, checks):
    """Require a second set of forward closes and explicit action review."""
    x = pd.read_csv(checks, parse_dates=["date"]).set_index("date")
    if (not x.index.equals(live) or list(x) != [*trial.UNIVERSE, "splits", "cash_actions"]
            or not x.splits.eq(0).all()):
        raise ValueError("Missing session checks or new split requiring review")
    other = x[trial.UNIVERSE]
    trial.validate(other)
    if ((other - prices.loc[live]).abs() > .00500001).any().any():
        raise ValueError("Unresolved closing price discrepancy")
    # Each entry is a second-source ex-date confirmation for a traded ETF.
    # The original amount stays in the ledger, even with source rounding.
    for day, text in x.cash_actions.items():
        expected = sorted(events.get(day, []))
        found = []
        if text != "-":
            for item in str(text).split("|"):
                name, pay, cash = item.split("/")
                found.append((name, pd.Timestamp(pay), float(cash)))
        if len(expected) != len(found):
            raise ValueError("Missing or unexpected distribution")
        for (a, b, c), (s, t, v) in zip(expected, sorted(found)):
            if a != s or b != t or not np.isfinite(v) or abs(c-v) > .000051:
                raise ValueError("Distribution does not match ex-date, payment or amount")


def load(extension, distributions, rates, live, checks=None, previous=None):
    for path, expected in PINS.items():
        if trial.digest(path) != expected:
            raise ValueError(f"Frozen file changed: {path.name}")
    lock = json.loads(LOCK.read_text())
    for symbol in trial.UNIVERSE:
        if trial.digest(trial.ETF_DIR / f"{symbol}.csv") != lock["inputs"][symbol]:
            raise ValueError(f"Archive changed: {symbol}")
    paths = extension, distributions, rates
    head = fingerprints(*paths, trial.LAST_TEST)
    if head != dict(extension=lock["extension"], distributions=lock["distributions"],
                    rates=FRED_TAIL):
        raise ValueError("Historical input revision")
    prices = trial.read_prices(extension)
    events = trial.actions(distributions)
    end = live[-1] if len(live) else trial.LAST_TEST
    if (not live.equals(CALENDAR[:len(live)])
            or not prices.index.equals(sessions("2007-03-01", end))):
        raise ValueError("Missing or unexpected historical or forward prices")
    if (list(pd.read_csv(distributions, nrows=0)) != ["ex_date", "pay_date", "symbol", "amount"]
            or not set(events).issubset(prices.index)):
        raise ValueError("Distribution dates or schema inconsistent with prices")
    yields = treasury(rates, end)
    if len(live):
        if not previous or not checks:
            raise ValueError("Supply the last checkpoint and corroborating data")
        last = json.loads(previous.read_text())
        k = last["sessions"]
        if (not 0 <= k <= len(live) or last["status"] not in ("pending", "provisional")
                or last["calendar_sha256"] != calendar_hash()):
            raise ValueError("Invalid prior session count")
        earlier = live[k-1] if k else trial.LAST_TEST
        if (last["through"] != str(earlier.date())
                or last["inputs"] != fingerprints(*paths, earlier)
                or (k and last["checks_sha256"] != prefix(checks, "date", earlier))):
            raise ValueError("Previously observed data changed")
        cross_check(prices, events, live, checks)
    meta = {"sessions": len(live), "through": str(end.date()),
            "inputs": fingerprints(*paths, end), "calendar_sha256": calendar_hash()}
    if len(live):
        meta.update(checks_sha256=trial.digest(checks), previous_sha256=trial.digest(previous))
    return prices, events, yields, meta
