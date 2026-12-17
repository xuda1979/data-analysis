"""BOOK_REWEIGHT_ORACLE_1 — report-only NON-STATIC probe: can a causal annual
walk-forward REFIT of the full honest book (through the champion's own caps) beat
the pinned static champion OOS?

No seal. Decides whether a sealed time-varying-book HUNT is warranted.

Why this is NOT a retry of ITER17 (archived REJECT in rawew13v2_build.py ~line 281):
  ITER17's wf_relw_frame() refits fit_relw() RAW -- no apply_brwt_cap, no cap_block(NG),
  and crucially no CFX4 re-pin -- and its measured +0.389pp ann edge was attributed
  entirely to CFX4 (drop CFX4 -> -0.016pp). The champion pipeline re-pins CFX4 to 0 and
  applies the brwt (0.30) and NG (0.28) block caps. This probe runs the SAME caps at every
  refit, so it is the exact time-varying analogue of the champion, not the CFX4-leaky ITER17.

Candidates (all lawful: weights at refit date t use df[df.index < t] only):
  S            : static single fit on IS<2017 then capped (== champion; identity control)
  WF-<step>    : expanding-window refit every <step> via pipeline(fit_relw->brwt->NG)
Also reports an IS->OOS rank correlation across (step,shrink) variants: if past does not
predict future among lawful time-varying books, selection is impossible.

Run: .venv/bin/python campaign/hunts/BOOK_REWEIGHT_ORACLE_1/work/wf_refit_probe.py
"""
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = "/home/david/software/data-analysis"
BUILDER = f"{ROOT}/campaign/scripts/rawew13v2_build.py"
CHAMP_CSV = f"{ROOT}/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"

OOS_START = pd.Timestamp("2017-01-02")
OOS_END = pd.Timestamp("2026-08-28")
IS_END = pd.Timestamp("2017-01-01")
WF_FIRST = "2011-01-03"
WF_MIN_ROWS = 500
# cadence variants to test (bounded); shrink pinned to champion 0.70, plus a 0.5/0.9 spread for rank corr
STEPS = ["YS", "2YS", "QS"]
SHRINKS = [0.5, 0.7, 0.9]


