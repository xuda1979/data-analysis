"""Does the session confirm the opening move outside yesterday's range?"""

GROWTH = ["SMH", "QQQ"]


def evidence(bars, n):
    o, h, low, _ = bars
    # Only the portion of an opening gap outside the previous bar is at risk.
    up = (o - h.shift()).clip(lower=0)
    down = (low.shift() - o).clip(lower=0)
    kept = (low - h.shift()).clip(lower=0) - (low.shift() - h).clip(lower=0)
    # A completely rejected gap votes in the opposite direction.
    vote = 2 * kept - (up - down)
    scale = (h - low).rolling(21).mean().shift()
    num = (vote / scale).clip(-2, 2).rolling(n).sum()
    den = ((up + down) / scale).clip(0, 2).rolling(n).sum()
    scores = num / (2 + den)
    return (scores.SMH - (scores.XLV + scores.XLP) / 2).clip(-1, 1).rolling(5).mean()


def family(w, bars):
    for n in (42, 126):
        s = evidence(bars, n)
        out = w.copy()
        transfer = 0.50 * (s.clip(lower=0) * w.QQQ + s.clip(upper=0) * w.SMH)
        out.SMH += transfer
        out.QQQ -= transfer
        yield f"range_switch_{n}", out
        out = w.copy()
        out.SMH += (0.95 - w.sum(axis=1)).clip(0, 0.20) * s.clip(0, 1)
        yield f"range_add_{n}", out
        for mode in ("cash", "gold"):
            out = w.copy()
            cut = 0.5 * (-s).clip(0, 1)
            out[GROWTH] = w[GROWTH].mul(1 - cut, axis=0)
            if mode == "gold":
                out.GLD += cut * w[GROWTH].sum(axis=1)
            yield f"range_{mode}_{n}", out
