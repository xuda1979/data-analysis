#!/usr/bin/env python3
"""GPR_EPU_FEASIBILITY_1 / stress_epu — REPORT_ONLY_NOT_A_HUNT.

Stress the one surviving screen axis (EPU_DAILY first-difference) BEFORE any
seal, so a sealed cycle is spent only if the effect is genuine AND not merely
an unmodelled risk proxy the champion already encodes.

Probes (all data-only; no weight vector, no costed sleeve, no gate):
  1. Winsorisation: re-fit the lagged regression clipping dEPU at 1/99 pct.
  2. Alternative lags t-1..t-5: signal must be strongest near t-1 and decay,
     not flip sign erratically (behaviour check).
  3. OOS sub-windows (2017-2019, 2020-2022, 2023-2026) ex-2020 & incl-2020:
     require consistent sign in at least two non-2020 windows.
  4. Downside/vol decomposition of champion return: regress champion return on
     realised-vol, downside indicator, and dEPU; does dEPU still carry a
     residual t>=1.5 after controlling for a causal (t-1) realised-vol term?
     If dEPU's t collapses, the axis is just a vol proxy.
  5. EPU effective-spread of the champion's own daily vol: corr(dEPU_{t-1},|r_t|)
     and corr(dEPU_{t-1}, r_t^2) — the mechanical reason a dEPU->r link exists.

Run: .venv/bin/python campaign/hunts/GPR_EPU_FEASIBILITY_1/work/stress_epu.py
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHAMP = ROOT / "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
EPU = ROOT / "tools/quant/data/gpr_epu/epu_panel.csv"
OOS_START = pd.Timestamp("2017-01-02")
IS_END = pd.Timestamp("2017-01-01")


def sr(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else float("nan")


def ols_t(y, x, extra=None):
    """OLS y ~ a + b x (+ extra columns). Return b,se,t of x, n, r2."""
    cols = [np.ones(len(y)), x] + ([e for e in extra] if extra else [])
    X = np.column_stack(cols)
    m = np.isfinite(y) & np.isfinite(X).all(axis=1)
    y = y[m]; X = X[m]; n = int(m.sum())
    if n < 30:
        return dict(b=float("nan"), se=float("nan"), t=float("nan"), n=n,
                    r2=float("nan"), sign=0)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = n - X.shape[1]
    s2 = resid @ resid / dof
    cov = s2 * np.linalg.pinv(X.T @ X)
    se = float(np.sqrt(cov[1, 1]))
    t = float(beta[1] / se) if se > 1e-14 else float("nan")
    ss = float(((y - y.mean()) ** 2).sum())
    r2 = float(1 - (resid @ resid) / ss) if ss > 0 else float("nan")
    return dict(b=float(beta[1]), se=se, t=t, n=n, r2=r2,
                sign=int(np.sign(beta[1])) if np.isfinite(beta[1]) else 0)


def load():
    df = pd.read_csv(CHAMP, index_col=0)
    df.index = pd.to_datetime(df.index)
    champ = (df["ret"] if "ret" in df else df.iloc[:, 0]).astype(float).sort_index()
    e = pd.read_csv(EPU).pivot(index="date", columns="series", values="value")
    e.index = pd.to_datetime(e.index)
    s = e["EPU_DAILY"].sort_index()
    s = s[~s.index.duplicated(keep="last")].reindex(champ.index, method="ffill").ffill().bfill()
    return champ, s


def main():
    champ, epu = load()
    idx = champ.index
    CH = champ.values.astype(float)
    E = epu.values.astype(float)
    dE = np.r_[np.nan, np.diff(E)]
    IS = idx < IS_END
    OOS = idx >= OOS_START
    y2020 = (idx >= pd.Timestamp("2020-01-01")) & (idx < pd.Timestamp("2021-01-01"))
    out = {"report_only": True}

    def report(tag, reg_is, reg_oos, reg_isx, reg_oosx):
        print(f"  {tag:20s} IS t {reg_is['t']:+6.2f}  OOS t {reg_oos['t']:+6.2f}  "
              f"ISx20 {reg_isx['t']:+6.2f}  OOSx20 {reg_oosx['t']:+6.2f}")
        return dict(is_t=reg_is["t"], oos_t=reg_oos["t"],
                    isx20_t=reg_isx["t"], oosx20_t=reg_oosx["t"],
                    is_b=reg_is["b"], oos_b=reg_oos["b"])

    # ---- 1. winsorised dEPU (clip 1/99) ----
    print("== 1. winsorisation ==")
    lo, hi = np.nanpercentile(dE, [1, 99])
    dE_w = np.clip(dE, lo, hi)
    xl = lambda x: np.r_[np.nan, x[:-1]]
    out["winsor"] = report("dEPU_w 1/99",
                           ols_t(CH[IS], xl(dE_w)[IS]), ols_t(CH[OOS], xl(dE_w)[OOS]),
                           ols_t(CH[IS & ~y2020], xl(dE_w)[IS & ~y2020]),
                           ols_t(CH[OOS & ~y2020], xl(dE_w)[OOS & ~y2020]))

    # ---- 2. lags 1..5 ----
    print("== 2. lag profile (full-window t, raw dEPU) ==")
    lags = {}
    for L in range(1, 6):
        xlag = np.r_[np.full(L, np.nan), dE[:-L]]
        ri = ols_t(CH[IS], xlag[IS]); ro = ols_t(CH[OOS], xlag[OOS])
        lags[f"lag{L}"] = {"is_t": ri["t"], "oos_t": ro["t"]}
        print(f"  lag{L}: IS t {ri['t']:+6.2f}  OOS t {ro['t']:+6.2f}")
    out["lag_profile"] = lags

    # ---- 3. OOS sub-windows (incl and ex 2020) ----
    print("== 3. OOS sub-windows (lag1) ==")
    wins = {}
    for lab, a, b, ex20 in [("2017_2019", "2017-01-01", "2020-01-01", False),
                            ("2020_2022_incl", "2020-01-01", "2023-01-01", False),
                            ("2020_only", "2020-01-01", "2021-01-01", False),
                            ("2020_2022_ex20", "2020-01-01", "2023-01-01", True),
                            ("2023_2026", "2023-01-01", "2026-12-31", False)]:
        m = (idx >= pd.Timestamp(a)) & (idx < pd.Timestamp(b))
        if ex20:
            m = m & ~y2020
        r = ols_t(CH[m], xl(dE)[m])
        wins[lab] = {"t": r["t"], "b": r["b"], "n": r["n"]}
        print(f"  {lab:15s} n {r['n']:4d}  t {r['t']:+6.2f}  b {r['b']:+.4g}")
    out["sub_windows"] = wins

    # ---- 4. vol-controlled regression: does dEPU survive a causal vol term? ----
    print("== 4. control for causal (t-1) realised vol ==")
    ret = pd.Series(CH, index=idx)
    rv = ret.rolling(20).std().shift(1).values  # vol through t-1 (causal)
    absr_l = np.abs(np.r_[np.nan, CH[:-1]])     # |r_{t-1}|
    for ctl_name, ctl in [("rv20_t-1", rv), ("|r_t-1|", absr_l)]:
        ri = ols_t(CH[IS], xl(dE)[IS], [ctl[IS]])
        ro = ols_t(CH[OOS], xl(dE)[OOS], [ctl[OOS]])
        print(f"  +{ctl_name:10s} dEPU t: IS {ri['t']:+6.2f}  OOS {ro['t']:+6.2f}")
        out[f"ctrl_{ctl_name}"] = {"is_t": ri["t"], "oos_t": ro["t"],
                                   "is_b": ri["b"], "oos_b": ro["b"]}

    # ---- 5. mechanical link: dEPU_{t-1} vs |r_t| and r_t^2 ----
    print("== 5. EPU as a vol-shock proxy ==")
    for lab, yv in [("|r_t|", np.abs(CH)), ("r_t^2", CH**2)]:
        ri = ols_t(yv[IS], xl(dE)[IS]); ro = ols_t(yv[OOS], xl(dE)[OOS])
        out[f"link_{lab}"] = {"is_t": ri["t"], "oos_t": ro["t"]}
        print(f"  dEPU_{{t-1}} -> {lab:6s}: IS t {ri['t']:+6.2f}  OOS t {ro['t']:+6.2f}")

    outpath = Path(__file__).with_suffix(".json")
    outpath.write_text(json.dumps(out, indent=1, default=float))
    print(f"\nwrote {outpath}")


if __name__ == "__main__":
    main()
