"""
FRONTIER_BOUNDS_1 / part 10 - regime-conditional CROSS-SLEEVE REALLOCATION.
Distinct mechanism not previously tested: time-varying RELATIVE sleeve weights
relw_i(t) driven by a regime signal, while keeping the champion's NAV-drift
gross-weight formation (d2 = nav_i/mean(nav) * relw_i(t), renormalised).
Prior work either scaled the WHOLE book uniformly (panel-vol / macro vol-scaling)
or did STATIC reweight / drift-exponent tilts. This reallocates BETWEEN sleeves
conditionally on a regime axis.

Two causal policies (both leak-free: direction/strength learned on IS ONLY,
signal uses yesterday's print):
  A  stress_SR_tilt : learn per-sleeve IS SR edge (stress-high VIX regime minus
     calm) from sleeve returns, tilt relative weight toward high-edge sleeves
     ONLY when VIX-stress is on today.  factor_i = exp(theta * edge_z_i * stress_t)
  B  invvol_realloc : tilt relative weight toward sleeves that are currently
     LOW trailing vol        factor_i = (1/rv_i)^theta, standardised across sleeves
theta IS-selected (max IS SR s.t. IS CAGR give<=G2_TOL, IS MDD<=champ+slack).
OOS evaluated AND decomposed ex-2020. Identity (theta=0 == champion) fail-closed
and a reversed-sign control. Faithful book, full |dW| turnover @6.4bps. Report-only.
"""
import sys, json
import numpy as np, pandas as pd
sys.path.insert(0,"/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, sr, cagr, mdd,
                               CHAMP, IS_END, G2_TOL, G3_SLACK, G1, BPS)

ROOT="/home/david/software/data-analysis"; PANELD=f"{ROOT}/research/data/panel"

def load_fred(name):
    df=pd.read_csv(f"{PANELD}/{name}.csv",parse_dates=["observation_date"])
    s=pd.Series(pd.to_numeric(df[name],errors="coerce").values,index=df["observation_date"])
    return s[~s.index.duplicated(keep="last")].sort_index()

def book_with_vw(B, relw_t, df):
    """Champion NAV-drift book but with time-varying target relative weights."""
    nav=(1+df.fillna(0)).cumprod().shift(1).fillna(1.0)
    m=nav.mean(axis=1)
    d2=nav.div(m,axis=0).mul(relw_t,axis=1)
    d2=d2.div(d2.sum(axis=1),axis=0)*len(B.NAMES)
    Wg=d2*(B.GEAR/len(B.NAMES))
    port=(df.fillna(0).values*Wg.values).sum(axis=1)
    to=Wg.diff().abs().sum(axis=1).fillna(0.0)
    net=(pd.Series(port,index=df.index)-to*BPS/1e4
         -np.maximum(B.GEAR-1,0)*B.RATE/252)
    return net

def make_relw(relw, factor_df):
    """factor_df (idx x sleeves) multiplicative tilt; renormalise total weight."""
    f=factor_df.clip(lower=1e-6)
    w=f.mul(pd.Series(relw),axis=1)
    w=w.div(w.sum(axis=1),axis=0)
    return w

