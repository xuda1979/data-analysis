#!/usr/bin/env python3
"""PORT_LA_TEU_FEASIBILITY_1 / screen — REPORT_ONLY_NOT_A_HUNT.

Data-only feasibility/orthogonality screen for the newly-acquired keyless Port of
Los Angeles monthly container-throughput (TEU) axis.

WHY THIS AXIS. The champion is an energy/carry futures book (crude/products/gas).
Physical container throughput at the busiest US port is a REAL-ECONOMY
global-trade/consumption activity measure — not a macro survey index (GPR/EPU),
not a curve (ECB), not an inventory level (EIA petroleum), not futures
positioning (CFTC COT), not weather (NOAA HDD/CDD). Mechanically distinct from
every closed axis. Binding question: does imported/exported goods volume — a
demand driver for the product/crude complex the champion trades — carry
information the champion does NOT already encode, PERSISTENTLY (not a single-2020
shipping-collapse/reopening artifact)?

CAUSAL ALIGNMENT. The acquisition script
(tools/quant/data/port_la_teu/port_la_teu_dl.py) already stamps every monthly
observation with a conservative availability date (month-end + 1 month + 14 days
~ the 15th of the following month). Therefore this screen does NOT add another
shift: it just ffills the already-availability-dated panel onto the champion
daily calendar. Monthly values ffilled onto daily returns => per-day stats.

This script measures ONLY data statistics against the committed champion net
series. It builds NO strategy weight vector, applies NO cost model to a new
sleeve, computes NO promotion gate on a tradeable rule, writes NO DEAD row, and
creates NO seal (law #147/#148). Status REPORT_ONLY_NOT_A_HUNT.

PRE-DECLARED DECISION RULE (fixed before any output is seen)
-----------------------------------------------------------
PRIMARY (chosen a priori on mechanism — real-economy goods flow into/out of the
US, the demand side of the crude/product complex the champion trades):
  TEU_TOTAL           — total port throughput (broadest activity gauge)
  TEU_LOADED_IMPORTS  — loaded inbound goods (consumer/industrial demand)
  TEU_LOADED_EXPORTS  — loaded outbound goods (export/global-demand)
Other series (TEU_EMPTY_IMPORTS, TEU_EMPTY_EXPORTS, TEU_TOTAL_IMPORTS,
TEU_TOTAL_EXPORTS) are ROBUSTNESS ONLY and cannot promote.

An axis SURVIVES (justifying a sealed hunt) iff ALL of:
  S1 coverage : OOS overlap >= 0.80 of OOS trading days (non-NaN after align)
  S2 orthogonal: |corr(transform_t, champ_ret_t)| < 0.25 in BOTH full and OOS
  S3 persistent: lagged regression champ_ret_t ~ a + b*transform_{t-1} has
                 |t(b)| >= 2.0 with the SAME SIGN in IS and in OOS
  S4 not-2020  : that lagged sign holds in IS-ex-2020 AND OOS-ex-2020, each
                 |t| >= 1.5
  S5 monotone  : causal-tercile regime separation  SR(champ|axis HIGH) -
                 SR(champ|axis LOW) has the same sign in IS-ex-2020 and
                 OOS-ex-2020 (expanding-window tercile thresholds, shifted 1)
Both transforms screened: 'lvl' and 'd1'. Survive on >=1 transform.

Metrics follow sealed conventions: SR=mean/std(ddof=1)*sqrt(252);
IS<2017-01-01, OOS>=2017-01-02; champ net is the committed CSV.

Run: .venv/bin/python campaign/hunts/PORT_LA_TEU_FEASIBILITY_1/work/screen.py
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHAMP = ROOT / "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL = ROOT / "tools/quant/data/port_la_teu/panel.csv"
OOS_START = pd.Timestamp("2017-01-02")
IS_END = pd.Timestamp("2017-01-01")

# Panel dates already availability-dated (month-end + ~1.5 months) at build
# time. Do NOT shift again here; ffill only.

PRIMARY = ["TEU_TOTAL", "TEU_LOADED_IMPORTS", "TEU_LOADED_EXPORTS"]
SECONDARY = ["TEU_EMPTY_IMPORTS", "TEU_EMPTY_EXPORTS",
             "TEU_TOTAL_IMPORTS", "TEU_TOTAL_EXPORTS"]

S2_CORR_MAX = 0.25
S3_T_MIN = 2.0
S4_T_MIN = 1.5
S1_COVER_MIN = 0.80


def sr(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    s = r.std(ddof=1)
    return float(r.mean() / s * np.sqrt(252)) if s > 1e-14 else float("nan")


def load_champ():
    df = pd.read_csv(CHAMP, index_col=0)
    df.index = pd.to_datetime(df.index)
    s = df["ret"] if "ret" in df else df.iloc[:, 0]
    return s.astype(float).sort_index()


def load_panel(fp):
    d = pd.read_csv(fp)
    d["date"] = pd.to_datetime(d["date"])
    piv = d.pivot(index="date", columns="series", values="value")
    return piv.sort_index()


def aligned(col, idx):
    """Causal daily alignment (panel already availability-dated)."""
    s = col.dropna().sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s.reindex(idx, method="ffill")


def ols_t(y, x):
    m = np.isfinite(y) & np.isfinite(x)
    y = y[m]; x = x[m]
    n = int(m.sum())
    if n < 30 or np.std(x) < 1e-14:
        return dict(b=float("nan"), se=float("nan"), t=float("nan"),
                    n=n, r2=float("nan"), sign=0)
    X = np.column_stack([np.ones(n), x])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = n - 2
    s2 = resid @ resid / dof
    cov = s2 * np.linalg.inv(X.T @ X)
    se_b = float(np.sqrt(cov[1, 1]))
    t = float(beta[1] / se_b) if se_b > 1e-14 else float("nan")
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = float(1.0 - (resid @ resid) / ss_tot) if ss_tot > 0 else float("nan")
    return dict(b=float(beta[1]), se=se_b, t=t, n=n, r2=r2,
                sign=int(np.sign(beta[1])) if np.isfinite(beta[1]) else 0)


def causal_tercile_sep(champ, axis, idx, mask):
    a = pd.Series(axis, index=idx)
    lo = a.expanding(min_periods=252).quantile(1 / 3).shift(1).values
    hi = a.expanding(min_periods=252).quantile(2 / 3).shift(1).values
    fin = np.isfinite(a.values)
    lab_hi = (a.values > hi) & np.isfinite(hi) & fin & mask
    lab_lo = (a.values < lo) & np.isfinite(lo) & fin & mask
    if lab_hi.sum() < 30 or lab_lo.sum() < 30:
        return dict(sr_hi=float("nan"), sr_lo=float("nan"), sep=float("nan"),
                    n_hi=int(lab_hi.sum()), n_lo=int(lab_lo.sum()))
    s_hi = sr(champ[lab_hi]); s_lo = sr(champ[lab_lo])
    return dict(sr_hi=s_hi, sr_lo=s_lo, sep=float(s_hi - s_lo),
                n_hi=int(lab_hi.sum()), n_lo=int(lab_lo.sum()))


def evaluate_axis(name, raw, champ, out):
    idx = champ.index
    CH = champ.values.astype(float)
    IS = idx < IS_END
    OOS = idx >= OOS_START
    y2020 = (idx >= pd.Timestamp("2020-01-01")) & (idx < pd.Timestamp("2021-01-01"))
    IS_x20 = IS & ~y2020
    OOS_x20 = OOS & ~y2020

    transforms = {
        "lvl": raw.values.astype(float),
        "d1": np.r_[np.nan, np.diff(raw.values.astype(float))],
    }
    axis_res = {"source": name, "overlap_days": int(raw.notna().sum()),
                "first_date": str(raw.dropna().index.min().date())
                if raw.notna().any() else None,
                "last_date": str(raw.dropna().index.max().date())
                if raw.notna().any() else None,
                "oos_cover_frac": float(np.isfinite(raw.values[OOS]).mean())}

    for tname, x in transforms.items():
        m = np.isfinite(x)
        if m.sum() < 100:
            continue

        def cc(mask):
            mm = mask & m
            if mm.sum() < 30:
                return float("nan")
            return float(np.corrcoef(x[mm], CH[mm])[0, 1])
        corr_full = cc(np.ones(len(idx), bool))
        corr_is = cc(IS)
        corr_oos = cc(OOS)

        xlag = np.r_[np.nan, x[:-1]]
        reg_full = ols_t(CH, xlag)
        reg_is = ols_t(CH[IS], xlag[IS])
        reg_oos = ols_t(CH[OOS], xlag[OOS])
        reg_is_x20 = ols_t(CH[IS_x20], xlag[IS_x20])
        reg_oos_x20 = ols_t(CH[OOS_x20], xlag[OOS_x20])

        sep_is_x20 = causal_tercile_sep(CH, x, idx, IS_x20)
        sep_oos_x20 = causal_tercile_sep(CH, x, idx, OOS_x20)

        s1 = axis_res["oos_cover_frac"] >= S1_COVER_MIN
        s2 = (np.isfinite(corr_full) and np.isfinite(corr_oos)
              and abs(corr_full) < S2_CORR_MAX and abs(corr_oos) < S2_CORR_MAX)
        s3 = (np.isfinite(reg_is["t"]) and np.isfinite(reg_oos["t"])
              and abs(reg_is["t"]) >= S3_T_MIN and abs(reg_oos["t"]) >= S3_T_MIN
              and reg_is["sign"] != 0 and reg_is["sign"] == reg_oos["sign"])
        s4 = (s3 and np.isfinite(reg_is_x20["t"]) and np.isfinite(reg_oos_x20["t"])
              and abs(reg_is_x20["t"]) >= S4_T_MIN
              and abs(reg_oos_x20["t"]) >= S4_T_MIN
              and reg_is_x20["sign"] != 0
              and reg_is_x20["sign"] == reg_oos_x20["sign"]
              and reg_is_x20["sign"] == reg_is["sign"])
        s5 = (np.isfinite(sep_is_x20["sep"]) and np.isfinite(sep_oos_x20["sep"])
              and np.sign(sep_is_x20["sep"]) == np.sign(sep_oos_x20["sep"])
              and sep_is_x20["sep"] != 0)

        survive = bool(s1 and s2 and s3 and s4 and s5)
        axis_res[tname] = {
            "corr_full": corr_full, "corr_is": corr_is, "corr_oos": corr_oos,
            "reg_full": reg_full, "reg_is": reg_is, "reg_oos": reg_oos,
            "reg_is_x20": reg_is_x20, "reg_oos_x20": reg_oos_x20,
            "sep_is_x20": sep_is_x20, "sep_oos_x20": sep_oos_x20,
            "S1": s1, "S2": s2, "S3": s3, "S4": s4, "S5": s5,
            "survive": survive,
        }
    out["axes"][name] = axis_res
    return axis_res


def main():
    champ = load_champ()
    idx = champ.index
    CH = champ.values.astype(float)
    IS = idx < IS_END
    OOS = idx >= OOS_START

    panel = load_panel(PANEL)

    out = {"report_only": True,
           "release_lag_note": "panel already availability-dated (month-end+~1.5mo); ffill only",
           "champion": {"sr": sr(CH), "is_sr": sr(CH[IS]), "oos_sr": sr(CH[OOS]),
                        "rows": int(len(idx)), "start": str(idx[0].date()),
                        "end": str(idx[-1].date())},
           "thresholds": {"S1_cover": S1_COVER_MIN, "S2_corr": S2_CORR_MAX,
                          "S3_t": S3_T_MIN, "S4_t": S4_T_MIN},
           "primary": PRIMARY, "secondary": SECONDARY, "axes": {}}

    print(f"champion: full SR {sr(CH):.6f}  IS {sr(CH[IS]):.4f}  "
          f"OOS {sr(CH[OOS]):.4f}  rows {len(idx)}  {idx[0].date()}..{idx[-1].date()}")
    print("alignment: panel availability-dated at build; ffill only")

    for name in PRIMARY:
        if name not in panel.columns:
            print(f"  MISSING primary {name}")
            continue
        raw = aligned(panel[name], idx)
        ar = evaluate_axis(name, raw, champ, out)
        _print_axis(name, "PRIMARY", ar, out)

    for name in SECONDARY:
        if name in panel.columns:
            raw = aligned(panel[name], idx)
            ar = evaluate_axis(name, raw, champ, out)
            _print_axis(name, "secondary(robustness only)", ar, out)

    # negative control: shuffle TEU_TOTAL lvl (must fail S3)
    rng = np.random.default_rng(20261204)
    base = aligned(panel[PRIMARY[0]], idx)
    v = base.values.astype(float)
    v = v[np.isfinite(v)]
    shuf = pd.Series(rng.permutation(v), index=idx)
    x = shuf.values.astype(float)
    xlag = np.r_[np.nan, x[:-1]]
    reg_is = ols_t(CH[IS], xlag[IS]); reg_oos = ols_t(CH[OOS], xlag[OOS])
    ctl = {"source": "TEU_TOTAL_lvl_shuffled", "reg_is_t": reg_is["t"],
           "reg_oos_t": reg_oos["t"],
           "passes_S3": bool(np.isfinite(reg_is["t"]) and np.isfinite(reg_oos["t"])
                             and abs(reg_is["t"]) >= S3_T_MIN
                             and abs(reg_oos["t"]) >= S3_T_MIN
                             and reg_is["sign"] == reg_oos["sign"])}
    out["negative_control"] = ctl

    # cross-series orthogonality among primaries
    corrs = {}
    arrs = {n: aligned(panel[n], idx).values.astype(float) for n in PRIMARY}
    for i in range(len(PRIMARY)):
        for j in range(i + 1, len(PRIMARY)):
            a1, a2 = arrs[PRIMARY[i]], arrs[PRIMARY[j]]
            m = np.isfinite(a1) & np.isfinite(a2)
            corrs[f"{PRIMARY[i]}|{PRIMARY[j]}"] = float(np.corrcoef(a1[m], a2[m])[0, 1])
    out["primary_axis_corr"] = corrs

    survivors = {}
    for nm in PRIMARY:
        ar = out["axes"].get(nm, {})
        survivors[nm] = [t for t in ("lvl", "d1") if t in ar and ar[t]["survive"]]
    out["survivors"] = survivors
    out["verdict"] = ("SURVIVE: " + json.dumps(survivors)) if any(survivors.values()) \
        else "CLOSE_ALL: no primary axis passes all of S1..S5"

    print("\n== NEGATIVE CONTROL (shuffled TEU_TOTAL lvl) ==")
    print(f"  lagged t  IS {ctl['reg_is_t']:+.2f}  OOS {ctl['reg_oos_t']:+.2f}  "
          f"passes_S3={ctl['passes_S3']}  (must be False)")
    print("\n== cross-axis orthogonality (primaries) ==")
    for k, v_ in corrs.items():
        print(f"  corr {k} lvl {v_:+.3f}")
    print(f"\n== VERDICT == {out['verdict']}")

    outpath = Path(__file__).with_suffix(".json")
    outpath.write_text(json.dumps(out, indent=1, default=float))
    print(f"\nwrote {outpath}")


def _print_axis(name, role, ar, out):
    print(f"\n== AXIS {name} [{role}] overlap {ar['overlap_days']}d "
          f"first {ar['first_date']} last {ar['last_date']} "
          f"OOScover {ar['oos_cover_frac']:.3f} ==")
    for t in ("lvl", "d1"):
        if t not in ar:
            continue
        r = ar[t]
        print(f"  [{t}] corr full {r['corr_full']:+.3f} IS {r['corr_is']:+.3f} "
              f"OOS {r['corr_oos']:+.3f}")
        print(f"       lagged reg t: IS {r['reg_is']['t']:+.2f} (b {r['reg_is']['b']:+.4g}, "
              f"R2 {r['reg_is']['r2']:.4f})  OOS {r['reg_oos']['t']:+.2f} "
              f"(b {r['reg_oos']['b']:+.4g}, R2 {r['reg_oos']['r2']:.4f})")
        print(f"       ex2020 t: IS {r['reg_is_x20']['t']:+.2f}  "
              f"OOS {r['reg_oos_x20']['t']:+.2f}")
        print(f"       tercile sep(ex2020): IS {r['sep_is_x20']['sep']:+.3f} "
              f"(hi {r['sep_is_x20']['sr_hi']:.2f} lo {r['sep_is_x20']['sr_lo']:.2f})  "
              f"OOS {r['sep_oos_x20']['sep']:+.3f} "
              f"(hi {r['sep_oos_x20']['sr_hi']:.2f} lo {r['sep_oos_x20']['sr_lo']:.2f})")
        print(f"       S1={r['S1']} S2={r['S2']} S3={r['S3']} S4={r['S4']} "
              f"S5={r['S5']}  ->  survive={r['survive']}")


if __name__ == "__main__":
    main()
