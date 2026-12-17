"""
FRONTIER_BOUNDS_1 / part 8 - causal CROSS-SECTIONAL regime conditioning (last cheap
discriminator): panel average pairwise correlation, cross-sectional dispersion, and
breadth — genuinely different hypotheses from vol-level (they detect CORRELATED /
DISPERSED regimes, not volatility magnitude). Faithful book (pinned weights, scale
actual Wg_t, full |dW| turnover), theta IS-selected, OOS evaluated AND decomposed
ex-2020. Report-only.
"""
import sys, json, glob
import numpy as np, pandas as pd
sys.path.insert(0,"/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, apply_scale,
                               load_etf, sr, cagr, mdd, PANEL, CHAMP, IS_END,
                               G2_TOL, G3_SLACK, G1)

ROOT="/home/david/software/data-analysis"

def main():
    B=load_B()
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    relw=load_pinned_relw(B); df,Wg=base_book(B,relw)
    idx=df.index; C=champ.reindex(idx).values
    ism=np.asarray(idx<IS_END); oos=~ism
    c_oos=sr(C[oos]); c_full=cagr(C); c_mdd_is=mdd(C[ism]); c_mdd_oos=mdd(C[oos])
    yr=np.asarray(idx.year)

    rets={}
    for f in sorted(glob.glob(PANEL)):
        if f.endswith("coverage_report.json"): continue
        rets[f.split("/")[-1][:-5]]=load_etf(f).reindex(idx).astype(float)
    R=pd.concat(rets,axis=1)            # T x nETF, NaN where not live
    Rf=R.fillna(0.0)

    # average pairwise correlation (21d rolling, shift-1) -- only count live pairs
    Win=21
    avgcorr=pd.Series(np.nan,index=idx)
    disp=pd.Series(np.nan,index=idx)
    roll=Rf.rolling(Win)
    vals=roll.corr()  # not directly; compute per-window instead (n small=20)
    # efficient: iterate is too slow for 4800*190; use covariance trick on live cols
    arr=Rf.values; live=~np.isnan(R.values)
    n=arr.shape[1]
    ac=np.full(len(idx),np.nan); dp=np.full(len(idx),np.nan)
    for t in range(Win,len(idx)):
        w=arr[t-Win:t]; lv=live[t-Win:t].all(axis=0)
        if lv.sum()<4: continue
        ww=w[:,lv]; sd=ww.std(axis=0)
        keep=sd>1e-9
        if keep.sum()<4: continue
        ww=ww[:,keep]
        cm=np.corrcoef(ww.T)
        iu=np.triu_indices(cm.shape[0],1)
        ac[t]=np.nanmean(cm[iu])
        dp[t]=ww[-1].std()  # cross-sectional dispersion of latest day returns
    avgcorr=pd.Series(ac,index=idx).shift(1).values
    disp=pd.Series(dp,index=idx).shift(1).values
    # breadth: fraction of panel ETFs above 200d MA, shift-1
    ma=Rf.rolling(200).mean()
    br=(Rf>ma).where(live)
    breadth=br.astype(float).mean(axis=1,skipna=True).shift(1).values

    def zIS(x):
        v=np.where(np.isfinite(x),x,np.nan)
        mu=float(np.nanmean(v[ism])); sd=float(np.nanstd(v[ism]))
        z=(v-mu)/sd if sd>1e-12 else np.zeros_like(v)
        return np.where(np.isfinite(z),z,0.0)
    za=zIS(avgcorr); zd=zIS(disp); zb=zIS(breadth)

    fams={
      "avgcorr_high_off": -np.clip(za/2.0,-1,1),  # crowded/correlated -> de-risk
      "avgcorr_high_on":   np.clip(za/2.0,-1,1),
      "disp_high_off":    -np.clip(zd/2.0,-1,1),  # high dispersion -> de-risk
      "disp_high_on":      np.clip(zd/2.0,-1,1),
      "breadth_high_on":   np.clip(zb/2.0,-1,1),  # broad uptrend -> risk on
      "breadth_low_off":  -np.clip(zb/2.0,-1,1),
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
    json.dump(out,open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/xsec_cond_probe.json","w"),indent=2)
    print("wrote xsec_cond_probe.json")

if __name__=="__main__":
    main()
