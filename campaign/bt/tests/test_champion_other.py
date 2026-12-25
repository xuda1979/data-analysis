"""Independent checks on the cross-asset audit and its information boundary."""
import numpy as np
import pandas as pd
import pytest

from scripts import champion_other as other


def test_frozen_cross_asset_identity_and_quarantine():
    errors = other.other_replay_errors()
    assert set(errors) == {"QAxasts"}
    assert errors["QAxasts"] < 1e-12
    assert set(other.corrected_other()) == {"QAxasts"}
    assert set(other.timing_only_other()) == {"QAxasts"}


@pytest.mark.parametrize("lag", [0, 1, 5])
def test_wednesday_signal_and_sizing_ignore_unavailable_data(lag):
    p = other._panel().loc[:"2019-02-28"]
    # A Wednesday entry. The interval settles on Thursday. The changed prices
    # remain positive, so the entry-validity guard does not change.
    i = p.index.get_loc("2019-02-06")
    end = p.index[i + 1]
    altered = p.copy()
    altered.iloc[i + 1 - lag:] *= 1.5
    w, cost, net = other._qax_ledger(p, lag)
    w2, cost2, _ = other._qax_ledger(altered, lag)
    assert (w.loc[end].abs() > 0).all()
    pd.testing.assert_frame_equal(w.loc[:end], w2.loc[:end], check_exact=True)
    pd.testing.assert_series_equal(cost.loc[:end], cost2.loc[:end], check_exact=True)
    prefix = other._qax_ledger(p.loc[:end], lag)[2]
    pd.testing.assert_series_equal(net.loc[:end], prefix, check_exact=True)


def test_negative_wti_preserves_existing_short_and_blocks_new_entry():
    panel = other._panel()
    w, cost, net = other._qax_ledger(panel, 1)
    assert "2009-07-26" not in w.index
    assert w.at["2020-04-20", "OIL"] < 0
    assert w.at["2020-04-21", "OIL"] == 0
    assert net["2020-04-20"] > 0.30
    assert net["2020-04-21"] < 0
    assert other.timing_only_other()["QAxasts"]["2020-04-21"] > 0.10
    for day in ["2020-04-20", "2020-04-21"]:
        a, b = panel.loc[:day].iloc[-2:].to_numpy()
        ret = b / a - 1
        ret[2] = b[2] - a[2]  # bond series holds summed decimal returns
        assert net[day] == pytest.approx(w.loc[day].to_numpy() @ ret - cost[day])
    delta = np.diff(w.to_numpy(), axis=0, prepend=np.zeros((1, w.shape[1])))
    np.testing.assert_allclose(cost, np.abs(delta).sum(axis=1) * 0.00064)


@pytest.mark.parametrize("lag", [-1, 1.5, True])
def test_invalid_publication_lags(lag):
    with pytest.raises(ValueError):
        other.corrected_other(lag)
