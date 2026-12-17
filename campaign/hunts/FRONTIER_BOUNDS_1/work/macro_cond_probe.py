"""
FRONTIER_BOUNDS_1 / part 9 - exogenous MACRO regime conditioning (keyless FRED).
Tests whether a causal macro-stress conditioner (credit spread BAA10Y, financial
conditions NFCI/ANFCI, financial stress STLFSI4, recession flag USREC) improves the
faithful champion book out-of-sample and whether any edge survives ex-2020.
These are EXOGENOUS crisis-state axes, distinct from yield level and from the
panel-internal vol/correlation/dispersion/breadth signals already closed.
Faithful book (pinned weights, scale actual Wg_t, full |dW| turnover), theta
IS-selected, OOS evaluated AND decomposed ex-2020. Report-only.
"""
import sys, json, glob
import numpy as np, pandas as pd
sys.path.insert(0,"/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, apply_scale,
                               sr, cagr, mdd, CHAMP, IS_END, G2_TOL, G3_SLACK, G1)

ROOT="/home/david/software/data-analysis"
PANELD=f"{ROOT}/research/data/panel"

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

    # causal macro series: shift-1 (use yesterday's print to trade today)
    baa =load_fred("BAA10Y").reindex(idx,method="ffill").shift(1).values
    nfci=load_fred("NFCI").reindex(idx,method="ffill").shift(1).values
    anfci=load_fred("ANFCI").reindex(idx,method="ffill").shift(1).values
    stlf=load_fred("STLFSI4").reindex(idx,method="ffill").shift(1).values
    rec =load_fred("USREC").reindex(idx,method="ffill").shift(1).values
    # 21d change in credit spread (widening = deteriorating credit)
    dbaa=pd.Series(baa,index=idx).diff(21).values

    def zIS(x):
        v=np.where(np.isfinite(x),x,np.nan)
        mu=float(np.nanmean(v[ism])); sd=float(np.nanstd(v[ism]))
        z=(v-mu)/sd if sd>1e-12 else np.zeros_like(v)
        return np.where(np.isfinite(z),z,0.0)
    zb=zIS(baa); zn=zIS(nfci); za=zIS(anfci); zs=zIS(stlf); zd=zIS(dbaa)
    recf=np.where(np.isfinite(rec),rec,0.0)

    fams={
      "baa_high_off":    -np.clip(zb/2.0,-1,1),   # high credit spread -> de-risk
      "baa_high_on":      np.clip(zb/2.0,-1,1),
      "baa_widen_off":   -np.clip(zd/2.0,-1,1),   # credit widening -> de-risk
      "nfci_tight_off":  -np.clip(zn/2.0,-1,1),   # tight fin conditions -> de-risk
      "nfci_tight_on":    np.clip(zn/2.0,-1,1),
      "anfci_tight_off": -np.clip(za/2.0,-1,1),
      "stlfsi_high_off": -np.clip(zs/2.0,-1,1),   # high fin stress -> de-risk
      "recession_off":   -recf,                   # recession flag -> de-risk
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
    json.dump(out,open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/macro_cond_probe.json","w"),indent=2)
    print("wrote macro_cond_probe.json")

if __name__=="__main__":
    main()
