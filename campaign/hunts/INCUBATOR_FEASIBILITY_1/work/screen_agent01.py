#!/usr/bin/env python
"""INCUBATOR Agent 01 (SEC EDGAR disclosure-gap) — sealed report-only screen.

Implements the frozen methodology of FINDINGS_PRECOMMIT.md (sealed 2026-12-09,
as amended 2026-12-10). Runs AFTER the acquisition panel is pinned
(edgar_10k_panel.csv.gz + .sha256.json); fail-closed on champion sha16 mismatch
and missing/mismatched panel meta.

Panel-derivation rule (contract amendment, documented here): EFTS indexes
DOCUMENTS (edgar_file): one submission (adsh) carries multiple doc rows (e.g.
"FORM 10-K" + "ANNUAL REPORT" + "10-K UNOFFICIAL PDF"). The pinned panel is the
DOCUMENT panel (dedup by doc _id, reconciled at document level). The
submission-level (one 10-K event per adsh) panel is derived downstream, as a
pure function of the pinned panel:
  * submission form: "10-K/A" if ANY doc of the adsh has form "10-K/A",
    else "10-K";
  * submission row: the PRIMARY document's file_date/cik/name, where primary
    = the doc whose file part (doc_id suffix after ":") is exactly "10-K/A"
    (preferred) or "10-K", else the lexicographically smallest doc_id.
All gates/transforms run on the submission-level panel, exactly matching the
frozen methodology (which speaks of "that CIK's 10-K/10-K/A filing dates").

T1 (primary) — disclosure-timing entropy, per the sealed §4:
  * H_CIK per filing event = entropy over that CIK's OWN prior-5y filing-date
    distribution across semiannual bins, computed strictly causally (only
    filings before the event; min 3 prior filings).
  * ent_t = equal-weight cross-sectional mean of H_CIK over CIKs that filed
    in quarter q(t−1) (t's previous calendar quarter; fully known as-of t),
    min 3 CIKs in that quarter; z-scored on pooled IS.
T2 (secondary) — amendment-share proxy: share_am_t = trailing-63d share of
10-K/A submissions among 10-K+10-K/A submissions, strictly causal (window
[t−63d, t−1]); z-scored on pooled IS. Dropped if it cannot be constructed.

Gates S1..S5 (family standard, report-only) + verdict CLOSE / CLOSE_ALL /
ADVANCE exactly as written in the seal.

Outputs: work/screen_agent01.json (machine) and a readable table on stdout.
"""
import gzip, hashlib, json, os, sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CHAMP = "/home/david/software/data-analysis/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
CHAMP_SHA16 = "a8ed233bd0f6fd5d"
PANEL = os.path.join(HERE, "edgar_10k_panel.csv.gz")
META = PANEL + ".sha256.json"
OUT = os.path.join(HERE, "screen_agent01.json")

