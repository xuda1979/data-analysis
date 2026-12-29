"""Independent feature and maturity audit on the development panel."""

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows

from .. import etf_inputs
from .model import observations

ASSETS = ["SMH", "QQQ", "GLD", "TLT", "UUP"]
START = 126


def _inputs(clock, marks, w, cash):
    # Marks and targets start one session before the development dates.
    close = marks[1:]
    returns = (close + cash - marks[:-1]) / marks[:-1]
    market = np.einsum("ij,ij->i", returns, w[:-1])
    all63 = windows(returns, 63, axis=0)
    vol = np.maximum(0.0025, np.std(all63, axis=-1, ddof=1))
    t = np.arange(START, len(clock))
    sigma = vol[t - 62]

    # Dated entitlement over (t-length,t] plus capital appreciation.
    balance = np.cumsum(cash, axis=0)
    momentum = []
    for length in (5, 21, 63, 126):
        initial = close[t - length]
        gain = close[t] - initial + (balance[t] - balance[t - length])
        momentum.append(np.clip(gain / (initial * sigma * np.sqrt(length)), -3, 3))
    vol10 = np.std(windows(returns, 10, axis=0)[t - 9], axis=-1, ddof=1)
    ratio = np.log(np.maximum(vol10, 0.001) / sigma)
    asset21 = windows(returns, 21, axis=0)[t - 20]
    portfolio21 = windows(market, 21)[t - 20, None, :]
    losses = np.where(portfolio21 < 0, asset21 - portfolio21, 0.0)
    downside = np.clip(losses.sum(axis=-1) / (sigma * np.sqrt(21)), -3, 3)
    asset = all63[t - 62]
    portfolio = windows(market, 63)[t - 62, None, :]
    a = asset - asset.mean(axis=-1, keepdims=True)
    b = portfolio - portfolio.mean(axis=-1, keepdims=True)
    correlation = np.sum(a * b, axis=-1) / (np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1))
    price = np.stack([*momentum, ratio, downside, correlation], axis=-1)

    now = w[t + 1]
    trailing = windows(w[1:], 63, axis=0)[t - 62].mean(axis=-1)
    move5, move21 = (now - w[t + 1 - lag] for lag in (5, 21))
    state = np.stack(
        [
            now,
            now - trailing,
            move5,
            move21,
            now * momentum[1],
            move5 * momentum[0],
            now * downside,
        ],
        axis=-1,
    )

    # Derive civil calendar indicators from month starts alone.
    dates = clock.to_numpy(dtype="datetime64[D]")[t]
    months = dates.astype("datetime64[M]")
    day = (dates - months.astype("datetime64[D]")).astype(int) + 1
    left = ((months + 1).astype("datetime64[D]") - dates).astype(int)
    flags = np.column_stack(
        [
            (day <= 5) | (left <= 6),
            ((months.astype(int) + 1) % 3 == 0) & (day >= 20),
            (day >= 13) & (day <= 19),
        ]
    )
    basket = np.stack([now, momentum[1], momentum[0], move5], axis=-1)
    interactions = (flags[:, None, :, None] * basket[:, :, None, :]).reshape(
        len(t), len(ASSETS), 12
    )
    combined = np.concatenate([price, state, interactions], axis=-1)
    return {"price": price, "state": combined[:, :, :14], "flow": combined}, vol


def _labels(close, cash, vol, h):
    # Row 62 has 63 observations. Last valid origin exits on the final close.
    t = np.arange(62, len(close) - h - 2)
    first = t[:, None] + np.array([1, 2])
    last = first + h
    paid = close[first]
    sold = close[last]
    # Entitlement begins after buying and includes the sale date.
    collected = windows(cash, h, axis=0).sum(axis=-1)[first + 1]
    pnl = (sold - paid) + collected - (sold + paid) * 0.0014
    outcomes = pnl / (paid * 1.0014)
    response = outcomes.mean(axis=1) / (np.sqrt(h) * vol[t - 62])
    expected = np.full_like(close, np.nan)
    expected[t] = np.clip(response, -3.0, 3.0)
    if last[-1, 1] != len(close) - 1:
        raise AssertionError("Last label failed to mature on the panel boundary")
    return expected


def _match(actual, expected, name):
    np.testing.assert_allclose(actual, expected, rtol=0, atol=2e-12, equal_nan=True, err_msg=name)
    return float(np.nanmax(np.abs(actual - expected)))


def verify(p, e, base):
    """Compare every used input and all mature labels, including two prefixes."""
    clock = etf_inputs.sessions("2017-01-03", "2026-12-24")
    if (
        not p.index.equals(base.index)
        or not p.loc[clock[0] :].index.equals(clock)
        or p.index[-len(clock) - 1].strftime("%Y-%m-%d") != "2016-12-30"
    ):
        raise ValueError("Unexpected historical clock")
    marks = p[ASSETS].to_numpy(dtype=float)[-len(clock) - 1 :]
    w = base[ASSETS].to_numpy(dtype=float)[-len(clock) - 1 :]
    if not np.isfinite(w).all() or not np.isfinite(marks).all() or marks.min() <= 0:
        raise ValueError("Bad marks or targets")
    cash = np.zeros((len(clock), len(ASSETS)))
    for ex, actions in e.items():
        if clock[0] <= ex <= clock[-1]:
            row = clock.get_loc(ex)
            for name, payment, amount in actions:
                if payment < ex or not np.isfinite(amount) or amount <= 0:
                    raise ValueError("Invalid distribution")
                cash[row, ASSETS.index(name)] += amount
    features, vol = _inputs(clock, marks, w, cash)
    if any(not np.isfinite(a).all() for a in features.values()):
        raise ValueError("Incomplete input")
    by_horizon = {}
    cuts = (504, clock.get_loc("2023-05-05"))
    for h in (10, 42):
        x, y = observations(p, e, base, h)
        if set(x) != set(features):
            raise ValueError("Unexpected feature groups")
        errors = {
            key: _match(x[key][START:], sample, f"{key} at horizon {h}")
            for key, sample in features.items()
        }
        expected = _labels(marks[1:], cash, vol, h)
        if not np.isfinite(expected[62 : len(clock) - h - 2]).all():
            raise ValueError("Incomplete outcomes")
        label_error = _match(y, expected, f"Response at horizon {h}")
        # Rebuild shortened panels at the first fit and on the SMH split.
        for cut in cuts:
            last = clock[cut]
            events = {day: rows for day, rows in e.items() if day <= last}
            x0, y0 = observations(p.loc[:last], events, base.loc[:last], h)
            for key in features:
                np.testing.assert_array_equal(x0[key][START:], x[key][START : cut + 1])
            end = cut + 1 - h - 2
            np.testing.assert_array_equal(y0[:end], y[:end])
            if y0.shape != (cut + 1, len(ASSETS)) or not np.isnan(y0[end:]).all():
                raise AssertionError("Premature label in a historical prefix")
        by_horizon[str(h)] = {
            "feature_error": errors,
            "label_error": label_error,
            "last_mature_origin": str(clock[-h - 3].date()),
            "unavailable_tail": h + 2,
        }
    return {
        "checked_origins": len(clock) - START,
        "cash_entries": int(np.count_nonzero(cash)),
        "prefixes": [str(clock[i].date()) for i in cuts],
        "by_horizon": by_horizon,
    }
