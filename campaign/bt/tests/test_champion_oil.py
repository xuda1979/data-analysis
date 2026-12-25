"""Sealed GOAL100 oil marks and the corrected, exit-dated two-leg ledger."""
import numpy as np
import pandas as pd
import pytest

from scripts import champion_oil as oil


def test_oil_marks_replay_including_warmup_and_end_dates():
    errors = oil.oil_replay_errors()
    assert set(errors) == {"brwt10", "brwt7", "brwt5"}
    assert max(errors.values()) < 1e-12
    corrected = oil.corrected_oil()
    for name, s in oil.timing_only_oil().items():
        assert s.index[-1] == corrected[name].index[-1] == pd.Timestamp("2026-08-28")
        assert pd.Timestamp("2020-04-20") not in s.index  # inherited exclusion
        assert pd.Timestamp("2020-04-20") in corrected[name].index
        assert np.isfinite(corrected[name]).all()
    assert oil.timing_only_oil()["brwt7"].index[0] == pd.Timestamp("2008-04-02")


@pytest.mark.parametrize("lag", [0, 1, 5])
def test_trade_size_and_charges_ignore_unavailable_prices(lag):
    left, right = oil._oil_prices("2018-12-31")

    def ledger(a, b):
        return oil._spread_ledger(a, b, 10, 1.0, 0.10, lag)

    full = ledger(left, right)
    end = full.index[full.exposure != 0][-1]
    i = left.index.get_loc(end)
    shock = left.copy()
    shock.iloc[i - lag:] *= 1.5
    # Exit t uses both risk and signal through t-1-lag and no later.
    cols = ["exposure", "cost"]
    pd.testing.assert_frame_equal(full.loc[:end, cols], ledger(shock, right).loc[:end, cols],
                                  check_exact=True)
    pd.testing.assert_frame_equal(full.loc[:end], ledger(left.loc[:end], right.loc[:end]),
                                  check_exact=True)


def test_negative_exit_retains_entire_loss_and_requires_fresh_positive_window():
    left, right = oil._oil_prices("2020-05-31")
    ledger = oil._spread_ledger(left, right, 10, 1.0, 0.10, 0)
    row = ledger.loc["2020-04-20"]
    assert row.exposure < 0
    expected = row.exposure * (17.36 / 19.75 - (-36.98) / 18.31) - row.cost
    assert row.ret == pytest.approx(expected)
    assert row.ret < -1.0  # a real sleeve failure, not a zero or clipped observation
    assert (ledger.loc["2020-04-21":"2020-05-01", "exposure"] == 0).all()
    assert ledger.loc["2020-04-21", "ret"] == pytest.approx(-2 * 0.00064 * abs(row.exposure))


def test_two_leg_costs_on_entries_exits_flips_and_resizing_and_one_short_borrow():
    left, right = oil._oil_prices("2019-12-31")
    ledger = oil._spread_ledger(left, right, 7, 1.0, 0.10, 1, borrow_rate=0.005)
    exposure = ledger.exposure.to_numpy()
    assert (exposure[1:] * exposure[:-1] < 0).any()
    assert ((exposure[1:] * exposure[:-1] > 0) & (np.diff(exposure) != 0)).any()
    cost = np.abs(np.diff(exposure, prepend=0)) * 2 * 0.00064
    borrow = np.abs(exposure) * 0.005 / 252
    np.testing.assert_allclose(ledger.cost, cost, rtol=0, atol=1e-16)
    np.testing.assert_allclose(ledger.borrow, borrow, rtol=0, atol=1e-16)
    move = (left.pct_change() - right.pct_change()).loc[ledger.index]
    np.testing.assert_allclose(ledger.ret, exposure * move - cost - borrow, rtol=0, atol=1e-15)


def test_invalid_dates_lags_and_missing_history_fail_closed():
    left, right = oil._oil_prices("2017-01-01")
    for invalid in (-1, 0.5, True):
        with pytest.raises(ValueError, match="info_lag"):
            oil.corrected_spread(left, right, 7, 1.0, 0.10, invalid)
    with pytest.raises(ValueError, match="dates"):
        oil.corrected_spread(pd.concat([left, left]), right, 7, 1.0, 0.10, 1)
    with pytest.raises(ValueError, match="history"):
        oil.corrected_spread(left.iloc[:60], right, 7, 1.0, 0.10, 1)