def load_builder():
    spec = importlib.util.spec_from_file_location("rawew13v2_build", BUILDER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rawew13v2_build"] = mod
    spec.loader.exec_module(mod)
    mod.ROOT = ROOT
    return mod


def build_df(B):
    parts = {}
    for n in B.NAMES:
        s = B.load(B.PATHS[n])
        if n == "C5ngsum":
            s = s[s.index <= B.C5NGSUM_TRUNC]
        parts[n] = s.dropna()
    df = pd.DataFrame(parts).reindex(columns=list(B.NAMES))
    df = df[df.index >= "2008-03-31"]
    df = df[df.index <= B.VINTAGE_END]
    return df


def pipeline(B, fit_relw_vec):
    """Champion post-fit caps -> lawful relw summing to 1 (CFX4 re-pinned to 0 by brwt cap)."""
    relw = pd.Series(fit_relw_vec, index=B.NAMES).astype(float)
    relw = B.apply_brwt_cap(relw, cap=B.W_BRWT_CAP)
    relw = B.cap_block(relw, B.NG_BLOCK, B.W_NG_CAP)
    return relw / relw.sum()


def net_from_frame(B, df, relw_ts):
    """NAV-drift net with time-varying relw (DataFrame aligned to df.index)."""
    nav = (1 + df.fillna(0)).cumprod().shift(1).fillna(1.0)
    d2 = nav.div(nav.mean(axis=1), axis=0).mul(relw_ts, axis=1)
    d2 = d2.div(d2.sum(axis=1), axis=0) * len(B.NAMES)
    Wg = d2 * (B.GEAR / len(B.NAMES))
    port = (df.fillna(0).values * Wg.values).sum(axis=1)
    to = (Wg.diff().abs().sum(axis=1)).fillna(0.0)
    return (pd.Series(port, index=df.index) - to * B.BPS / 1e4
            - np.maximum(B.GEAR - 1, 0) * B.RATE / 252)


def wf_frame_capped(B, df, shrink_d, step):
    """Expanding-window refit, CAPPED at every refit (champion pipeline). Causal: uses df[t' < t]."""
    start = pipeline(B, B.fit_relw(df[df.index < IS_END], shrink_d=shrink_d).values)
    frame = pd.DataFrame(np.tile(start.values, (len(df), 1)), index=df.index, columns=B.NAMES)
    dates = [d for d in pd.date_range(WF_FIRST, df.index[-1], freq=step)
             if len(df[df.index < d]) >= WF_MIN_ROWS]
    for t in dates:
        hist = df[df.index < t]
        rl = pipeline(B, B.fit_relw(hist, shrink_d=shrink_d).values)
        frame.loc[frame.index >= t] = rl.values
    return frame, len(dates)


def sr(r):
    r = np.asarray(r, float)
    return float(r.mean() / r.std(ddof=1) * np.sqrt(252))


def main():
    B = load_builder()
    df = build_df(B)
    idx = df.index
    om = np.asarray((idx >= OOS_START) & (idx <= OOS_END))
    champ = pd.read_csv(CHAMP_CSV, index_col=0).iloc[:, 0]
    champ.index = pd.to_datetime(champ.index)
    champ_v = champ.reindex(idx).values
    champ_oos = sr(champ_v[om])

    # identity control: static single IS<2017 fit + caps must reproduce the champion
    static_relw = pipeline(B, B.fit_relw(df[df.index < IS_END], shrink_d=0.70).values)
    static_frame = pd.DataFrame(np.tile(static_relw.values, (len(df), 1)),
                                index=idx, columns=B.NAMES)
    static_net = net_from_frame(B, df, static_frame)
    identity_maxabs = float(np.max(np.abs(static_net.values[om] - champ_v[om])))
    say = print
    say(f"[champ] OOS SR {champ_oos:.6f}  full {sr(champ_v):.6f}")
    say(f"[G-1 identity static-capped vs champ] maxabs {identity_maxabs:.3e}")
    if identity_maxabs > 1e-9:
        say("!! identity control FAILED -- machinery not reproducing the champion; abort")
        raise SystemExit(2)

    results = []
    for step in STEPS:
        for sh in SHRINKS:
            frame, n_refit = wf_frame_capped(B, df, sh, step)
            net = net_from_frame(B, df, frame)
            is_net = net[net.index < IS_END]
            results.append({
                "tag": f"WF-{step}-s{sh:.1f}",
                "step": step, "shrink": sh, "n_refit": n_refit,
                "oos_sr": sr(net.values[om]),
                "full_sr": sr(net.values),
                "is_sr": sr(is_net.values),
                "last_weights": {n: float(frame.iloc[-1][n]) for n in B.NAMES},
            })
            say(f"  {results[-1]['tag']:16s} refits={n_refit:3d} OOS {results[-1]['oos_sr']:.6f} "
                f"dOOS {results[-1]['oos_sr']-champ_oos:+.6f}  IS {results[-1]['is_sr']:.6f}")

    oos = np.array([r["oos_sr"] for r in results])
    iss = np.array([r["is_sr"] for r in results])
    def rank(a):
        return pd.Series(a).rank().values
    corr = float(np.corrcoef(rank(iss), rank(oos))[0, 1])
    results.sort(key=lambda z: -z["oos_sr"])
    best = results[0]
    say(f"\n[best] {best['tag']} OOS {best['oos_sr']:.6f} dOOS {best['oos_sr']-champ_oos:+.6f}")
    say(f"[IS->OOS rank corr] {corr:+.4f} over {len(results)} variants")
    say(f"[G1 bar] +0.150")

    out = {
        "status": "REPORT_ONLY_NOT_A_HUNT",
        "champ_oos_sr": champ_oos,
        "identity_maxabs": identity_maxabs,
        "best_tag": best["tag"],
        "best_oos_sr": best["oos_sr"],
        "best_dOOS": best["oos_sr"] - champ_oos,
        "g1_bar": 0.150,
        "clears_g1": (best["oos_sr"] - champ_oos) >= 0.150,
        "is_oos_rank_corr": corr,
        "n_variants": len(results),
        "results": results,
    }
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "wf_refit_probe.json"), "w") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
