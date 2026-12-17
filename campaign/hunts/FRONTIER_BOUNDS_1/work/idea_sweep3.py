"""
FRONTIER_BOUNDS_1 / part 10 - orthogonal IDEA classes not yet tried (not vol/regime
conditioners): (a) drawdown-adaptive scaling conditioned on the book's OWN drawdown
(behavioral / peak-relative, distinct from vol), (b) turn-of-month calendar, (c) day-of-
week, (d) month-of-year seasonality. Faithful book, theta IS-selected, ex-2020
decomposition. Report-only. Uses champion's own causal nav for the drawdown signal.
"""
import sys, json
import numpy as np, pandas as pd
sys.path.insert(0,"/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, apply_scale,
                               sr, cagr, mdd, CHAMP, IS_END, G2_TOL, G3_SLACK, G1)

ROOT="/home/david/software/data-analysis"

def main():
    B=load_B()
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    relw=load_pinned_relw(B); df,Wg=base_book(B,relw)
    idx=df.index; C=champ.reindex(idx).values
    ism=np.asarray(idx<IS_END); oos=~ism
    c_oos=sr(C[oos]); c_full=cagr(C); c_mdd_is=mdd(C[ism]); c_mdd_oos=mdd(C[oos])
    yr=np.asarray(idx.year)

    # --- (a) drawdown signal: current drawdown depth of champion's own nav (causal) ---
    nav=np.cumprod(1+C); peak=np.maximum.accumulate(nav)
    dd=nav/peak-1.0                       # <=0, deeper=more negative
    dd_s=pd.Series(dd,index=idx).shift(1).values
    def zIS(x):
        v=np.where(np.isfinite(x),x,np.nan)
        mu=float(np.nanmean(v[ism])); sd=float(np.nanstd(v[ism]))
        z=(v-mu)/sd if sd>1e-12 else np.zeros_like(v)
        return np.where(np.isfinite(z),z,0.0)
    zdd=zIS(dd_s)

    # --- (b) turn-of-month: risk-on in last 2 + first 3 trading days of month ---
    dom=idx.day; mth=idx.month
    is_last2=pd.Series([ (pd.Timestamp(d)+pd.Timedelta(days=1)).month!=d.month or
                         (pd.Timestamp(d)+pd.Timedelta(days=2)).month!=d.month for d in idx],index=idx)
    is_first3=pd.Series(dom<=3,index=idx)
    tom=(is_last2|is_first3).astype(float).shift(1).values
    tom=np.where(np.isfinite(tom),tom,0.0)
    tom_off=-(1.0-tom)                    # de-risk the mid-month window
    tom_on=tom-0.0

    # --- (c) day-of-week: IS-best day risk-on, others de-risk ---
    dow=idx.dayofweek
    best_dow=None;best_sr=-9
    for k in range(5):
        m=ism&(dow==k)
        if m.sum()>10:
            s=sr(C[m])
            if s>best_sr: best_sr=s;best_dow=k
    dow_sig=np.zeros(len(idx))
    dow_sig[dow==best_dow]=1.0
    dow_sig=pd.Series(dow_sig,index=idx).shift(1).values
    dowoff=dow_sig-1.0

    # --- (d) month-of-year: IS-best month risk-on ---
    best_mo=None;best_msr=-9
    for k in range(1,13):
        m=ism&(idx.month==k)
        if m.sum()>10:
            s=sr(C[m])
            if s>best_msr: best_msr=s;best_mo=k
    mo_sig=np.zeros(len(idx)); mo_sig[idx.month==best_mo]=1.0
    mo_sig=pd.Series(mo_sig,index=idx).shift(1).values
    mooff=mo_sig-1.0

    fams={
      "dd_deep_off":    -np.clip(zdd/2.0,-1,1),   # deeper drawdown -> de-risk
      "dd_shallow_on":   np.clip(zdd/2.0,-1,1),   # near peak -> risk on
      "tom_on":          tom_on,                  # turn-of-month risk-on
      "tom_off":         tom_off,                 # mid-month de-risk
      "dow_best_on":     dow_sig,                 # IS-best weekday risk-on
      "dow_off":         dowoff,
      "month_best_on":   mo_sig,                  # IS-best month risk-on
      "month_off":       mooff,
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

    print("champ OOS SR %.4f  OOS MDD %.4f  best_dow=%d best_month=%d (G1 +0.150)\n"
          %(c_oos,c_mdd_oos,best_dow,best_mo))
    out={}
    for name,sig in fams.items():
        r=evaluate(sig); out[name]=r
        g123=(r["oos_dsr"]>=G1 and r["give"]<=G2_TOL+1e-15
              and abs(r["oos_mdd"])<=abs(c_mdd_oos)+G3_SLACK+1e-15)
        print("%-16s th=%.2f  OOS dSR %+.4f  give %.3fpp  MDD %.4f  ex2020 %+.4f  2020 %+.4f  G123=%s"
              %(name,r["theta"],r["oos_dsr"],r["give"]*100,r["oos_mdd"],
                r["ex20_dsr"],r["y2020_dsr"],g123))
    robust={k:v for k,v in out.items()
            if v["oos_dsr"]>=G1 and v["give"]<=G2_TOL and v["ex20_dsr"]>=G1}
    print("\nROBUST (G1 & G2 & ex-2020>=G1):", list(robust) or "NONE")
    json.dump(dict(best_dow=int(best_dow),best_month=int(best_mo),fams=out),
              open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/idea_sweep3.json","w"),indent=2)
    print("wrote idea_sweep3.json")

if __name__=="__main__":
    main()
