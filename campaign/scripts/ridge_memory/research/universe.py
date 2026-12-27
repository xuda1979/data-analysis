"""Development proposals grouped in the order evaluated."""

from . import capacity, defense, flow, shocks


def combine(p, events, rotation):
    """After the 39 original trials, combine the independent mechanisms."""
    candidates = dict(shocks.variants(p, events, rotation))
    brake = candidates["path_spread_gold"]
    extra = candidates["path_idle"] - rotation
    reduction = brake - rotation
    forecast = dict(flow.variants(p, events, rotation))["flow_both_tilt"]
    yield "mix_spare", brake + extra
    yield "mix_ridge", dict(shocks.variants(p, events, forecast))["path_spread_gold"]
    for key in ("highs", "confirm", "shelter", "recover"):
        hedge = dict(defense.variants(p, events, rotation))["hedge2_" + key]
        # First adjust the defensive book. Apply the cut to both old and new growth.
        limited = dict(shocks.variants(p, events, hedge))["path_spread_gold"]
        yield "mix_" + key, limited
        yield "mix_" + key + "_spare", limited + extra
    # Stronger response to outstanding shocks only. Check the value of
    # sizing an otherwise identical indicator at twice its original strength.
    yield "mix_strong", rotation + 2 * reduction + extra
    preferred = dict(defense.variants(p, events, rotation))["hedge2_confirm"]
    limited = dict(shocks.variants(p, events, preferred))["path_spread_gold"]
    yield "mix_strong_confirm", preferred + 2 * (limited - preferred) + extra


def family(p, events, rotation):
    for module in (shocks, capacity, defense, flow):
        yield from module.variants(p, events, rotation)
    yield from combine(p, events, rotation)
