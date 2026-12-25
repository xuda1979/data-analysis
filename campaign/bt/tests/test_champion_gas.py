"""GOAL100 gas sleeves: historical identity, causal sizing and cash accounting."""
import numpy as np
import pandas as pd
import pytest

from scripts import champion_gas as gas


def test_sealed_gas_reconstruction_and_exit_calendar():
    errors = gas.gas_replay_errors()
    assert set(errors) == {"C5ng", "C5ngsum"}
    assert max(errors.values()) < 1e-12
    for series in gas.corrected_gas().values():
        assert series.index.is_unique and series.index.is_monotonic_increasing
        assert series.index[-1] == pd.Timestamp("2026-08-25")
        assert np.isfinite(series).all()


@pytest.mark.parametrize("lag", [0, 1, 5])
@pytest.mark.parametrize("name", ["C5ng", "C5ngsum"])
def test_no_unavailable_prices_enter_risk_or_signal(name, lag):
    prices = gas._prices()
    cutoff = prices.index.get_loc("2024-06-14")  # Friday entry
    exit_row = cutoff + 1
    changed = prices.copy()
    changed.iloc[cutoff - lag + 1:] *= 2
    original = gas._gas_ledger(prices, name, lag)
    shocked = gas._gas_ledger(changed, name, lag)
    end = prices.index[exit_row]
    assert original.at[end, "exposure"] > 0
    pd.testing.assert_frame_equal(
        original.loc[:end, ["exposure", "cost"]],
        shocked.loc[:end, ["exposure", "cost"]],
        check_exact=True,
    )
    prefix = gas._gas_ledger(prices.iloc[:exit_row + 1], name, lag)
    pd.testing.assert_frame_equal(original.loc[:end], prefix, check_exact=True)


def test_friday_trade_uses_next_quote_and_simple_return_with_both_sides_of_flip():
    # Monday has no quote. With flat trailing prices, both positions hit
    # the 3x risk cap. The Tuesday jump must not resize Friday's position.
    dates = pd.bdate_range(end="2024-06-19", periods=200).drop(pd.Timestamp("2024-06-17"))
    prices = pd.Series(10.0, index=dates)
    prices.loc["2024-06-18":] = 11.0
    ledger = gas._gas_ledger(prices, "C5ngsum", 1)
    assert "2024-06-17" not in ledger.index
    assert ledger.loc["2024-06-14", "exposure"] == -3
    assert ledger.loc["2024-06-18", "exposure"] == 3
    assert ledger.loc["2024-06-18", "ret"] == pytest.approx(3 * 0.1 - 6 * 0.00064)
    assert ledger.loc["2024-06-19", "ret"] == pytest.approx(-3 * 0.00064)


def test_charge_actual_exposure_change_including_opening_and_resizing():
    ledger = gas._gas_ledger(gas._prices(), "C5ng", 1)
    exposure = ledger.exposure.to_numpy()
    expected = np.abs(np.diff(exposure, prepend=0.0)) * 0.00064
    assert ((np.diff(exposure) != 0) & (exposure[1:] * exposure[:-1] > 0)).any()
    np.testing.assert_allclose(ledger.cost, expected, rtol=0, atol=1e-16)


@pytest.mark.parametrize("lag", [-1, 0.5, True])
def test_forbid_invalid_information_lags(lag):
    with pytest.raises(ValueError, match="info_lag"):
        gas.corrected_gas(lag)


def test_timing_only_preserves_unit_log_returns_and_legacy_fees():
    prices = gas._prices()
    for name, returns in gas.timing_only_gas().items():
        assert returns.index.equals(prices.index[61:])
        # The last Friday earns log(Tue or Mon / Fri) at the next observation,
        # and the scale is determined before seeing that return.
        friday = prices.index.get_loc("2026-08-21")
        assert prices.index[friday + 1] == pd.Timestamp("2026-08-24")
        history = gas._legacy_unit(prices.iloc[:friday + 1], name).dropna()
        scale = min(3, 0.10 / (history.std() * np.sqrt(252)))
        expected = np.log(2.83 / 2.82) - 2 * 0.0006
        assert returns.loc["2026-08-24"] == pytest.approx(expected * scale)
        # The Monday closeout belongs to the 25th, not a later refresh.
        assert returns.loc["2026-08-25"] < 0
