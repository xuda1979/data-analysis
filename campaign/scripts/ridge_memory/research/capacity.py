"""Exposure limits based on realized losses and persistent leadership."""

import numpy as np

GROWTH = ["SMH", "QQQ"]


def variants(p, events, rotation):
    """Ten prespecified applications of trend reliability and downside capacity."""
    room = (0.95 - rotation.sum(axis=1)).clip(0, 0.25)
    growth = rotation[GROWTH].sum(axis=1)
    changes = p.pct_change(fill_method=None)
    gain = p.pct_change(63, fill_method=None)
    # Remove the strongest day so a single outsized rebound cannot drive a signal.
    part = changes[GROWTH].rolling(63)
    z = (part.sum() - part.max()) / (part.std() * np.sqrt(63))
    broad = z.min(axis=1).clip(0.0, 1.0)
    winners = (p[GROWTH] > p[GROWTH].rolling(126).mean()).all(axis=1)
    gate = (broad * winners).rolling(5).mean()

    # Add at most half of the existing dollar hedge if available cash
    # cannot fund desired growth. Keep the same long-only gross ceiling.
    def release(fraction, use_dollar):
        transfer = (fraction - room).clip(lower=0.0)
        if use_dollar:
            transfer = transfer.clip(upper=0.5 * rotation.UUP)
        else:
            transfer = transfer * 0.0
        extra = fraction.clip(upper=room) + transfer
        weight = rotation.copy()
        weight.UUP -= transfer
        weight.SMH += extra * 0.5
        weight.QQQ += extra * 0.5
        return weight

    yield "deploy_consensus_cash", release(0.20 * gate, False)
    yield "deploy_consensus_pool", release(0.20 * gate, True)

    for days in (1, 5):
        # Estimate one-sided annualized risk from actual trailing close changes.
        # The five-session estimator includes overlapping observations and
        # captures clusters of losses that a one-day variance can understate.
        moves = p[GROWTH].pct_change(days, fill_method=None)
        down = moves.clip(upper=0.0).pow(2).rolling(63).mean()
        sigma = np.sqrt(2 * 252 * down / days)
        # Upper bound using the triangle inequality for downside RMS.
        used = (rotation[GROWTH] * sigma).sum(axis=1)
        per_unit = sigma.mean(axis=1)
        slack = ((0.12 - used) / per_unit).clip(0, 0.20)
        extra = (slack * broad * winners).rolling(5).mean()
        yield f"deploy_slack_{days}", release(extra, True)

        cap = (1 - 0.15 / used).clip(0, 0.50).rolling(5).mean()
        # Limit relative growth risk, keeping unallocated cash uninvested.
        capped = rotation.copy()
        capped[GROWTH] = rotation[GROWTH].mul(1 - cap, axis=0)
        yield f"deploy_limit_{days}", capped
        # Redirect excess risk capital to an appreciating GLD.
        hedge = capped.copy()
        hedge.GLD += growth * cap * (gain.GLD > 0)
        yield f"deploy_refuge_{days}", hedge

        # Leave a 3 percentage point gap between expansion and contraction.
        combined = release(extra, True)
        combined[GROWTH] -= rotation[GROWTH].mul(cap, axis=0)
        combined.GLD += growth * cap * (gain.GLD > 0)
        yield f"deploy_corridor_{days}", combined