def main():
    B=load_B()
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    relw=load_pinned_relw(B); df,_=base_book(B,relw)
    idx=df.index; C=champ.reindex(idx).values
    ism=np.asarray(idx<IS_END); oos=~ism
    yr=np.asarray(idx.year)
    c_full=cagr(C); c_oos=sr(C[oos]); c_mdd_is=mdd(C[ism]); c_mdd_oos=mdd(C[oos])
    live=relw[relw>0].index.tolist()

    # identity: theta=0 -> factor=1 -> must reproduce champion
    base=make_relw(relw, pd.DataFrame(1.0,index=idx,columns=df.columns))
    net0=book_with_vw(B,base,df)
    g1id=float(np.abs(net0.values-C).max())
    print("G-1 identity max|book-champion| = %.3e  (%s)"%(g1id,"GREEN" if g1id<1e-12 else "RED"))
    if g1id>=1e-12: sys.exit(1)

    vix=load_fred("VIXCLS").reindex(idx,method="ffill").shift(1).values
    def zIS(x):
        v=np.where(np.isfinite(x),x,np.nan)
        mu=float(np.nanmean(v[ism])); sd=float(np.nanstd(v[ism]))
        z=(v-mu)/sd if sd>1e-12 else np.zeros_like(v)
        return np.where(np.isfinite(z),z,0.0)
    zv=zIS(vix); stress=np.clip(zv/2.0,0,1)          # 0..1, only positive fear

    # policy A: IS stress-vs-calm SR edge per sleeve (learned IS only)
    # book treats inception NaNs as 0 (df.fillna(0)); match that here.
    dff=df.fillna(0.0)
    hi=ism&(stress>=0.5); lo=ism&(stress<0.5)
    edge={}
    for n in df.columns:
        r=dff[n].values
        s_hi=sr(r[hi]); s_lo=sr(r[lo])
        edge[n]=s_hi-s_lo if (np.isfinite(s_hi) and np.isfinite(s_lo)) else 0.0
    ev=np.array([edge[n] for n in df.columns]); ez=(ev-ev.mean())/(ev.std()+1e-12)
    edge_z=dict(zip(df.columns,ez))
    print("IS stress-edge SR:",{n:round(edge[n],3) for n in live})
    print("stress-edge z:",{n:round(edge_z[n],3) for n in live})

    # policy B: trailing inv-vol factor base (per sleeve), causal
    rvfd=dff.rolling(21).std().shift(1)
    def invvol_factor(theta):
        iv=(1.0/rvfd.clip(lower=1e-9))**theta
        # standardise across sleeves each day so only RELATIVE tilt matters
        return iv.div(iv.mean(axis=1),axis=0)

    thetas=np.linspace(0,1.5,31)
    def evaluate(policy, theta):
        if policy=="A":
            f=pd.DataFrame({n:np.exp(theta*edge_z[n]*stress) for n in df.columns},index=idx)
        else:
            f=invvol_factor(theta)
        w=make_relw(relw,f)
        net=book_with_vw(B,w,df).reindex(idx).values
        return net

    def select(policy):
        best=None
        for th in thetas:
            nv=evaluate(policy,th)
            give=cagr(C[ism])-cagr(nv[ism]); m_is=mdd(nv[ism])
            ok=(give<=G2_TOL+1e-15 and abs(m_is)<=abs(c_mdd_is)+G3_SLACK+1e-15)
            v=(ok,sr(nv[ism]))
            if best is None or v>best[0]: best=(v,th)
        return best[1]

    def report(policy, th, tag, sign=1.0):
        if policy=="A":
            f=pd.DataFrame({n:np.exp(sign*th*edge_z[n]*stress) for n in df.columns},index=idx)
        else:
            f=invvol_factor(th if sign>0 else -th)
        w=make_relw(relw,f)
        nv=book_with_vw(B,w,df).reindex(idx).values
        ex20=oos&(yr!=2020); y20=oos&(yr==2020)
        r=dict(theta=th,oos_dsr=sr(nv[oos])-c_oos,give=c_full-cagr(nv),
               oos_mdd=mdd(nv[oos]),ex20_dsr=sr(nv[ex20])-sr(C[ex20]),
               y2020_dsr=sr(nv[y20])-sr(C[y20]),full_sr=sr(nv),oos_sr=sr(nv[oos]))
        print("%-14s th=%.3f  OOS dSR %+.4f  give %.3fpp  MDD %.4f  ex2020 %+.4f  2020 %+.4f"
              %(tag,th,r["oos_dsr"],r["give"]*100,r["oos_mdd"],r["ex20_dsr"],r["y2020_dsr"]))
        return r

    print("\nchamp OOS SR %.4f  OOS MDD %.4f  (G1 +%.3f)"%(c_oos,c_mdd_oos,G1))
    out={}
    for pol in ["A","B"]:
        th=select(pol); r=report(pol,th,pol)
        r["rev"]=report(pol,th,pol+"_rev",sign=-1.0)
        r["g123"]=bool(r["oos_dsr"]>=G1 and r["give"]<=G2_TOL+1e-15
                       and abs(r["oos_mdd"])<=abs(c_mdd_oos)+G3_SLACK+1e-15)
        r["robust"]=bool(r["oos_dsr"]>=G1 and r["give"]<=G2_TOL and r["ex20_dsr"]>=G1)
        out[pol]=r
    robust=[k for k,v in out.items() if v["robust"]]
    print("\nROBUST (G1 & G2 & ex-2020>=G1):", robust or "NONE")
    json.dump(out,open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/cross_sleeve_realloc_probe.json","w"),indent=2)
    print("wrote cross_sleeve_realloc_probe.json")

if __name__=="__main__":
    main()
