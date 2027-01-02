"""Learn how often a request for more exposure survives the settlement wait."""


def confidence(w, horizon):
    # For each increase from b to b+d measure the minimum part of d retained
    # over the following horizon closes. Only mature observations contribute.
    changes = w.diff().clip(lower=0).shift(horizon)
    old = w.shift(horizon + 1)
    kept = (w.rolling(horizon).min() - old).clip(lower=0).clip(upper=changes)
    return (kept.rolling(126).sum() + 0.25) / (changes.rolling(126).sum() + 0.5)


def family(w):
    # Cut only the part requested above the trailing low. Falling weights
    # are never supported above today's target to save a trade.
    for n in (3, 10):
        risk = 1 - confidence(w, n)
        transient = w - w.rolling(n + 1).min()
        for label, cols in (
            ("growth", ["SMH", "QQQ"]),
            ("defense", ["GLD", "TLT", "UUP"]),
            ("all", list(w)),
        ):
            out = w.copy()
            out[cols] -= 0.5 * risk[cols] * transient[cols]
            yield f"retain_{label}_{n}", out
        out = w.copy()
        # Release capacity to the historically more persistent of the growth
        # and gold requests, only when it survives at least half the time.
        a = (1 - 2 * risk[["SMH", "QQQ"]].max(axis=1)).clip(0, 1)
        b = (1 - 2 * risk.GLD).clip(0, 1)
        free = (0.95 - w.sum(axis=1)).clip(0, 0.20)
        out.SMH += free * a * (a > b)
        out.GLD += free * b * (b > a)
        yield f"retain_spare_{n}", out
