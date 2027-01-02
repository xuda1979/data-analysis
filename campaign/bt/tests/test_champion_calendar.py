"""Calendar demand tests use weights only."""

import numpy as np
import pandas as pd
import pytest
from scripts.ridge_calendar.study import overlay


@pytest.mark.parametrize("first", [7, 21])
def test_window_budget_and_prefix(first):
    dates = pd.date_range("2024-01-01", "2024-03-31", freq="B")
    base = pd.DataFrame(0.0, index=dates, columns=["SMH", "QQQ", "GLD", "TLT", "UUP"])
    base.SMH = np.resize([0.95, 0.91, 0.6], len(base))
    prior = base.copy()
    result = overlay(base, first)
    for date, row in result.iterrows():
        expected = {0.95: 0.0, 0.91: 0.04, 0.6: 0.10}[row.SMH]
        if not first <= date.day <= first + 6:
            expected = 0
        assert row.TLT == pytest.approx(expected)
    pd.testing.assert_frame_equal(base, prior)
    pd.testing.assert_frame_equal(result.drop(columns="TLT"), prior.drop(columns="TLT"))
    pd.testing.assert_frame_equal(result.iloc[:39], overlay(base.iloc[:39], first))
