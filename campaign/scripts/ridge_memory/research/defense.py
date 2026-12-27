"""Alternative allocations for the portion of the book providing crash protection."""

import numpy as np
import pandas as pd


def variants(p, events, rotation):
    """Use only information at or before the signal close."""
    growth = ["SMH", "QQQ"]
    funds = ["GLD", "TLT", "UUP"]
    price = p[funds]
    cash = pd.DataFrame(0.0, index=p.index, columns=funds)
    cash.loc[:"2016"] = np.nan
    for day, rows in events.items():
        if day in cash.index:
            for symbol, _, amount in rows:
                if symbol in funds:
                    cash.at[day, symbol] += amount
    moves = p.pct_change(fill_method=None)
    moves[funds] = (price.diff() + cash) / price.shift()
    risk = moves.rolling(63).std()
    month = moves.rolling(21).sum() / (risk * np.sqrt(21))

    def one_way(src, dst, impulse, fraction=0.5, base=rotation):
        # Abstain until the dated distribution history supports the calculation.
        share = impulse.clip(0.0, 1.0).rolling(5).mean().fillna(0.0) * fraction
        value = base[src] * share
        w = base.copy()
        w[src] -= value
        w[dst] += value
        return w

    # Use correlations estimated before the shock. The same duration move means
    # something different for gold and equities in an inflationary selloff.
    price_shock = (-month.TLT).clip(0.0, 1.0)
    bond = moves.TLT.shift(21)
    contagion = moves[["GLD", *growth]].shift(21).rolling(126).corr(bond).clip(0.0, 0.5) * 2
    gold = price_shock * contagion.GLD * (month.UUP > 0)
    yield "hedge2_duration_gold", one_way("GLD", "UUP", gold)
    duration = one_way("GLD", "UUP", gold)
    for asset in growth:
        impulse = price_shock * contagion[asset] * (month.UUP > 0)
        duration = one_way(asset, "UUP", impulse, 0.25, duration)
    yield "hedge2_duration_all", duration

    # Gold breaking away from failing bonds indicates a different hedge regime.
    divergence = price_shock * month.GLD.clip(0.0, 1.0)
    yield "hedge2_duration_break", one_way("UUP", "GLD", divergence)
    energy = ((month.XLE - 0.5 * (month.XLP + month.XLV)) / 2).clip(0.0, 1.0)
    yield "hedge2_inflation", one_way("UUP", "GLD", energy * divergence)

    # Count deficit days rather than ordinary correlation. Defensive returns are
    # capped at zero, so a single outsized profitable session cannot mask failures.
    down = moves[growth].mean(axis=1) < 0
    deficit = (-moves[funds] / risk[funds].shift()).clip(0.0, 2.0).mul(down, axis=0)
    damage = deficit.rolling(63).sum().div(down.rolling(63).sum(), axis=0)
    edge = (damage.UUP - damage.GLD) * 4
    shelter = one_way("UUP", "GLD", edge * (month.GLD > 0))
    yield "hedge2_shelter", shelter
    yield "hedge2_deficit", one_way("GLD", "UUP", -edge * (month.UUP > 0), base=shelter)

    # Evidence of a persistent breakout in the underlying prices of tradable
    # funds. The 21-session persistence score is robust to the exact expiry
    # of any one old high and ignores the magnitude of the largest up-day.
    high = p.rolling(63).max().shift()
    hits = (p > high).rolling(21).sum()
    firm = ((hits.GLD - hits.UUP) / 5).clip(0.0, 1.0)
    rising = one_way("UUP", "GLD", firm)
    yield "hedge2_highs", rising
    # Release only one quarter of dollar holdings when both growth funds
    # confirm a breakout and leadership on the defensive side is weakening.
    turn = ((hits[growth].min(axis=1) - hits.UUP) / 5).clip(0.0, 1.0)
    resume = one_way("UUP", "SMH", turn, 0.25)
    yield "hedge2_resume", resume
    yield "hedge2_confirm", one_way("UUP", "SMH", turn, 0.25, rising)
    yield "hedge2_recover", one_way("UUP", "SMH", turn, 0.25, shelter)
