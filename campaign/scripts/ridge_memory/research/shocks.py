"""Causal path memory from dated equity shocks using closes alone."""

GROWTH = ["SMH", "QQQ"]
SECTOR = ["XLP", "XLV", "XLE"]


def variants(p, events, rotation):
    """Compare temporary equity dislocations with sustained repricing."""
    prices = p[GROWTH + SECTOR + ["GLD", "UUP"]]
    r = prices.pct_change(fill_method=None)
    shocks = r / r.rolling(63).std().shift(1)
    # At each close record the remaining fraction of a large move that
    # still needs to be unwound to recover the close preceding the shock.
    # Count it as healed permanently after the first successful retest.
    states = {}
    for direction in (-1, 1):
        origin = prices.shift(1)
        action = (direction * shocks - 1).clip(0, 1)
        burden = 0
        for age in range(1, 11):
            barrier = origin.shift(age)
            change = direction * (prices.shift(age) - barrier)
            excursion = prices.rolling(age).max() if direction < 0 else prices.rolling(age).min()
            same_side = (direction * (excursion - barrier)) > 0
            gap = direction * (prices - barrier)
            remaining = (gap / change.where(change > 0, 1)).clip(0, 1)
            burden += action.shift(age) * same_side * remaining
        states[direction] = burden.rolling(5).mean()

    loss = states[-1]
    edge = states[1] - loss
    eq_loss = loss[GROWTH].mean(axis=1)
    broad = loss[SECTOR].mean(axis=1)
    direction = edge[GROWTH].mean(axis=1)
    weak = (edge[SECTOR].mean(axis=1) - direction).clip(0, 1)
    safe = prices.GLD.gt(prices.GLD.shift(63))
    for name, pressure in (
        ("backlog", eq_loss.clip(0, 1)),
        ("shared", eq_loss.clip(0, 1) * broad.clip(0, 1)),
        ("spread", weak),
    ):
        cut = 0.25 * pressure
        x = rotation.copy()
        released = x[GROWTH].sum(axis=1) * cut
        x[GROWTH] = x[GROWTH].mul(1 - cut, axis=0)
        yield "path_" + name + "_cash", x
        b = x.copy()
        b.GLD += released * safe
        yield "path_" + name + "_gold", b

    # A persistent gain should induce a transfer from the weaker asset;
    # if gains have faded, do not chase the initial jump.
    for name, a, b in (("growth", "SMH", "QQQ"), ("hedge", "GLD", "UUP")):
        spread = (edge[a] - edge[b]).clip(-1, 1)
        x = rotation.copy()
        shift = 0.25 * (spread.clip(lower=0) * x[b] + spread.clip(upper=0) * x[a])
        x[a] += shift
        x[b] -= shift
        yield "path_" + name, x

    # Deploy only unused capital. SMH receives at most half of the spare
    # budget; the other half is reserved for the broad growth fund.
    spare = (0.95 - rotation.sum(axis=1)).clip(0, 0.20)
    x = rotation.copy()
    x[GROWTH] += edge[GROWTH].clip(0, 1).mul(0.5 * spare, axis=0)
    yield "path_idle", x
    x = rotation.copy()
    x.GLD += edge.GLD.clip(0, 1) * spare * safe
    yield "path_idle_gold", x
