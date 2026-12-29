"""Validate date keys before the frozen replay hashes the original CSV bytes."""

import re
from datetime import date

import pandas as pd

from .. import champion_etf as etf
from .. import etf_inputs

PRICES = ["date", *etf.UNIVERSE]
ACTIONS = ["ex_date", "pay_date", "symbol", "amount"]
RATES = ["observation_date", "DGS3MO"]
CHECKS = [*PRICES, "splits", "cash_actions"]


def _day(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value)


def _rows(path, columns, end):
    data = path.read_bytes()
    if b'"' in data or not re.fullmatch(rb"(?:[!-~]+\n)+", data):
        raise ValueError(f"{path.name} needs unquoted fields and LF endings")
    header, *lines = data.decode("ascii").splitlines()
    if header.split(",") != columns or not lines:
        raise ValueError(f"Unexpected header or empty file in {path.name}")
    rows = []
    for line in lines:
        row = line.split(",")
        if len(row) != len(columns) or not all(row):
            raise ValueError(f"Malformed row in {path.name}")
        day = _day(row[0])
        if day > end.date():
            raise ValueError(f"Observation after cutoff in {path.name}")
        # Ex-date entitlement may be paid after the observation cutoff.
        if columns == ACTIONS and _day(row[1]) < day:
            raise ValueError("Payment before ex-date")
        if columns == CHECKS and row[-1] != "-":
            for item in row[-1].split("|"):
                _, pay, _ = item.split("/")
                if _day(pay) < day:
                    raise ValueError("Payment before ex-date")
        rows.append(row)
    if etf_inputs.prefix(path, columns[0], end) != etf_inputs.sha(data):
        raise ValueError(f"Uncommitted input rows in {path.name}")
    return rows


def _rates(path, first, through):
    rows = _rows(path, RATES, through)
    # Include every weekday. A dot must come from an explicit FRED observation.
    if [r[0] for r in rows] != pd.bdate_range(first, through).strftime("%Y-%m-%d").tolist():
        raise ValueError("Incomplete Treasury evidence including holidays")
    if any(r[1] != "." and not re.fullmatch(r"-?[0-9]+\.[0-9]{2}", r[1]) for r in rows):
        raise ValueError("Expected two-decimal DGS3MO or an explicit FRED dot")


def check(paths, live, checks=None):
    """Run before etf_inputs.load. Keep its source, clock and economic checks."""
    if not live.equals(etf_inputs.sessions("2026-12-28", "2027-12-29")[: len(live)]) or bool(
        len(live)
    ) != (checks is not None):
        raise ValueError("Unexpected session window or checks file")
    extension, actions, rates = paths
    end = live[-1] if len(live) else etf.LAST_TEST
    _rows(extension, PRICES, end)
    _rows(actions, ACTIONS, end)
    _rates(rates, "2026-12-14", end - pd.Timedelta(days=2))
    etf_inputs.treasury(rates, end)
    if checks is not None:
        rows = _rows(checks, CHECKS, end)
        if [r[0] for r in rows] != live.strftime("%Y-%m-%d").tolist():
            raise ValueError("Checks must cover all forward sessions")
