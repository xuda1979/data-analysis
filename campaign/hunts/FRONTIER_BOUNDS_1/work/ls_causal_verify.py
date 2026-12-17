"""FRONTIER_BOUNDS_1 / part 4d - verify the two suspicious causal-LS numbers.
Report-only. (1) Is LS0.90 truly long-only (short 0.00)? (2) Is the overlay
'give -6.468pp' (a +6.5pp CAGR GAIN) real or a numerics artifact? (3) The
decisive fair test: does the sign-free REPLACEMENT edge survive when the book's
own vol is matched to the champion (the +0.3775 replacement runs at higher vol)?
Also (4) does the LS0.90 long-only tilt, pushed through the champion's own
nav-drift+cap pipeline, retain any OOS dSR (apples-to-apples with row 85)?
"""
import importlib.util, json, sys
import numpy as np, pandas as pd

ROOT = "/home/david/software/data-analysis"
BUILDER = f"{ROOT}/campaign/scripts/rawew13v2_build.py"
CHAMP_CSV = f"{ROOT}/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
OOS_START = pd.Timestamp("2017-01-02"); OOS_END = pd.Timestamp("2026-08-28"); IS_END = pd.Timestamp("2017-01-01")


def load_builder():
    spec = importlib.util.spec_from_file_location("rawew13v2_build", BUILDER)
    mod = importlib.util.module_from_spec(spec); sys.modules["rawew13v2_build"] = mod
    spec.loader.exec_module(mod); mod.ROOT = ROOT; return mod


def build_df(B):
    parts = {}
    for n in B.NAMES:
        s = B.load(B.PATHS[n])
        if n == "C5ngsum":
            s = s[s.index <= B.C5NGSUM_TRUNC]
        parts[n] = s.dropna()
    df = pd.DataFrame(parts).reindex(columns=list(B.NAMES))
    df = df[df.index >= "2008-03-31"]; df = df[df.index <= B.VINTAGE_END]
    return df


def sr(r):
    r = np.asarray(r, float); s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else np.nan


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.clip(r, -0.999, None)))) - 1.0)


def mdd(r):
    nav = np.cumprod(1 + np.asarray(r, float)); peak = np.maximum.accumulate(nav)
    return float((nav / peak - 1).min())


def av(r):
    return float(np.std(r, ddof=1) * np.sqrt(252))


def is_tangency(X_is, shrink_d):
    mu = X_is.mean(axis=0); Sig = np.cov(X_is, rowvar=False, ddof=1)
    dg = np.diag(np.diag(Sig)); Sig = (1 - shrink_d) * Sig + shrink_d * dg
    Sig = Sig + np.diag(np.where(np.diag(Sig) < 1e-12, 1e-12, 0.0))
    try:
        w = np.linalg.solve(Sig, mu)
    except np.linalg.LinAlgError:
        w = np.linalg.lstsq(Sig, mu, rcond=None)[0]
    n1 = np.abs(w).sum()
    return w / n1 if n1 > 1e-14 else np.zeros_like(w)


def net_from_relw(B, df, relw):
    relw = pd.Series(relw, index=B.NAMES).astype(float)
    nav = (1 + df.fillna(0)).cumprod().shift(1).fillna(1.0)
    d2 = nav.div(nav.mean(axis=1), axis=0).mul(relw, axis=1)
    d2 = d2.div(d2.sum(axis=1), axis=0) * len(B.NAMES)
    Wg = d2 * (B.GEAR / len(B.NAMES))
    port = (df.fillna(0).values * Wg.values).sum(axis=1)
    to = Wg.diff().abs().sum(axis=1).fillna(0.0)
    return pd.Series(port, index=df.index) - to * B.BPS / 1e4 - np.maximum(B.GEAR - 1, 0) * B.RATE / 252


def main():
    B = load_builder(); df = build_df(B); idx = df.index
    F = df.fillna(0.0).values; names = list(df.columns)
    om = np.asarray((idx >= OOS_START) & (idx <= OOS_END)); im = np.asarray(idx < IS_END)
    champ = pd.read_csv(CHAMP_CSV, index_col=0).iloc[:, 0]; champ.index = pd.to_datetime(champ.index)
    C = champ.reindex(idx).values
    co, cc, cm = sr(C[om]), cagr(C), mdd(C)
    print("champ OOS %.4f cagr %.4f mdd %.4f annvol %.4f" % (co, cc, cm, av(C)))

    w90 = is_tangency(F[im], 0.90)
    tilt = F @ w90
    print("\n[LS0.90] short_gross %.6f  min_w %.5f  nonzero_neg %d"
          % (np.abs(w90[w90 < 0]).sum(), w90.min(), int((w90 < -1e-9).sum())))
    print("  weights:", {n: round(float(x), 4) for n, x in zip(names, w90)})
    print("  tilt      OOS %.4f cagr %.4f mdd %.4f annvol %.4f" % (sr(tilt[om]), cagr(tilt), mdd(tilt), av(tilt)))
    # replacement vol-matched to champion
    tilt_vm = tilt * (av(C) / av(tilt))
    print("  tilt(vm)  OOS %.4f cagr %.4f mdd %.4f annvol %.4f  dSR %+.4f give %+.3fpp"
          % (sr(tilt_vm[om]), cagr(tilt_vm), mdd(tilt_vm), av(tilt_vm),
             sr(tilt_vm[om]) - co, (cc - cagr(tilt_vm)) * 100))
    # overlay lam grid sanity (check the give -6.468 claim)
    print("\n[overlay C+lam*tilt]")
    for lam in [0.10, 0.25, 0.5, 1.0]:
        b = C + lam * tilt
        print("  lam %.2f OOS %.4f dSR %+.4f cagr %.4f give %+.3fpp mdd %.4f annvol %.4f"
              % (lam, sr(b[om]), sr(b[om]) - co, cagr(b), (cc - cagr(b)) * 100, mdd(b), av(b)))

    # fair pipeline test: long-only inverse-variance (LS0.90) through champion nav-drift+caps
    print("\n[pipeline apples-to-apples] LS0.90 pushed through champion nav-drift+caps")
    relw = pd.Series(w90, index=names)
    print("  raw w90 sums %.4f  (already unit gross, may have tiny neg)" % relw.sum())
    # clip to long-only simplex for pipeline (it's ~long-only anyway)
    rl = relw.clip(lower=0.0);
    if rl.sum() <= 0:
        print("  -> degenerate after clip");
    else:
        rl = rl / rl.sum()
        rl = B.apply_brwt_cap(rl, cap=B.W_BRWT_CAP); rl = B.cap_block(rl, B.NG_BLOCK, B.W_NG_CAP)
        rl = rl / rl.sum()
        net = net_from_relw(B, df, rl.values)
        print("  pipeline OOS %.4f  dSR %+.4f  cagr %.4f  give %+.3fpp  mdd %.4f"
              % (sr(net.values[om]), sr(net.values[om]) - co, cagr(net.values), (cc - cagr(net.values)) * 100, mdd(net.values)))


if __name__ == "__main__":
    main()