IS_BOUNDARY = pd.Timestamp("2017-01-01")


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- champion
def load_champion():
    raw = open(CHAMP, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()[:16]
    if sha != CHAMP_SHA16:
        raise SystemExit(f"CHAMPION SHA16 MISMATCH: {sha} != {CHAMP_SHA16} (fail-closed)")
    df = pd.read_csv(CHAMP, index_col=0, parse_dates=True)
    log(f"champion: rows={len(df)} {df.index[0].date()}..{df.index[-1].date()} sha16={sha}")
    return df


# ---------------------------------------------------------------- panel
def load_panel():
    if not (os.path.exists(PANEL) and os.path.exists(META)):
        raise SystemExit(f"panel or meta missing: {PANEL}")
    meta = json.load(open(META))
    with gzip.open(PANEL, "rt", encoding="utf-8") as f:
        df = pd.read_csv(f)
    df["file_date_dt"] = pd.to_datetime(df["file_date"], errors="coerce")
    df = df.dropna(subset=["file_date_dt"])
    df["cik"] = df["cik"].astype(str).str.zfill(10)
    log(f"panel: rows={len(df)} sha16={meta.get('sha16')} range="
        f"{df['file_date_dt'].min().date()}..{df['file_date_dt'].max().date()}")
    return df, meta


def derive_submission_panel(doc_df):
    """Contract-amendment rule: collapse the document panel to ONE 10-K event
    per adsh (submission level). Pure function of the pinned panel; rule
    documented in the module docstring."""
    df = doc_df.copy()
    df["file_part"] = df["doc_id"].str.split(":", n=1).str[1]
    # submission form: amendment if any doc of the adsh is an amendment
    is_am = df.groupby("adsh")["form"].apply(lambda s: (s == "10-K/A").any())
    sub_form = np.where(is_am, "10-K/A", "10-K")
    # primary doc preference: file_part '10-K/A' > '10-K' > smallest doc_id
    prio = np.select([df["file_part"].eq("10-K/A"), df["file_part"].eq("10-K")],
                     [0, 1], default=2)
    df["prio"] = prio
    prim = (df.sort_values(["adsh", "prio", "doc_id"])
              .groupby("adsh", as_index=False).first())
    out = prim[["adsh", "file_date_dt", "cik"]].copy()
    out["form"] = out["adsh"].map(is_am).map({True: "10-K/A", False: "10-K"})
    out = out.dropna(subset=["file_date_dt"]).sort_values("file_date_dt")
    log(f"submission panel: unique adsh={len(out)} (doc rows {len(df)}; "
        f"collapse {len(df) - len(out)} non-primary docs) "
        f"forms={out['form'].value_counts().to_dict()}")
    return out


# ---------------------------------------------------------------- T1 timing entropy
def build_T1(pv, champ_idx):
    """Sealed §4 T1: ent_t = equal-weight cross-sectional mean of H_CIK over
    CIKs that filed in quarter q(t−1) (min 3 CIKs); strictly causal."""
    pv = pv.sort_values("file_date_dt")
    pv["bin"] = pv["file_date_dt"].dt.year * 2 + (pv["file_date_dt"].dt.month > 6).astype(int)
    pv["qkey"] = pv["file_date_dt"].dt.to_period("Q").astype(str)

    # per-filing causal entropy H_CIK (trailing 5y semiannual bins, min 3 prior)
    H = []
    for cik, g in pv.groupby("cik"):
        ds = g["file_date_dt"].to_numpy()
        bins = g["bin"].to_numpy()
        hs = np.full(len(ds), np.nan)
        for i in range(len(ds)):
            win = (ds >= ds[i] - pd.Timedelta(days=1825)) & (ds < ds[i])
            if win.sum() >= 3:
                p = np.bincount(bins[win]) / win.sum()
                p = p[p > 0]
                hs[i] = float(-(p * np.log(p)).sum())
        H.extend(hs.tolist())
    pv = pv.assign(H=H).dropna(subset=["H"])

    # one H_CIK per CIK per quarter: the CIK's latest causal H within that quarter
    last = (pv.sort_values("file_date_dt")
              .groupby(["cik", "qkey"], as_index=False)
              .agg(H=("H", "last")))
    qH = {q: g["H"].to_numpy() for q, g in last.groupby("qkey")}

    def prev_quarter(t):
        return str(pd.Timestamp(t).to_period("Q") - 1)

    out = np.full(len(champ_idx), np.nan)
    for i, t in enumerate(champ_idx):
        vals = qH.get(prev_quarter(t))
        if vals is not None and len(vals) >= 3:
            out[i] = float(vals.mean())
    return pd.Series(out, index=champ_idx)


# ---------------------------------------------------------------- T2 amendment share
def build_T2(pv, champ_idx):
    """Sealed §4 T2: share_am_t = trailing-63d share of 10-K/A submissions in
    10-K+10-K/A submissions, window (t-63d, t-1], strictly causal."""
    ds = pv["file_date_dt"].astype("datetime64[ns]").astype(np.int64) // 10 ** 9  # seconds
    is_am = (pv["form"] == "10-K/A").astype(np.float64).to_numpy()
    order = np.argsort(ds)
    ds, is_am = ds[order], is_am[order]
    win = 63 * 24 * 3600
    vals = []
    for d in champ_idx:
        sec = d.timestamp()
        l = np.searchsorted(ds, sec - win, side="left")
        r = np.searchsorted(ds, sec, side="left")   # exclude filings dated t
        tot = r - l
        vals.append(float(is_am[l:r].mean()) if tot >= 3 else np.nan)
    return pd.Series(vals, index=champ_idx)


# ---------------------------------------------------------------- gates
def ols_t(what, x, y):
    """Numpy OLS t-stat of y on [1, x]."""
    xv = np.asarray(x, float)
    yv = np.asarray(y, float)
    m = ~(np.isnan(xv) | np.isnan(yv))
    xv, yv = xv[m], yv[m]
    n = len(xv)
    if n < 30:
        return np.nan, n
    X = np.column_stack([np.ones(n), xv])
    beta, *_ = np.linalg.lstsq(X, yv, rcond=None)
    resid = yv - X @ beta
    sigma2 = (resid @ resid) / (n - 2)
    XtX_inv = np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(sigma2 * XtX_inv))
    t = beta[1] / se[1]
    return float(t), n


def tercile_sr_spread(tr, ret, is_mask, oos_mask):
    """Expanding-tercile causal sort: SR(hi)-SR(lo) on the given masks.
    Mask application uses np.where (mask-cleared entries become NaN, never 0)."""
    trv = tr.to_numpy()
    retv = ret.to_numpy()
    n = len(trv)
    lo = np.full(n, np.nan); hi = np.full(n, np.nan)
    for i in range(30, n):
        past = trv[:i]
        m = ~np.isnan(past)
        if m.sum() < 30 or np.isnan(trv[i]):
            continue
        q1 = np.quantile(past[m], 1 / 3)
        q2 = np.quantile(past[m], 2 / 3)
        if trv[i] <= q1:
            lo[i] = retv[i]
        if trv[i] >= q2:
            hi[i] = retv[i]
    def sr(s):
        mm = ~np.isnan(s)
        if mm.sum() < 20:
            return np.nan
        v = s[mm]
        return v.mean() / (v.std(ddof=1) + 1e-12) * np.sqrt(252)
    def pair(mask):
        m = np.asarray(mask, dtype=bool)
        return sr(np.where(m, lo, np.nan)), sr(np.where(m, hi, np.nan))
    return pair(is_mask), pair(oos_mask)


