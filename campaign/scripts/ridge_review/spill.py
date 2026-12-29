"""Test how often pressure in other ETFs reaches each candidate holding."""


def resistance(z, source):
    """Count positive and negative responses on the same hostile days."""
    # Treat a 1-sigma return as a full vote in either direction. Ignore
    # routine moves by the source. Four neutral votes shrink rare shocks.
    stress = (source - 0.5).clip(0, 1)
    votes = z.clip(-1, 1).mul(stress, axis=0)
    score = votes.rolling(63).sum().div(4 + stress.rolling(63).sum(), axis=0)
    return score.rolling(5).mean()


def transfer(w, src, dst, signal, cap):
    """Fund each transfer from an existing holding without spending cash."""
    amount = w[src] * cap * signal.clip(0, 1).fillna(0)
    result = w.copy()
    result[src] -= amount
    result[dst] += amount
    return result


def family(p, w):
    r = p.pct_change(fill_method=None)
    z = (r / r.rolling(63).std().shift()).clip(-3, 3)
    sectors = -z[["XLP", "XLV", "XLE"]].median(axis=1)
    squeeze = (z.UUP - z.TLT) / 2
    growth = -z[["SMH", "QQQ"]].mean(axis=1)

    # A tightening dollar and falling bonds can reach equities even when
    # sector breadth is still intact. Evaluate each route separately.
    shields = resistance(z, growth)
    lead = 2 * (shields.GLD - shields.UUP)
    hedge = transfer(w, "UUP", "GLD", lead, 0.50)
    yield "spill_hedge", hedge
    yield "spill_switch", transfer(hedge, "GLD", "UUP", -lead, 0.25)
    for name, source in (("sector", sectors), ("squeeze", squeeze)):
        response = resistance(z, source)
        # Keep equity exposure fixed when reallocating between growth funds.
        gap = 4 * (response.SMH - response.QQQ)
        tilt = transfer(w, "QQQ", "SMH", gap, 0.50)
        yield "spill_" + name + "_tilt", transfer(tilt, "SMH", "QQQ", -gap, 0.50)

        # Rotate dollar exposure into gold only if it absorbed the shock
        # profitably. Avoid a dollar comparator here
        # because the squeeze already conditions on the dollar.
        gold = 3 * response.GLD
        yield "spill_" + name + "_gold", transfer(w, "UUP", "GLD", gold, 0.50)

        # When both growth funds hold up, release part of dollar protection.
        joint = 3 * response[["SMH", "QQQ"]].min(axis=1)
        yield "spill_" + name + "_growth", transfer(w, "UUP", "SMH", joint, 0.25)
