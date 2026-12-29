"""Exercise the additive preflight with public observations already in the repository."""

import pandas as pd
import pytest
from scripts import champion_etf as etf
from scripts import etf_inputs
from scripts.ridge_review import canonical as c


def test_unpadded_date_dropped_by_byte_prefix(tmp_path):
    path = tmp_path / "observations.csv"
    data = pd.read_csv(etf_inputs.FRED, dtype=str)
    data[data.observation_date == "2026-04-03"].to_csv(path, index=False)
    end = pd.Timestamp("2026-04-06")
    assert len(c._rows(path, c.RATES, end)) == 1
    path.write_bytes(path.read_bytes().replace(b"-03,", b"-3,"))
    assert pd.read_csv(path, parse_dates=[0]).iloc[0, 0] == pd.Timestamp("2026-04-03")
    assert etf_inputs.prefix(path, "observation_date", end) != etf.digest(path)
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        c._rows(path, c.RATES, end)


def test_exchange_closure_does_not_excuse_missing_rate(tmp_path):
    path = tmp_path / "rates.csv"
    start, end = "2026-04-01", pd.Timestamp("2026-04-06")
    frame = (
        pd.read_csv(etf_inputs.FRED, dtype=str)
        .set_index("observation_date")
        .loc[start:"2026-04-06"]
    )
    assert pd.Timestamp("2026-04-03") not in etf_inputs.sessions(start, end)
    frame.to_csv(path)
    c._rates(path, start, end)
    frame.drop("2026-04-03").to_csv(path)
    with pytest.raises(ValueError, match="holiday"):
        c._rates(path, start, end)
    frame.loc["2026-04-03", "DGS3MO"] = "NaN"
    frame.to_csv(path)
    with pytest.raises(ValueError, match="DGS3MO"):
        c._rates(path, start, end)


def test_format_and_cutoff(tmp_path):
    file = tmp_path / "prices.csv"
    prices = etf.read_prices().tail(2)
    raw = prices.to_csv().encode()
    file.write_bytes(raw)
    assert len(c._rows(file, c.PRICES, prices.index[-1])) == 2
    with pytest.raises(ValueError, match="after cutoff"):
        c._rows(file, c.PRICES, prices.index[0])
    for bad in (
        raw.replace(b"\n", b"\r\n"),
        raw[:-1],
        raw.replace(b"date", b'"date"'),
        raw + b"\n",
    ):
        file.write_bytes(bad)
        with pytest.raises(ValueError):
            c._rows(file, c.PRICES, prices.index[-1])


def test_clock_precedes_any_file_reads():
    with pytest.raises(ValueError, match="window"):
        c.check((), etf_inputs.CALENDAR[1:3])
    with pytest.raises(ValueError, match="checks"):
        c.check((), etf_inputs.CALENDAR[:1])
