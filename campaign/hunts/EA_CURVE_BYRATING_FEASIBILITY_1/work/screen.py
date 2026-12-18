"""Report-only orthogonality screen: EA curve BY RATING credit spread vs champion.

Distinct information in the by-rating cell = (all-ratings yield - AAA yield),
NOT the plain AAA slope already closed in DISCOVERY S9.4.
"""
import pandas as pd, numpy as np, sys

CHAMP = "/home/david/software/data-analysis/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"

def load(path, col="OBS_VALUE"):
    d = pd.read_csv(path, usecols=["TIME_PERIOD", col])
    d["TIME_PERIOD"] = pd.to_datetime(d["TIME_PERIOD"])
    d = d.dropna(subset=[col]).drop_duplicates("TIME_PERIOD").set_index("TIME_PERIOD")[col]
    d = d[~d.index.duplicated(keep="last")].sort_index()
    return d

def champ_monthly():
    c = pd.read_csv(CHAMP, index_col=0)
    c.index = pd.to_datetime(c.index)
    c = c["ret"].sort_index()
    m = (1.0 + c).resample("ME").prod() - 1.0
    return m

def corr_row(name, feat_m, champ_m):
    jj = pd.concat([feat_m.rename("f"), champ_m.rename("r")], axis=1).dropna()
    n = len(jj)
    if n < 12:
        print(f"{name:42s} n={n:4d}  (insufficient)")
        return
    contemp = jj["f"].corr(jj["r"])
    lead = jj["f"].shift(1).corr(jj["r"])  # signal -> next-month ret
    print(f"{name:42s} n={n:4d}  contemp={contemp:+.4f}  next-mo={lead:+.4f}")

def main():
    a10 = load("./ecb_YC_G_N_A_10Y_full.csv")
    c10 = load("./ecb_YC_G_N_C_10Y_full.csv")
    a2  = load("./ecb_YC_G_N_A_2Y_full.csv")
    c2  = load("./ecb_YC_G_N_C_2Y_full.csv")

    # Daily credit spreads (all-ratings minus AAA). Positive = lower-rated yields higher.
    s10_d = (c10 - a10).dropna()
    s2_d  = (c2  - a2 ).dropna()
    print(f"10Y spread daily: n={len(s10_d)} span {s10_d.index.min().date()}..{s10_d.index.max().date()}  mean={s10_d.mean():.4f} sd={s10_d.std():.4f}")
    print(f" 2Y spread daily: n={len(s2_d )} span {s2_d.index.min().date()}..{s2_d.index.max().date()}  mean={s2_d.mean():.4f} sd={s2_d.std():.4f}")

    # Monthly aggregation: month-end level + monthly change of the spread.
    s10_m = s10_d.resample("ME").last()
    s2_m  = s2_d.resample("ME").last()
    champ = champ_monthly()
    print(f"champion monthly: n={len(champ)} span {champ.index.min().date()}..{champ.index.max().date()}")

    corr_row("10Y credit-spread level", s10_m, champ)
    corr_row("10Y credit-spread 1m change", s10_m.diff(), champ)
    corr_row("10Y credit-spread 3m change", s10_m.diff(3), champ)
    corr_row("10Y credit-spread z60", (s10_m - s10_m.rolling(60).mean())/s10_m.rolling(60).std(), champ)
    corr_row(" 2Y credit-spread level", s2_m, champ)
    corr_row(" 2Y credit-spread 1m change", s2_m.diff(), champ)
    corr_row(" 2Y credit-spread 3m change", s2_m.diff(3), champ)
    corr_row("10Y-2Y spread SLOPE (AAA)", (a10.resample("ME").last()-a2.resample("ME").last()), champ)

    # Residual test: regress 10Y spread monthly change on plain AAA 10Y-2Y slope change
    # to see whether spread carries anything beyond the (already-closed) slope.
    slope_m = (a10.resample("ME").last() - a2.resample("ME").last())
    jj = pd.concat([s10_m.diff().rename("sp"), slope_m.diff().rename("sl")], axis=1).dropna()
    if len(jj) > 20:
        b = np.polyfit(jj["sl"].values, jj["sp"].values, 1)
        resid = jj["sp"].values - np.polyval(b, jj["sl"].values)
        resid_m = pd.Series(resid, index=jj.index)
        corr_row("10Y spread chg resid vs slope chg", resid_m, champ)

if __name__ == "__main__":
    main()
