"""Follow-up on separation of today's entire range from the previous ranges."""

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from . import screen


def separation(bars, n):
    _, high, low, _ = bars
    h, lows = high.to_numpy(), low.to_numpy()

    def prior(x):
        return sliding_window_view(x[:-1], n, axis=0)

    below = (prior(h) < lows[n:, :, None]).mean(axis=2)
    above = (prior(lows) > h[n:, :, None]).mean(axis=2)
    raw = pd.DataFrame(below - above, index=high.index[n:], columns=high.columns)
    return raw.rolling(5).mean().reindex(high.index)


def proposals(p, w, bars, leaders):
    for tag, groups in (("single", ["range"]), ("joint", ["area", "range", "retain", "wait"])):
        start = screen.combine(groups, p, w, bars, leaders)
        for n in (21, 63):
            s = separation(bars, n)
            d = (s.XLV + s.XLP) / 2
            for signal, weight in (
                ("broad", np.minimum(s.SMH, d)),
                ("lead", np.minimum(s.SMH, s.SMH - d)),
                ("split", np.minimum(-s.SMH, d)),
            ):
                # In the split state bid for protection in gold.
                asset = "GLD" if signal == "split" else "SMH"
                for mode in ("cash", "dollar"):
                    source = (
                        (0.95 - start.sum(axis=1)).clip(0, 0.15)
                        if mode == "cash"
                        else 0.25 * start.UUP
                    )
                    move = weight.clip(0, 1) * source
                    out = start.copy()
                    out[asset] += move
                    if mode == "dollar":
                        out.UUP -= move
                    yield f"{tag}_{n}_{signal}_{mode}", out
