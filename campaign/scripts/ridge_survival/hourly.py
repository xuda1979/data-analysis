"""Audit hourly spot signals from the existing pinned public minute archives."""

import hashlib
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from ..ridge_resources import digital

# These naive timestamps denote UTC right boundaries. At midnight the observation
# belongs to the previous calendar day's final hour, including across New Year.
CLOCK = pd.date_range("2017-08-17 01:00", "2026-06-02 16:00", freq="h", name="end")
SOURCE_YEAR = (CLOCK - pd.Timedelta(hours=1)).year


def _sample(minute, price, usd, ends, selected):
    """Last positive-volume minute in [end-15m,end), retaining newer batch wins."""
    seen = usd > 0
    if not seen.any():
        return
    t = minute[seen]
    at = np.searchsorted(t, ends, side="left") - 1
    ok = (at >= 0) & (t[np.maximum(at, 0)] >= ends - 15)
    selected[ok, 0] = t[at[ok]]
    selected[ok, 1] = price[seen][at[ok]]


def _group(minute, price, usd, boundaries, selected):
    """Group by UTC hour with an explicit :45–:59 filter, independent of lookup."""
    stamps = minute.astype("datetime64[m]")
    hour = stamps.astype("datetime64[h]")
    within = (stamps - hour).astype(np.int64)
    qualified = np.flatnonzero((within >= 45) & (usd > 0))
    if not len(qualified):
        return
    labels = hour[qualified]
    tail = qualified[np.r_[labels[1:] != labels[:-1], True]]
    pos = boundaries.get_indexer(hour[tail] + np.timedelta64(1, "h"))
    valid = pos >= 0
    selected[pos[valid], 0] = minute[tail[valid]]
    selected[pos[valid], 1] = price[tail[valid]]


def _annual(z, keys, coin, venue, year):
    import pyarrow as pa
    import pyarrow.parquet as pq

    label = f"{venue}_{coin}USD_{year}_minute"
    base = "cross/min/" + label
    url, sha, count = digital._verified(z, keys, base + ".sha").decode("ascii").strip().split(",")
    if url != f"https://www.cryptodatadownload.com/cdd/{label}.csv" or not re.fullmatch(
        "[0-9a-f]{64}", sha
    ):
        raise ValueError("Invalid minute source reference")
    payload = digital._verified(z, keys, base + ".parquet")
    file = pq.ParquetFile(pa.BufferReader(payload))
    if (
        file.schema_arrow.names != digital.FIELDS
        or file.schema_arrow.types != [pa.float32()] * 4 + [pa.int32()]
        or file.metadata.num_rows != int(count)
    ):
        raise ValueError("Invalid minute schema or row count")
    boundaries = CLOCK[SOURCE_YEAR == year]
    ends = boundaries.to_numpy("datetime64[m]").astype(np.int64)
    primary = np.full((len(ends), 2), np.nan)
    check = primary.copy()
    previous = np.datetime64(str(year), "m").astype(np.int64) - 1
    upper = np.datetime64(str(year + 1), "m").astype(np.int64)
    rows = 0
    for batch in file.iter_batches(batch_size=32768, use_threads=False):
        if not batch.num_rows:
            continue
        if any(col.null_count for col in batch.columns):
            raise ValueError("Null minute cell")
        rows += batch.num_rows
        close, high, low, usd, t = (col.to_numpy() for col in batch.columns)
        if t[0] <= previous or t[-1] >= upper or (t[1:] <= t[:-1]).any():
            raise ValueError("Minute order, duplicate or source year mismatch")
        previous = t[-1]
        if not len(ends):
            continue
        lo, hi = np.searchsorted(t, [ends[0] - 60, ends[-1]])
        if hi > lo:
            actual = (close[lo:hi], high[lo:hi], low[lo:hi], usd[lo:hi])
            c, h, l, v = actual
            if (
                any(not np.isfinite(x).all() for x in actual)
                or ((l <= 0) | (l > c) | (c > h) | (v < 0)).any()
            ):
                raise ValueError("Invalid minute observation")
            _sample(t[lo:hi], c, v, ends, primary)
        # The independent extraction uses the full batch and datetime membership.
        _group(t, close, usd, boundaries, check)
    if rows != int(count) or (len(ends) and not rows):
        raise ValueError("Incomplete minute history")
    np.testing.assert_array_equal(primary, check)
    return pd.DataFrame(primary, index=boundaries, columns=["minute", "close"])


def read(folder):
    """Return only actual marks, preserving absent and stale observations as NaN."""
    marks = pd.DataFrame(index=CLOCK, columns=digital.COLUMNS, dtype=float)
    audit = {"archive_sha256": digital.PINS.copy(), "series": {}, "comparison": {}}
    ends = CLOCK.to_numpy("datetime64[m]").astype(np.int64)
    for coin, digest in digital.PINS.items():
        path = Path(folder) / f"{coin}-Minute-Inputs.zip"
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError(f"Wrong {coin} input archive")
            handle.seek(0)
            with zipfile.ZipFile(handle) as z:
                keys = digital._manifest(z, coin)
                for venue in digital.VENUES:
                    name = f"{venue}_{coin}"
                    series = pd.concat(
                        [_annual(z, keys, coin, venue, y) for y in range(2016, 2027)],
                        verify_integrity=True,
                    )
                    if not series.index.equals(CLOCK) or not series.minute.isna().equals(
                        series.close.isna()
                    ):
                        raise ValueError("Unexpected hourly clock or unmatched observation")
                    age = (ends - series.minute).dropna()
                    if age.empty or not age.between(1, 15).all():
                        raise ValueError("Minute outside pre-close window")
                    marks[name] = series.close
                    audit["series"][name] = {
                        "missing": int(series.close.isna().sum()),
                        "min_minutes_before_cutoff": int(age.min()),
                        "max_minutes_before_cutoff": int(age.max()),
                        "median_minutes_before_cutoff": float(age.median()),
                    }
        comparison = digital._cross(marks, coin)
        comparison["paired_hours"] = comparison.pop("paired_days")
        audit["comparison"][coin] = comparison
    audit.update(
        first_end_utc=CLOCK[0].isoformat() + "Z",
        last_end_utc=CLOCK[-1].isoformat() + "Z",
        hours=len(CLOCK),
        complete_hours=int(marks.notna().all(axis=1).sum()),
        independently_checked_cells=int(marks.size),
    )
    return marks, audit