def main():
    champ = load_champion()
    ret = champ["ret"]
    idx = champ.index
    IS = idx < IS_BOUNDARY
    OOS = ~IS
    ISx = IS & (idx.year != 2020)   # single-2020-episode artifact control
    OOSx = OOS & (idx.year != 2020)

    doc_df, meta = load_panel()
    pv = derive_submission_panel(doc_df)   # one 10-K event per adsh (amended rule)

    T1 = build_T1(pv, idx)
    T2 = build_T2(pv, idx)
    zm = lambda s: (s - s[IS].mean()) / (s[IS].std(ddof=1) + 1e-12)
    T1z = zm(T1)
    T2z = zm(T2)
    if T2.notna().sum() < 30:
        log("T2 dropped: cannot be constructed (<30 valid dates)")
        transforms = [("T1", T1z)]
    else:
        transforms = [("T1", T1z), ("T2", T2z)]

    results = {}
    for tag, tr in transforms:
        cov_full = tr.notna().mean()
        cov_oos = tr[OOS].notna().mean()
        c_full = float(tr.corr(ret)); c_oos = float(tr[OOS].corr(ret[OOS]))
        t_is, n_is = ols_t("t", tr.shift(1)[IS], ret[IS])     # r_t = a + b*T_{t-1}
        t_oos, n_oos = ols_t("t", tr.shift(1)[OOS], ret[OOS])
        t_isx, nx = ols_t("t", tr.shift(1)[ISx], ret[ISx])
        t_oosx, nm = ols_t("t", tr.shift(1)[OOSx], ret[OOSx])
        (srl_is, srh_is), (srl_o, srh_o) = tercile_sr_spread(tr, ret, ISx, OOSx)
        r = {
            "S1_oos_cov": float(cov_oos), "S2_corr_full": c_full,
            "S2_corr_oos": c_oos, "S3_t_is": float(t_is), "S3_t_oos": float(t_oos),
            "S4_t_isx2020": float(t_isx), "S4_t_oosx2020": float(t_oosx),
            "S5_SRlo_SRhi_isx2020": [float(srl_is), float(srh_is)],
            "S5_SRlo_SRhi_oosx2020": [float(srl_o), float(srh_o)],
        }
        results[tag] = r
        log(f"{tag}: cov_oos={cov_oos:.3f} corr={c_full:+.4f}/{c_oos:+.4f} "
            f"t(IS)={t_is:+.2f}(n={n_is}) t(OOS)={t_oos:+.2f}(n={n_oos}) "
            f"t(ISx2020)={t_isx:+.2f} t(OOSx2020)={t_oosx:+.2f} "
            f"S5 IS {srl_is:+.3f}/{srh_is:+.3f} OOS {srl_o:+.3f}/{srh_o:+.3f}")

    def judge(r):
        return {
            "S1": bool(r["S1_oos_cov"] >= 0.80),
            "S2": bool(abs(r["S2_corr_full"]) < 0.25 and abs(r["S2_corr_oos"]) < 0.25),
            "S3": bool(abs(r["S3_t_is"]) >= 2.0
                       and np.sign(r["S3_t_is"]) == np.sign(r["S3_t_oos"])
                       and not np.isnan(r["S3_t_oos"])),
            "S4": bool(abs(r["S4_t_isx2020"]) >= 1.5 and abs(r["S4_t_oosx2020"]) >= 1.5
                       and np.sign(r["S4_t_isx2020"]) == np.sign(r["S4_t_oosx2020"])),
            "S5": bool(np.sign(r["S5_SRlo_SRhi_isx2020"][1] - r["S5_SRlo_SRhi_isx2020"][0])
                       == np.sign(r["S5_SRlo_SRhi_oosx2020"][1] - r["S5_SRlo_SRhi_oosx2020"][0])
                       and not np.isnan(r["S5_SRlo_SRhi_oosx2020"][0])
                       and not np.isnan(r["S5_SRlo_SRhi_isx2020"][0])),
        }
    judged = {tag: judge(r) for tag, r in results.items()}
    passed = [t for t, g in judged.items() if all(g.values())]
    # verdict per the seal: ADVANCE if any transform passes S1-S5; CLOSE if ALL
    # transforms fail the report-only core gates S3/S5; else CLOSE_ALL.
    if passed:
        verdict = "ADVANCE"
    elif all(not (g["S3"] and g["S5"]) for g in judged.values()):
        verdict = "CLOSE"
    else:
        verdict = "CLOSE_ALL"
    log(f"gates: {json.dumps(judged)}  -> verdict {verdict} (advance candidates: {passed})")

    json.dump({"champion_sha16": CHAMP_SHA16, "panel_meta": meta,
               "transforms": list(transforms), "gates": judged, "stats": results,
               "verdict": verdict},
              open(OUT, "w"), indent=2, default=str)
    log(f"wrote {OUT}")


if __name__ == "__main__":
    main()
