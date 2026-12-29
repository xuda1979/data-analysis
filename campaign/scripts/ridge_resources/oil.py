"""Two energy funds, actual whole-share lots and an explicit smoothing control."""

import numpy as np
import pandas as pd

from .. import champion_etf as etf
from .panel import ASSETS, HISTORY

DIGESTS = {
    "USO": "0b5e5b78643ee2c045129159426157ee3976e1241070d8b017a54652cb2f23d7",
    "UNG": "5ed3ae47253503c05401eea4c5bb03870b782f2eec65cca8b03810722c9ded7d",
}
ENERGY = list(DIGESTS)
ALL = ASSETS + ENERGY
PARENTS = ["retest", "increment", "event"]
SMOOTH = [k + "_smooth" for k in PARENTS]
NAMES = [
    f"{k}_{kind}_{n}_{mode}"
    for n in (21, 63)
    for kind in ("trend", "shock", "cover")
    for k in PARENTS
    for mode in ("idle", "rotate")
]


def multiples(index):
    return np.column_stack(
        (
            np.where(index < "2020-04-29", 8, 1),
            np.select([index < "2018-01-05", index < "2024-01-24"], [16, 4], default=1),
        )
    )


def read():
    frames = []
    for ticker, pin in DIGESTS.items():
        path = etf.ETF_DIR / (ticker + ".csv")
        if etf.digest(path) != pin:
            raise ValueError("Wrong energy archive")
        d = pd.read_csv(path, parse_dates=["date"], index_col="date").loc[HISTORY[0] : HISTORY[-1]]
        if not d.index.equals(HISTORY) or list(d) != ["open", "high", "low", "close", "vol"]:
            raise ValueError("Invalid energy calendar")
        etf.validate(d)
        if (d.high < d[["open", "low", "close"]].max(axis=1)).any() or (
            d.low > d[["open", "close"]].min(axis=1)
        ).any():
            raise ValueError("Invalid energy ranges")
        frames.append(d)
    p, v = [
        pd.DataFrame({s: d[col] for s, d in zip(ENERGY, frames, strict=True)})
        for col in ("close", "vol")
    ]
    factor = multiples(HISTORY)
    physical = p / factor
    err = (physical - physical.round(2)).abs().max()
    if err.max() > 0.000011:
        raise ValueError("Observed energy mark off physical penny")
    return physical.round(2) * factor, v, err.to_dict()


def smooth(w):
    out = w.rolling(3).mean()
    out.iloc[:3] = w.iloc[:3]
    # All targets are long. Remove any residual sub-ulp from a rolling sum.
    if out.min().min() < -1e-13:
        raise ValueError("Infeasible moving average")
    return out.clip(lower=0)


def proposals(p, v, parents):
    r = p.pct_change(fill_method=None)
    depth = (p[ENERGY] * v[ENERGY]).rolling(21).median().shift()
    dates = parents["retest"].index[3:]
    funds = r[ENERGY]
    other = funds.iloc[:, ::-1].set_axis(ENERGY, axis=1)
    growth = (r.SMH + r.QQQ) / 2
    safe = (r.GLD + r.TLT) / 2

    def z(x, n):
        return x.rolling(n).mean() * np.sqrt(n) / x.rolling(n).std()

    for n in (21, 63):
        volatility = funds.rolling(n).std()
        trend = z(funds, n)
        shock = np.minimum(np.minimum(trend, z(funds.sub(growth, axis=0), n)), z(funds - other, n))
        cover = np.minimum(trend, z(funds.sub(safe, axis=0), n))
        for signal, score in (("trend", trend), ("shock", shock), ("cover", cover)):
            amount = 0.05 * (score / 2).clip(0, 1) * (0.015 / volatility).clip(upper=1)
            updated = amount.where(depth >= 25e6, 0).loc[dates[::5]].to_numpy()
            target = updated.repeat(5, axis=0)[: len(dates)]
            total = target.sum(axis=1)
            for k in PARENTS:
                now = parents[k].loc[dates]
                available = (0.95 - now.sum(axis=1)).clip(lower=0).to_numpy()
                scale = np.divide(
                    available, total, out=np.ones_like(total), where=total > available
                )
                idle = parents[k].copy()
                idle.loc[dates, ENERGY] = target * scale[:, None]
                yield f"{k}_{signal}_{n}_idle", idle
                rotate = parents[k].copy()
                rotate.loc[dates] = now.mul(1 - total / 0.95, axis=0)
                rotate.loc[dates, ENERGY] = target
                yield f"{k}_{signal}_{n}_rotate", smooth(rotate)
