"""Joint use of stress resilience for producing growth and defensive transfers."""

from .spill import resistance, transfer


def allocate(w, shields, gap, joint, back, tilt, release):
    gap_hedge = 2 * (shields.GLD - shields.UUP)
    out = transfer(w, "UUP", "GLD", gap_hedge, 0.5)
    out = transfer(out, "GLD", "UUP", -gap_hedge, back)
    out = transfer(out, "QQQ", "SMH", gap, tilt)
    out = transfer(out, "SMH", "QQQ", -gap, tilt)
    return transfer(out, "UUP", "SMH", joint, release)


def components(p):
    r = p.pct_change(fill_method=None)
    z = (r / r.rolling(63).std().shift()).clip(-3, 3)
    sectors = -z[["XLP", "XLV", "XLE"]].median(axis=1)
    squeeze = (z.UUP - z.TLT) / 2
    growth = -z[["SMH", "QQQ"]].mean(axis=1)
    response = resistance(z, sectors)
    gap = 4 * (response.SMH - response.QQQ)
    joint = 3 * resistance(z, squeeze)[["SMH", "QQQ"]].min(axis=1)
    return resistance(z, growth), gap, joint


def family(p, w):
    scores = components(p)
    for reverse in (0.25, 0.50):
        for tilt in (0.25, 0.50):
            for release in (0.0, 0.25, 0.5):
                yield (
                    f"joint_{int(100 * reverse)}_{int(100 * tilt)}_{int(100 * release)}",
                    allocate(w, *scores, reverse, tilt, release),
                )
        for release in (0.25, 0.50):
            yield (
                f"joint_{int(100 * reverse)}_0_{int(100 * release)}",
                allocate(w, *scores, reverse, 0, release),
            )
