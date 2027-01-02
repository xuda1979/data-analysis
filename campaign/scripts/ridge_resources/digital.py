"""Validate pinned BTC/USD and ETH/USD minute archives and extract UTC decision inputs."""

import hashlib
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

PINS = {
    "BTC": "d9377df04c7c45d6828c643428627c7af315f3568d26c404b1cab5914132fb14",
    "ETH": "bf911887869aa0c6791044b8356d82e29a2d2b63fe765ad047493888ddef3862",
}
VENUES = ("Bitstamp", "Gemini")
CLOCK = pd.date_range("2017-08-17", "2026-06-02", name="date")
FIELDS = ["close", "high", "low", "usd", "minute"]
COLUMNS = [f"{v}_{s}" for s in PINS for v in VENUES]


def _manifest(z, coin):
    file = f"checks_{coin}-Minute-Inputs.sha256"
    expected = {
        f"cross/min/{v}_{coin}USD_{year}_minute.{suffix}"
        for v in VENUES
        for year in range(2016, 2027)
        for suffix in ("sha", "parquet")
    }
    if len(z.namelist()) != len(expected) + 1 or set(z.namelist()) != expected | {file}:
        raise ValueError("Unexpected members or duplicate member in minute archive")
    rows = [line.split("  ") for line in z.read(file).decode("ascii").splitlines()]
    keys = {name: digest for digest, name in rows}
    if len(rows) != len(expected) or set(keys) != expected:
        raise ValueError("Incomplete minute manifest")
    return keys


def _verified(z, keys, name):
    buf = z.read(name)
    if hashlib.sha256(buf).hexdigest() != keys[name]:
        raise ValueError(f"Minute member changed: {name}")
    return buf


def _extract(z, keys, coin, venue, year):
    import pyarrow as pa
    import pyarrow.parquet as pq

    label = f"{venue}_{coin}USD_{year}_minute"
    base = "cross/min/" + label
    url, source_digest, count = _verified(z, keys, base + ".sha").decode("ascii").strip().split(",")
    if url != f"https://www.cryptodatadownload.com/cdd/{label}.csv" or not re.fullmatch(
        "[0-9a-f]{64}", source_digest
    ):
        raise ValueError("Unexpected source metadata")
    buf = _verified(z, keys, base + ".parquet")
    file = pq.ParquetFile(pa.BufferReader(buf))
    schema = file.schema_arrow
    if (
        schema.names != FIELDS
        or schema.types != [pa.float32()] * 4 + [pa.int32()]
        or file.metadata.num_rows != int(count)
    ):
        raise ValueError("Unexpected minute schema or record count")
    if year < CLOCK[0].year:
        return None
    days = CLOCK[CLOCK.year == year]
    ends = days.to_numpy(dtype="datetime64[m]").astype(np.int64) + 16 * 60
    lower = np.datetime64(str(year), "m").astype(np.int64)
    upper = np.datetime64(str(year + 1), "m").astype(np.int64)
    prev = lower - 1
    rows = 0
    chosen = np.full((len(days), 2), np.nan)
    independent = {}
    for batch in file.iter_batches(batch_size=32768, use_threads=False):
        if any(col.null_count for col in batch.columns):
            raise ValueError("Missing minute fields")
        minute = batch.column(4).to_numpy()
        rows += len(minute)
        if minute[0] <= prev or minute[-1] >= upper or (np.diff(minute) <= 0).any():
            raise ValueError("Unordered, duplicated or misdated minute")
        prev = minute[-1]
        # Restrict prices and volumes to the common sample before using them.
        limits = np.searchsorted(minute, [ends[0] - 16 * 60, ends[-1]])
        bounds = slice(*limits)
        minute = minute[bounds]
        if not len(minute):
            continue
        price, high, low, usd = [col.to_numpy()[bounds] for col in batch.columns[:4]]
        if any(not np.isfinite(d).all() for d in (price, high, low, usd)) or np.any(
            (low <= 0) | (low > price) | (price > high) | (usd < 0)
        ):
            raise ValueError("Invalid minute prices or activity")
        seen = usd > 0
        if seen.any():
            # Sorted batches overwrite prior candidates only with a later qualifying minute.
            m = minute[seen]
            last = np.searchsorted(m, ends, side="left") - 1
            ok = (last >= 0) & (m[np.maximum(last, 0)] >= ends - 60)
            chosen[ok, 0] = m[last[ok]]
            chosen[ok, 1] = price[seen][last[ok]]
        # Separately group UTC timestamps by date without the primary lookup or its offsets.
        stamps = minute.astype("datetime64[m]")
        day = stamps.astype("datetime64[D]")
        hour = (stamps.astype("datetime64[h]") - day).astype(np.int64)
        for j in np.flatnonzero((hour == 15) & (usd > 0)):
            independent[day[j]] = (minute[j], price[j])
    if rows != int(count) or not rows:
        raise ValueError("Incomplete minute input")
    expected = np.array(
        [independent.get(k, (np.nan, np.nan)) for k in days.to_numpy("datetime64[D]")], dtype=float
    )
    np.testing.assert_array_equal(chosen, expected)
    return pd.DataFrame(chosen, index=days, columns=["minute", "close"])


def _cross(marks, coin):
    a, b = marks[f"Bitstamp_{coin}"], marks[f"Gemini_{coin}"]
    common = a.notna() & b.notna()
    ratio = np.maximum(a[common] / b[common], b[common] / a[common])
    if ratio.empty or not np.isfinite(ratio).all() or (ratio >= 2).any():
        raise ValueError("No overlap or inconsistent price units")
    return {
        "paired_days": int(common.sum()),
        "over_one_percent": int((ratio > 1.01).sum()),
        "median_relative_gap": float(ratio.median() - 1),
        "max_relative_gap": float(ratio.max() - 1),
    }


def read(folder):
    """Return unfilled spot marks and an audit. File access is confined to the two pinned ZIPs."""
    marks = pd.DataFrame(index=CLOCK, columns=COLUMNS, dtype=float)
    audit = {"archive_sha256": PINS.copy(), "series": {}, "comparison": {}}
    for coin, digest in PINS.items():
        with (Path(folder) / f"{coin}-Minute-Inputs.zip").open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError(f"Wrong {coin} input archive")
            handle.seek(0)
            with zipfile.ZipFile(handle) as z:
                keys = _manifest(z, coin)
                for venue in VENUES:
                    name = f"{venue}_{coin}"
                    years = [_extract(z, keys, coin, venue, year) for year in range(2016, 2027)]
                    selected = pd.concat(
                        [df for df in years if df is not None], verify_integrity=True
                    )
                    if (
                        not selected.index.equals(CLOCK)
                        or selected.close.iloc[[0, -1]].isna().any()
                    ):
                        raise ValueError("Missing input boundary or wrong calendar")
                    marks[name] = selected.close
                    age = 960 - selected.minute.dropna() % 1440
                    if not age.between(1, 60).all():
                        raise ValueError("Selected minute outside the observation window")
                    audit["series"][name] = {
                        "missing": int(marks[name].isna().sum()),
                        "median_minutes_before_cutoff": float(age.median()),
                        "max_minutes_before_cutoff": int(age.max()),
                    }
        audit["comparison"][coin] = _cross(marks, coin)
    audit.update(
        first=str(CLOCK[0].date()),
        last=str(CLOCK[-1].date()),
        calendar_days=len(CLOCK),
        complete_days=int(marks.notna().all(axis=1).sum()),
        independently_checked_cells=int(marks.size),
    )
    return marks, audit
