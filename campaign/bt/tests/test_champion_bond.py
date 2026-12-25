"""Verify the a6r7 Treasury proxy from the checked-in daily yields."""
import numpy as np
import pandas as pd
import pytest

from scripts import champion_bond as bond


def test_frozen_a6r7_replay_and_coverage():
    assert bond.bond_replay_errors()["a6r7"] < 1e-12
    corrected = bond.corrected_bond()["a6r7"]
    assert len(corrected) == 9168
    assert corrected.index[0] == pd.Timestamp("1990-01-04")
    assert corrected.index[-1] == pd.Timestamp("2026-08-27")
    assert np.isfinite(corrected).all()


def test_charge_scaled_entry_and_financing_on_borrowed_amount_only():
    yields = pd.Series(0.03, index=pd.bdate_range("2001-01-01", periods=450))
    # First eligible trend decision is quote 379. The jump is unknown then.
    yields.iloc[380:] = 0.031
    ledger = bond._ledger(yields, 1)
    assert (ledger.loc[:yields.index[379]] == 0).all().all()
    row = ledger.loc[yields.index[380]]
    assert row.exposure == 5
    assert row.cost == pytest.approx(5 * 0.00064)
    assert row.financing == pytest.approx(4 * 0.045 / 252)
    assert row.ret == pytest.approx(5 * (0.03 / 252 - 1.9 * 0.001) - row.cost - row.financing)
    assert ledger.loc[yields.index[381], "ret"] == pytest.approx((5 * 0.031 - 4 * 0.045) / 252)


@pytest.mark.parametrize("lag", [0, 1, 5])
def test_decision_uses_only_available_quotes(lag):
    yields = pd.Series(0.03, index=pd.bdate_range("2001-01-01", periods=500))
    entry = 421  # index 420 after differencing, an actual decision date
    jumped = yields.copy()
    jumped.iloc[entry - lag + 1:] += 0.10
    base = bond._ledger(yields, lag)
    changed = bond._ledger(jumped, lag)
    decision = ["exposure", "financing", "cost"]
    exit_date = yields.index[entry + 1]
    assert base.at[exit_date, "exposure"] == 5
    pd.testing.assert_frame_equal(
        base.loc[:exit_date, decision], changed.loc[:exit_date, decision], check_exact=True
    )
    # The shock is seen on the following scheduled rebalance.
    close = changed.loc[yields.index[entry + 43]]
    assert close.exposure == close.financing == 0
    assert close.cost > 0


@pytest.mark.parametrize("lag", [-1, 0.5, True])
def test_forbid_invalid_information_lags(lag):
    with pytest.raises(ValueError, match="info_lag"):
        bond.corrected_bond(lag)
