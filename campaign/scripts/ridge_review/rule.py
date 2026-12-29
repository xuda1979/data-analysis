"""Ridge Response. Compare relative resilience while keeping both budgets fixed."""

PICK = "joint_50_25_0"


def targets(p, memory):
    return positions(p, memory)


def positions(p, memory, *, window=63, averaging=5, hurdle=0.5, prior=4, hedge=0.5, growth=0.25):
    """Only targets() is registered. Arguments serve one-at-a-time diagnostic checks."""
    r = p.pct_change(fill_method=None)
    z = (r / r.rolling(63).std().shift(1)).clip(-3, 3)
    out = memory.copy()

    def shift(a, b, stress, scale, fraction):
        intensity = (stress - hurdle).clip(0, 1)
        votes = z[[a, b]].clip(-1, 1).mul(intensity, axis=0)
        score = votes.rolling(window).sum().div(prior + intensity.rolling(window).sum(), axis=0)
        avg = score.rolling(averaging).mean()
        edge = (scale * (avg[a] - avg[b])).clip(-1, 1).fillna(0)
        delta = memory[b] * fraction * edge.clip(lower=0) + memory[a] * fraction * edge.clip(
            upper=0
        )
        # Leave both original fields untouched while a warmup weight is undefined.
        delta = delta.where(memory[a].notna() & memory[b].notna(), 0.0)
        out[a] += delta
        out[b] -= delta

    shift("GLD", "UUP", -z[["SMH", "QQQ"]].mean(axis=1), 2, hedge)
    shift("SMH", "QQQ", -z[["XLP", "XLV", "XLE"]].median(axis=1), 4, growth)
    return out
