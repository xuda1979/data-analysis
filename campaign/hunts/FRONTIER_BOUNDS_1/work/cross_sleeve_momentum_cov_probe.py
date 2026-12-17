"""
FRONTIER_BOUNDS_1 / part 11 - two remaining DISTINCT cross-sleeve mechanisms:
  C sleeve_momentum : cross-sectional trailing risk-adjusted momentum across the
      11 sleeves. No prior class ranked sleeves by their own trailing performance.
      z-score of trailing mean/std return across sleeves (shift-1, lookback L),
      factor_i = exp(theta * z_i). Pure RELATIVE tilt (renormalised).
  D cov_minvariance : causal minimum-variance reallocation. Prior inv-vol used only
      MARGINAL sleeve vol; this uses the full trailing covariance (w ~ clip(Sigma^-1 1,0)).
      relw_t = normalize((1-theta)*relw + theta*w_mv), identity at theta=0.
Both leak-free (signal uses data <= t-1), theta IS-selected (max IS SR s.t. IS give<=G2_TOL
and IS MDD<=champ+slack), reversed-sign control, ex-2020 decomposition. Faithful book,
full |dW| turnover @6.4bps. Report-only.
"""
import sys, json
import numpy as np, pandas as pd
sys.path.insert(0,"/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, sr, cagr, mdd,
                               CHAMP, IS_END, G2_TOL, G3_SLACK, G1, BPS)
from cross_sleeve_realloc_probe import book_with_vw, make_relw

ROOT="/home/david/software/data-analysis"

def main():
    B=load_B()
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    relw=load_pinned_relw(B); df,_=base_book(B,relw)
    idx=df.index; C=champ.reindex(idx).values
    ism=np.asarray(idx<IS_END); oos=~ism
    yr=np.asarray(idx.year)
    c_full=cagr(C); c_oos=sr(C[oos]); c_mdd_is=mdd(C[ism]); c_mdd_oos=mdd(C[oos])
    dff=df.fillna(0.0)
    live=relw[relw>0].index.tolist()

    # identity fail-closed
    base=make_relw(relw, pd.DataFrame(1.0,index=idx,columns=df.columns))
    g1id=float(np.abs(book_with_vw(B,base,df).values-C).max())
    print("G-1 identity max|book-champion| = %.3e  (%s)"%(g1id,"GREEN" if g1id<1e-12 else "RED"))
    if g1id>=1e-12: sys.exit(1)

    L=126
    # policy C: trailing risk-adjusted momentum, causal (shift-1), cross-sectional z
    rm=dff.rolling(L).mean().shift(1)
    rs=dff.rolling(L).std().shift(1).clip(lower=1e-9)
    mom=rm/rs
    mz=mom.sub(mom.mean(axis=1),axis=0).div(mom.std(axis=1)+1e-12,axis=0).fillna(0.0)

    # policy D: causal trailing covariance min-variance target (blend toward it)
    ou=[]
    for i in range(len(idx)):
        if i<L+1: ou.append(None); continue
        win=dff.iloc[i-L:i].values            # ends at t-1 -> causal
        S=np.cov(win,rowvar=False)+1e-6*np.eye(win.shape[1])
        try:
            w=np.linalg.solve(S,np.ones(win.shape[1]))
        except np.linalg.LinAlgError:
            w=np.ones(win.shape[1])
        w=np.clip(w,0,None)
        ou.append(w/w.sum() if w.sum()>1e-12 else np.ones(win.shape[1])/win.shape[1])
    mv=pd.DataFrame([np.ones(df.shape[1]) if w is None else w for w in ou],
                    index=idx,columns=df.columns)

    thetas=np.linspace(0,1.5,31)
    def net_C(theta,sign=1.0):
        f=np.exp(sign*theta*mz)
        return book_with_vw(B,make_relw(relw,f),df).reindex(idx).values
    relw_b = pd.DataFrame(np.tile(relw[df.columns].values, (len(idx),1)),
                          index=idx, columns=df.columns)   # broadcast static relw over dates
    def net_D(theta,sign=1.0):
        th=theta if sign>0 else -theta
        w=(1.0-th)*relw_b+th*mv
        den=w.sum(axis=1).replace(0.0,np.nan)
        w=w.div(den,axis=0).fillna(relw_b.div(relw_b.sum(axis=1),axis=0))
        return book_with_vw(B,w,df).reindex(idx).values

    def select(fn):
        best=None
        for th in thetas:
            nv=fn(th)
            give=cagr(C[ism])-cagr(nv[ism]); m_is=mdd(nv[ism])
            ok=(give<=G2_TOL+1e-15 and abs(m_is)<=abs(c_mdd_is)+G3_SLACK+1e-15)
            v=(ok,sr(nv[ism]))
            if best is None or v>best[0]: best=(v,th)
        return best[1]

    def report(fn,th,tag,sign=1.0):
        nv=fn(th,sign)
        ex20=oos&(yr!=2020); y20=oos&(yr==2020)
        r=dict(theta=th,oos_dsr=sr(nv[oos])-c_oos,give=c_full-cagr(nv),
               oos_mdd=mdd(nv[oos]),ex20_dsr=sr(nv[ex20])-sr(C[ex20]),
               y2020_dsr=sr(nv[y20])-sr(C[y20]),full_sr=sr(nv),oos_sr=sr(nv[oos]))
        print("%-14s th=%.3f  OOS dSR %+.4f  give %.3fpp  MDD %.4f  ex2020 %+.4f  2020 %+.4f"
              %(tag,th,r["oos_dsr"],r["give"]*100,r["oos_mdd"],r["ex20_dsr"],r["y2020_dsr"]))
        return r

    print("\nchamp OOS SR %.4f  OOS MDD %.4f  (G1 +%.3f)"%(c_oos,c_mdd_oos,G1))
    out={}
    for name,fn in [("C_momentum",net_C),("D_minvar",net_D)]:
        th=select(fn); r=report(fn,th,name)
        r["rev"]=report(fn,th,name+"_rev",sign=-1.0)
        r["g123"]=bool(r["oos_dsr"]>=G1 and r["give"]<=G2_TOL+1e-15
                       and abs(r["oos_mdd"])<=abs(c_mdd_oos)+G3_SLACK+1e-15)
        r["robust"]=bool(r["oos_dsr"]>=G1 and r["give"]<=G2_TOL and r["ex20_dsr"]>=G1)
        out[name]=r
    robust=[k for k,v in out.items() if v["robust"]]
    print("\nROBUST (G1 & G2 & ex-2020>=G1):", robust or "NONE")
    json.dump(out,open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/cross_sleeve_momentum_cov_probe.json","w"),indent=2)
    print("wrote cross_sleeve_momentum_cov_probe.json")

if __name__=="__main__":
    main()
