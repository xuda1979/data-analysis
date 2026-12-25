"""Optional reconstruction of the 51 development trials, including rejected OHLC inputs."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .. import champion_etf as trial, etf_inputs, etf_dollar
from . import model
from .replay import verify_code
from .inference import intervals

EQ = model.GROWTH
SECTORS = model.SECTORS
AUX = ["SMH", "XLV", "XLP"]
BARS_SHA = "96fa4bd4185215fc5cb919106769bb5d50fae8de214bfddc7bd3eaa342bf1a48"


def bars(p, path):
    """Never used by the registered strategies or the forward evaluator."""
    if trial.digest(path) != BARS_SHA:
        raise ValueError("Supplementary historical marks changed")
    ext = pd.read_csv(path, index_col="date", parse_dates=True)
    data = {s: pd.read_csv(trial.ETF_DIR / (s + ".csv"), index_col=0,
                           parse_dates=True).loc[p.index[0]:trial.CUTOFF] for s in AUX}
    bundle = []
    for field in ("open", "high", "low", "close"):
        x = pd.concat([pd.DataFrame({s: data[s][field] for s in AUX}),
                       pd.DataFrame({s: ext[s + "_" + field] for s in AUX})])
        trial.validate(x)
        if not x.index.equals(p.index):
            raise ValueError("Misaligned bars")
        bundle.append(x)
    o, h, low, c = bundle
    np.testing.assert_array_equal(c, p[AUX])
    if (h < np.maximum(o, c)).any().any() or (low > np.minimum(o, c)).any().any() or (low == h).any().any():
        raise ValueError("Invalid session range")
    return bundle


def bonds(w, share):
    b = w.copy()
    funds = w.TLT + w.UUP
    b.TLT = (funds * share).where(share.notna(), w.TLT)
    b.UUP = (funds - b.TLT).where(share.notna(), w.UUP)
    return b


def income_tests(p, events, w):
    cash = pd.DataFrame(0., index=p.index, columns=["TLT", "UUP"])
    cash.loc[:"2016-12-31"] = np.nan
    for day, rows in events.items():
        for name, _, amount in rows:
            if name in cash:
                cash.at[day, name] += amount
    px = p[cash.columns]
    change = (px.diff() + cash) / px.shift(1)

    def gain(n):
        return (px.diff(n) + cash.rolling(n).sum()) / px.shift(n)

    def pressure(daily, move):
        z = move / (daily.rolling(21).std() * np.sqrt(21))
        return z.clip(0, 2).rolling(10).mean() / 4

    old = pressure(px.UUP.pct_change(fill_method=None), px.UUP.pct_change(21, fill_method=None))
    new = pressure(change.UUP, gain(21).UUP)
    cut = ((new - old)/(1 - old)).clip(0, .5).fillna(0.)
    x = w.copy()
    exposed = EQ + ["GLD"]
    x[exposed] = w[exposed].mul(1-cut, axis=0)
    x.UUP += w[exposed].sum(axis=1) * cut
    yield "cash_dollar", x
    m = p.pct_change(63, fill_method=None)
    rotation = m.XLP + m.XLV > m.SMH + m.QQQ
    risk = (.12 / (change.TLT.rolling(21).std() * np.sqrt(252))).clip(upper=1.)
    strength = gain(63).TLT
    share = .5 * (rotation * (strength > 0).where(strength.notna()).astype(float) * risk).rolling(5).mean()
    yield "cash_treasury", bonds(w, share)
    yield "cash_both", bonds(x, share)
    for h in (21, 63, 126):
        yield f"cash_relative_{h}", bonds(w, model.bond_share(p, events, h))


def reversals(p, w):
    r = p.pct_change(fill_method=None)
    for n in (3, 10):
        move = r.rolling(n).sum()
        prior = r.shift(n).rolling(126)
        hits = move < -np.sqrt(n) * prior.std()
        beta = prior.cov(r.QQQ.shift(n)).SMH / prior.var().QQQ
        var = prior.var().SMH - beta.pow(2) * prior.var().QQQ
        z = (beta * move.QQQ - move.SMH) / np.sqrt(n * var.clip(lower=1e-12))
        local = (move.SMH < 0) & (p.SMH > p.SMH.rolling(200).mean()) & (hits[EQ+SECTORS].sum(axis=1) < 3)
        x = w.copy()
        shift = .5 * w.QQQ * ((z-1).clip(0, 1) * local).rolling(3).mean()
        x.SMH += shift
        x.QQQ -= shift
        yield f"isolated_chips_{n}", x
        indicators, cut = model.pullback(p, n)
        b = w.copy()
        b[EQ] += indicators.mul(.5 * (.95-w.sum(axis=1)).clip(0, .1), axis=0)
        yield f"isolated_growth_{n}", b
        q = b.copy()
        q[EQ] = b[EQ].mul(1-cut, axis=0)
        yield f"isolated_guard_{n}", q


def paths(p, w):
    growth = p.pct_change(fill_method=None)[EQ].mean(axis=1)
    hit = growth < -growth.shift(1).rolling(63).std()
    broad_loss = p[SECTORS].pct_change(2, fill_method=None).lt(0).mean(axis=1)
    spill = (hit.shift(2, fill_value=False) * (2*broad_loss-1)).rolling(21).sum()
    efficiency = p.diff(21) / p.diff().abs().rolling(21).sum()
    rotation = (-efficiency[EQ].mean(axis=1)*4).clip(0, 1) * efficiency[SECTORS].gt(0).mean(axis=1)
    failed = (p.eq(p.rolling(21).max()).shift(5, fill_value=False) &
              (p.pct_change(5, fill_method=None) <
               -p.pct_change(fill_method=None).shift(5).rolling(21).std())).rolling(21).max()
    cascade = failed[EQ].mean(axis=1) * failed[SECTORS].mean(axis=1)
    for key, state in [("spill", (spill/3).clip(0, 1)), ("rotation", rotation), ("cascade", cascade)]:
        cut = .25 * state.rolling(5).mean()
        b = w.copy()
        b[EQ] = w[EQ].mul(1-cut, axis=0)
        yield key+"_cash", b
        x = b.copy()
        x.GLD += w[EQ].sum(axis=1) * cut * (p.GLD > p.GLD.shift(63))
        yield key+"_gold", x


def session_tests(p, w, bar):
    o, high, low, c = bar
    day = np.log(c/o)
    overnight = np.log(o/c.shift(1))
    position = (2*c-high-low)/(high-low)

    def spread(x):
        return x.SMH - .5*(x.XLP+x.XLV)

    for n in (5, 21):
        def strength(x):
            z = x.rolling(n).mean() * np.sqrt(n) / x.rolling(63).std()
            return (z.clip(-2, 2)/2).rolling(3).mean()

        for key, driver in [("fade", -spread(day)), ("gap", spread(overnight-day)),
                            ("weak", -spread(position)), ("late", -day.SMH)]:
            b = w.copy()
            b[EQ] = w[EQ].mul(1-.25*strength(driver).clip(lower=0), axis=0)
            yield f"{key}_{n}", b
        for key, driver in [("bounce", -spread(day)), ("clv", -spread(position))]:
            b = w.copy()
            b.SMH += ((.95-w.sum(axis=1)).clip(0, .15) * strength(driver).clip(lower=0)
                      * (c.SMH > c.SMH.rolling(200).mean()))
            yield f"{key}_{n}", b
        state = strength(spread(overnight-day))
        b = w.copy()
        b[EQ] = w[EQ].mul(1-.25*state.clip(lower=0), axis=0)
        up = (-state).clip(lower=0)
        b.SMH += up * (.95-w.sum(axis=1)).clip(0, .25)
        yield f"gap_idle_{n}", b
        x = b.copy()
        transfer = .25 * up * w.GLD
        x.GLD -= transfer
        x.SMH += transfer
        yield f"gap_symmetric_{n}", x
        mom = p[["GLD", "UUP"]].pct_change(63, fill_method=None)
        win = (mom.rank(axis=1, ascending=False, method="first") == 1) & (mom > 0)
        shift = win.rolling(5).mean().mul(w[EQ].sum(axis=1)*.25*state.clip(lower=0), axis=0)
        for tag, base in [("idle", b), ("sym", x)]:
            q = base.copy()
            q[["GLD", "UUP"]] += shift
            yield f"gap_{tag}_hedge_{n}", q


def universe(p, events, w, bar):
    yield from income_tests(p, events, w)
    rev = dict(reversals(p, w))
    yield from rev.items()
    yield from paths(p, w)
    session = dict(session_tests(p, w, bar))
    yield from session.items()
    full, trimmed = rev["isolated_growth_3"], rev["isolated_guard_3"]
    released = full[EQ].sum(axis=1) - trimmed[EQ].sum(axis=1)
    for name in ("GLD", "UUP", "TLT"):
        x = trimmed.copy()
        x[name] += released * (p[name] > p[name].shift(63))
        yield "guard_"+name, x
    relative = bonds(trimmed, model.bond_share(p, events))
    yield "guard_cash63", relative
    spare = (.95-full.sum(axis=1)).clip(lower=0.)
    for key in ("bounce_21", "clv_21"):
        delta = (session[key].SMH - w.SMH).clip(upper=spare) * (released == 0.)
        for tag, base in [("guard", trimmed), ("cash", relative)]:
            x = base.copy()
            x.SMH += delta
            yield tag+"_"+key, x
    for n in (5, 21):
        x = w.copy()
        x[EQ] = (session[f"gap_{n}"][EQ] + w[EQ]) / 2
        x.SMH += session["bounce_21"].SMH - w.SMH
        yield f"asymmetric_{n}", x
    x = relative.copy()
    move = (w.QQQ-rev["isolated_chips_10"].QQQ).clip(upper=x.QQQ) * (released == 0.)
    x.SMH += move
    x.QQQ -= move
    yield "cash_chips", x
    yield "guard_cash_combo", model.guard(p, events, w)
    x = relative.copy()
    x.UUP += released * (p.UUP > p.UUP.shift(63))
    yield "guard_cash_base", x


def run(args):
    verify_code()
    p, events, rf, _ = etf_inputs.load(args.extension, args.distributions, args.rates,
                                       etf_inputs.CALENDAR[:0])
    args.output.mkdir(parents=True)
    w = model.ridge(p)
    rows, returns = [], {}
    controls = [("reference", trial.signals(p, baseline=True)), ("dollar", etf_dollar.targets(p)),
                ("ridge", w)]
    for name, weights in controls + list(universe(p, events, w, bars(p, args.bars))):
        for case, options in [("standard", {}), ("double_fee", {"bps": 14}), ("extra_delay", {"lag": 2})]:
            d, _ = trial.simulate(p, weights, "2017-01-03", trial.LAST_TEST, events,
                                  band=0 if name == "reference" else .08, **options)
            if case == "standard":
                returns[name] = d.ret
            m = trial.measures(d, rf)
            rows.append(dict(name=name, case=case, **{k: m[k] for k in (
                "cagr", "drawdown", "excess_sharpe", "zero_sharpe", "turnover_252")}))
    pd.DataFrame(rows).to_csv(args.output/"screen.csv", index=False, float_format="%.12g")
    intervals(pd.DataFrame(returns), args.output/"intervals.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("extension", "distributions", "rates", "bars", "output"):
        cli.add_argument("--"+key, type=Path, required=True)
    run(cli.parse_args())
