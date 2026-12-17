"""
FRONTIER_BOUNDS_1 / part 9b - additional keyless exogenous regime axes:
implied vol (VIXCLS), trade-weighted broad dollar (DTWEXBGS), TED spread (TEDRATE,
discontinued 2022-01-21 -> forward-filled constant after). Distinct hypotheses:
market-implied fear (NOT realized vol already tested), dollar strength / global
liquidity drain, interbank funding stress. Faithful book, theta IS-selected,
ex-2020 decomposition. Report-only.
"""
import sys, json
import numpy as np, pandas as pd
sys.path.insert(0,"/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, apply_scale,
                               sr, cagr, mdd, CHAMP, IS_END, G2_TOL, G3_SLACK, G1)

ROOT="/home/david/software/data-analysis"; PANELD=f"{ROOT}/research/data/panel"

def load_fred(name):
    df=pd.read_csv(f"{PANELD}/{name}.csv",parse_dates=["observation_date"])
    s=pd.Series(pd.to_numeric(df[name],errors="coerce").values,index=df["observation_date"])
    return s[~s.index.duplicated(keep="last")].sort_index()

def main():
    B=load_B()
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    relw=load_pinned_relw(B); df,Wg=base_book(B,relw)
    idx=df.index; C=champ.reindex(idx).values
    ism=np.asarray(idx<IS_END); oos=~ism
    c_oos=sr(C[oos]); c_full=cagr(C); c_mdd_is=mdd(C[ism]); c_mdd_oos=mdd(C[oos])
    yr=np.asarray(idx.year)

    vix =load_fred("VIXCLS").reindex(idx,method="ffill").shift(1).values
    dxy =load_fred("DTWEXBGS").reindex(idx,method="ffill").shift(1).values
    ted =load_fred("TEDRATE").reindex(idx,method="ffill").shift(1).values
    dvix=pd.Series(vix,index=idx).diff(5).values
    ddxy=pd.Series(dxy,index=idx).diff(21).values

    def zIS(x):
        v=np.where(np.isfinite(x),x,np.nan)
        mu=float(np.nanmean(v[ism])); sd=float(np.nanstd(v[ism]))
        z=(v-mu)/sd if sd>1e-12 else np.zeros_like(v)
        return np.where(np.isfinite(z),z,0.0)
    zv=zIS(vix); zx=zIS(dxy); zt=zIS(ted); zdv=zIS(dvix); zdx=zIS(ddxy)

    fams={
      "vix_high_off":    -np.clip(zv/2.0,-1,1),   # high implied vol -> de-risk
      "vix_high_on":      np.clip(zv/2.0,-1,1),
      "vix_spike_off":   -np.clip(zdv/2.0,-1,1),  # 5d VIX jump -> de-risk
      "dollar_strong_off":-np.clip(zx/2.0,-1,1),  # strong dollar -> de-risk
      "dollar_rally_off":-np.clip(zdx/2.0,-1,1),  # 21d dollar rally -> de-risk
      "ted_high_off":    -np.clip(zt/2.0,-1,1),   # funding stress -> de-risk
    }
    thetas=np.round(np.linspace(0,1,21),3)
    def evaluate(sig):
        best=None
        for th in thetas:
            net,_,_=apply_scale(B,df,Wg,1.0+th*sig); nv=net.reindex(idx).values
            give_is=cagr(C[ism])-cagr(nv[ism]); m_is=mdd(nv[ism])
            ok=(give_is<=G2_TOL+1e-15 and abs(m_is)<=abs(c_mdd_is)+G3_SLACK+1e-15)
            v=(ok,sr(nv[ism]))
            if best is None or v>best[0]: best=(v,th)
        th=best[1]; net,_,_=apply_scale(B,df,Wg,1.0+th*sig); nv=net.reindex(idx).values
        ex20=oos&(yr!=2020); y20=oos&(yr==2020)
        return dict(theta=th,oos_dsr=sr(nv[oos])-c_oos,give=c_full-cagr(nv),
                    oos_mdd=mdd(nv[oos]),ex20_dsr=sr(nv[ex20])-sr(C[ex20]),
                    y2020_dsr=sr(nv[y20])-sr(C[y20]))

    print("champ OOS SR %.4f  OOS MDD %.4f  (G1 +0.150)\n"%(c_oos,c_mdd_oos))
    out={}
    for name,sig in fams.items():
        r=evaluate(sig); out[name]=r
        g123=(r["oos_dsr"]>=G1 and r["give"]<=G2_TOL+1e-15
              and abs(r["oos_mdd"])<=abs(c_mdd_oos)+G3_SLACK+1e-15)
        print("%-18s th=%.2f  OOS dSR %+.4f  give %.3fpp  MDD %.4f  ex2020 %+.4f  2020 %+.4f  G123=%s"
              %(name,r["theta"],r["oos_dsr"],r["give"]*100,r["oos_mdd"],
                r["ex20_dsr"],r["y2020_dsr"],g123))
    robust={k:v for k,v in out.items()
            if v["oos_dsr"]>=G1 and v["give"]<=G2_TOL and v["ex20_dsr"]>=G1}
    print("\nROBUST (G1 & G2 & ex-2020>=G1):", list(robust) or "NONE")
    json.dump(out,open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/macro_cond_probe2.json","w"),indent=2)
    print("wrote macro_cond_probe2.json")

if __name__=="__main__":
    main()
