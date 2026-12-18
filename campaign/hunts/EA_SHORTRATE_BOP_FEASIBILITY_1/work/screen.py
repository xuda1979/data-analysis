"""Report-only data-only orthogonality screen for the last two unprobed
DISCOVERY §9.3 ECB-portal cells: EA EURIBOR-3M (short rate) and EA goods
balance (balance of payments).

This is NOT a strategy measurement (#147/#148): no weight vector, no gate
statistic on a tradeable rule, no champion change. Same lawfulness class as
the DISCOVERY §9.4 EA-AAA-curve feasibility screen.

Inputs (write-once receipts, hashed in FINDINGS.md):
  work/ecb_euribor3m_monthly.csv  ECB FM/M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA
  work/ecb_bp6_goods_monthly.csv  ECB BP6_PUB/M.N.I8.W1.S1.S1.T.B.G._Z._Z._Z.EUR._T._X.N
  research/data/panel/DGS3MO.csv  US 3M short rate (FRED)
  campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv champion daily ret
"""
import warnings
import pandas as pd

warnings.filterwarnings("ignore")
HERE = "campaign/hunts/EA_SHORTRATE_BOP_FEASIBILITY_1/work"


def champ_monthly():
    ch = pd.read_csv("campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv")
    ch["date"] = pd.to_datetime(ch[ch.columns[0]], errors="coerce")
    ch = ch.dropna(subset=["date"]).set_index("date")["ret"]
    return (1 + ch).groupby(ch.index.to_period("M")).prod() - 1


def corr_row(name, feat, chm, k=0):
    j = pd.concat([feat.rename("x"), chm.rename("r")], axis=1, sort=True).dropna()
    if k:
        j = j.assign(r=j.r.shift(-k)).dropna()
    if len(j) < 10:
        print(f"{name}: insufficient overlap n={len(j)}")
        return
    print(f"{name}: corr {j.x.corr(j.r):+.4f}  n={len(j)}")


def main():
    print("== EA EURIBOR-3M (short rate) ==")
    ea = pd.read_csv(f"{HERE}/ecb_euribor3m_monthly.csv", low_memory=False)
    ea["per"] = pd.PeriodIndex(ea["TIME_PERIOD"], freq="M")
    ea = ea.set_index("per")["OBS_VALUE"].dropna().sort_index().rename("ea3m")
    print(f"span {ea.index.min()}..{ea.index.max()} n={len(ea)}")

    us = pd.read_csv("research/data/panel/DGS3MO.csv")
    us = us.rename(columns={us.columns[0]: "date", us.columns[1]: "us3m"})
    us["date"] = pd.to_datetime(us["date"], errors="coerce")
    us = us.set_index("date")["us3m"].dropna().sort_index()
    usm = us.groupby(us.index.to_period("M")).last()

    j = pd.concat([ea.rename("ea"), usm.rename("us")], axis=1).dropna()
    print(f"EA-vs-US 3M overlap n={len(j)} level corr {j.ea.corr(j.us):+.4f}")
    d = j.diff().dropna()
    print(f"EA-vs-US 3M monthly-change corr {d.ea.corr(d.us):+.4f}")

    chm = champ_monthly()
    for k in (1, 3, 6):
        corr_row(f"EA3M {k}m-change vs champ monthly ret", ea.diff(k), chm)

    import numpy as np
    ea1 = ea.diff().dropna()
    us1 = usm.diff().reindex(ea1.index)
    jj = pd.concat([ea1.rename("ea"), us1.rename("us")], axis=1).dropna()
    b = np.polyfit(jj.us.values, jj.ea.values, 1)
    res = jj.ea - (b[0] * jj.us + b[1])
    cc = pd.concat([res.rename("x"), chm.rename("r")], axis=1).dropna()
    print(f"resid(EA3M ~ US3M change) vs champ: {cc.x.corr(cc.r):+.4f}  "
          f"raw {pd.concat([jj.ea.rename('x'), chm.rename('r')],axis=1).dropna().pipe(lambda z: z.x.corr(z.r)):+.4f}  n={len(cc)}")

    print("\n== EA goods balance (BP6, BoP) ==")
    g = pd.read_csv(f"{HERE}/ecb_bp6_goods_monthly.csv", low_memory=False)
    g["per"] = pd.PeriodIndex(g["TIME_PERIOD"], freq="M")
    g = g.set_index("per")["OBS_VALUE"].dropna().sort_index().rename("goods")
    print(f"span {g.index.min()}..{g.index.max()} n={len(g)}")
    for name, f in {
        "goods yoy": g.diff(12),
        "goods 3m-change": g.diff(3),
        "goods z60": (g - g.rolling(60).mean()) / g.rolling(60).std(),
    }.items():
        corr_row(f"{name} vs champ (contemp)", f, chm)
        corr_row(f"{name} vs champ (next-month)", f, chm, k=1)


if __name__ == "__main__":
    main()
