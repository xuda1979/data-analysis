"""
FRONTIER_BOUNDS_1 / part 6c - FAITHFUL book-level verification of exogenous
panel vol-conditioning (the part 6/6b probe scaled daily returns C*s, which can
overstate a real book lever because it ignores NAV-drift weight formation and
turnover re-cost). Here we scale the ACTUAL book gross Wg_t by a causal
per-day scalar s_t and re-charge full |dW| turnover at 6.4bps.

s_t = 1 + theta*(clip(vbar_IS/rv_{t-1}, 0.4, 1.2) - 1), vbar_IS = frozen IS mean
of panel-composite realised vol (21d, annualised); rv from the equal-weight live
panel composite (exogenous). theta selected on IS ONLY (max IS SR s.t. IS CAGR
giveup<=0.5pp and IS MDD within champ+1pp).

Arms:
  CH : champion identity (s=1) -> must reproduce the CSV (G-1).
  PM : panel vol-conditioner (treatment).
  VT : arm-V twin = SELF trailing vol of the champion (G7 discrimination).
Gates G0-G7 per META_LABEL convention. Report-only.
"""
import glob, importlib.util, json, sys
import numpy as np, pandas as pd

ROOT="/home/david/software/data-analysis"
BUILD=f"{ROOT}/campaign/scripts/rawew13v2_build.py"
CHAMP=f"{ROOT}/campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL=f"{ROOT}/research/data/panel/*.json"
BPS=6.4; G1=0.150; G2_TOL=0.005; G3_SLACK=0.01
IS_END=pd.Timestamp("2017-01-01")
DD_WINDOWS={"E1":("2023-12-28","2024-01-11"),"E2":("2018-06-20","2018-06-25"),
            "E3":("2026-03-10","2026-03-17")}

def load_B():
    spec=importlib.util.spec_from_file_location("B",BUILD)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
def sr(r):
    s=np.std(r,ddof=1); return float(np.mean(r)/s*np.sqrt(252)) if s>1e-14 else np.nan
def cagr(r): return float(np.exp(252*np.mean(np.log1p(np.clip(r,-0.999,None))))-1)
def mdd(r):
    nav=np.cumprod(1+r); return float((nav/np.maximum.accumulate(nav)-1).min())
def load_etf(path):
    d=json.load(open(path)); rows=d["bars"]
    dates=pd.to_datetime([b["data"]["date"] for b in rows])
    adj=np.array([b["data"].get("adjclose",np.nan) for b in rows],float)
    s=pd.Series(adj,index=dates).sort_index(); s=s[~s.index.duplicated(keep="last")]
    return s.pct_change().dropna()

def load_pinned_relw(B):
    w=pd.read_csv(f"{ROOT}/campaign/results/RAWEW13v2_IS_SR_weights.csv",index_col=0)["relw"]
    return w.reindex(B.NAMES).fillna(0.0)

def base_book(B, relw):
    """df (sleeve returns) and base gross Wg (unscaled) under pinned relw."""
    parts={}
    for n in B.NAMES:
        s=B.load(B.PATHS[n])
        if n=="C5ngsum": s=s[s.index<=B.C5NGSUM_TRUNC]
        parts[n]=s.dropna()
    df=pd.DataFrame(parts); df=df[df.index>='2008-03-31']; df=df[df.index<=B.VINTAGE_END]
    nav=(1+df.fillna(0)).cumprod().shift(1).fillna(1.0)
    d2=nav.div(nav.mean(axis=1),axis=0).mul(relw,axis=1)
    d2=d2.div(d2.sum(axis=1),axis=0)*len(B.NAMES)
    Wg=d2*(B.GEAR/len(B.NAMES))
    return df, Wg

def apply_scale(B, df, Wg, scale):
    sc=pd.Series(scale,index=df.index).astype(float).fillna(1.0)
    Ws=Wg.mul(sc,axis=0)                       # risk-scale gross, keep relative w
    port=(df.fillna(0).values*Ws.values).sum(axis=1)
    to=(Ws.diff().abs().sum(axis=1)).fillna(0.0)
    net=(pd.Series(port,index=df.index)-to*BPS/1e4
         -np.maximum(B.GEAR-1,0)*B.RATE/252)
    gross=Ws.abs().sum(axis=1)
    return net, gross, to

def book_with_scale(B, scale, relw):
    df, Wg = base_book(B, relw)
    net, gross, to = apply_scale(B, df, Wg, scale)
    return net, relw, gross, to, df

def main():
    B=load_B()
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    relw=load_pinned_relw(B)
    # identity: s=1
    net_ch,_,gross,to,df=book_with_scale(B,np.ones(len(champ)),relw)
    jj=pd.concat([champ.rename("old"),net_ch.rename("new")],axis=1,join="inner").dropna()
    g1id=float((jj["old"]-jj["new"]).abs().max())
    print("G-1 identity max|book-champion| = %.3e"%g1id)
    if g1id>=1e-12:
        print("RED identity mismatch; abort"); sys.exit(1)
    print("relw sum K? live=%d"%int((relw>0).sum()))

    idx=df.index; C=champ.reindex(idx).values
    ism=np.asarray(idx<IS_END); oos=~ism
    c_full=cagr(C); c_oos=sr(C[oos]); c_mdd_full=mdd(C); c_mdd_oos=mdd(C[oos])

    # exogenous panel composite realised vol, shifted 1 day (causal)
    rets={}
    for f in sorted(glob.glob(PANEL)):
        if f.endswith("coverage_report.json"): continue
        rets[f.split("/")[-1][:-5]]=load_etf(f).reindex(idx).astype(float)
    Rp=pd.concat(rets,axis=1).fillna(0.0).mean(axis=1)
    rv_panel=(Rp.rolling(21).std().shift(1)*np.sqrt(252)).values
    rv_self=(pd.Series(C,index=idx).rolling(21).std().shift(1)*np.sqrt(252)).values
    def clean(x):
        return np.where(np.isfinite(x),x,np.nanmedian(x[ism]))
    def make_scale(rv,theta):
        rv=clean(rv); vbar=float(np.nanmean(rv[ism]))
        vt=np.clip(vbar/rv,0.4,1.2)
        return 1.0+theta*(vt-1.0)

    thetas=np.round(np.linspace(0,1,41),3)
    def select(rv):
        best=None
        for th in thetas:
            s=make_scale(rv,th); net,_,_,_,_=book_with_scale(B,s,relw)
            nv=net.reindex(idx).values
            give=cagr(C[ism])-cagr(nv[ism]); m_is=mdd(nv[ism])
            ok=(give<=G2_TOL+1e-15 and abs(m_is)<=abs(mdd(C[ism]))+G3_SLACK+1e-15)
            v=(ok,sr(nv[ism]))
            if best is None or v>best[0]: best=(v,th)
        return best[1]

    out={}
    for tag,rv in [("PM",rv_panel),("VT",rv_self)]:
        th=select(rv); s=make_scale(rv,th)
        net,rl,g,to_s,_=book_with_scale(B,s,relw)
        nv=net.reindex(idx).values
        fsr,sr_o,omdd=sr(nv),sr(nv[oos]),mdd(nv[oos])
        give=c_full-cagr(nv)
        inc_cost=float((to_s.mean()-to.mean())*252*BPS)
        inc_roll=float(((to_s-to)*BPS).rolling(252,min_periods=1).sum().max())
        # activity: fraction of days |log s| > 0.01
        act=float((np.abs(np.log(np.clip(s,1e-6,None)))>0.01).mean())
        out[tag]=dict(theta=th,full_sr=fsr,oos_sr=sr_o,oos_dsr=sr_o-c_oos,
                      give=give,oos_mdd=omdd,inc_cost_bp=inc_cost,
                      inc_roll252_bp=inc_roll,activity=act)
        r=out[tag]
        print("\n[%s] theta=%.3f"% (tag,th))
        print("  full SR %.4f  OOS SR %.4f  OOS dSR %+.4f"%(fsr,sr_o,r["oos_dsr"]))
        print("  give %.4fpp  OOS MDD %.4f (champ %.4f)"%(give*100,omdd,c_mdd_oos))
        print("  inc_cost %.2fbp/yr  inc_roll252max %.2fbp  activity %.3f"
              %(inc_cost,inc_roll,act))

    # G0 drawdown windows for PM
    net_pm,_,_,_,_=book_with_scale(B,make_scale(rv_panel,out["PM"]["theta"]),relw)
    g0={}; nb=0
    for k,(a,b) in DD_WINDOWS.items():
        wm=(idx>=pd.Timestamp(a))&(idx<=pd.Timestamp(b))
        mc=float(net_pm[wm].sum()); cc=float(pd.Series(C,index=idx)[wm].sum())
        g0[k]=dict(PM_cum=mc,champ_cum=cc,better=bool(mc>cc)); nb+=int(mc>cc)
    print("\nG0 windows: %s -> %d/3 better"%(g0,nb))

    # G6 block-permutation null: shuffle panel rv in 21d blocks, keep theta
    # fixed at the IS-selected value, rebuild book, collect OOS dSR.
    df_b,Wg_b=base_book(B,relw)
    th_pm=out["PM"]["theta"]; rng=np.random.default_rng(20261130)
    rvp=clean(rv_panel); vbar=float(np.nanmean(rvp[ism]))
    BLK=21; Ndraw=200; n=len(rvp)
    nblk=int(np.ceil(n/BLK))
    nullds=[]
    for _ in range(Ndraw):
        order=rng.permutation(nblk)
        perm=np.concatenate([rvp[b*BLK:(b+1)*BLK] for b in order])[:n]
        vt=np.clip(vbar/perm,0.4,1.2)
        s=1.0+th_pm*(vt-1.0)
        netn,_,_=apply_scale(B,df_b,Wg_b,s)
        nullds.append(sr(netn.reindex(idx).values[oos])-c_oos)
    nullds=np.array(nullds)
    p95=float(np.percentile(nullds,95)); nmu=float(nullds.mean())
    nmax=float(nullds.max())
    pval=float((nullds>=out["PM"]["oos_dsr"]).mean())
    g6=bool(pval<0.15)
    print("\nG6 null (N=%d, %dd blocks): mean %+.4f p95 %+.4f max %+.4f  p=%.3f"
          %(Ndraw,BLK,nmu,p95,nmax,pval))

    pm=out["PM"]; vt=out["VT"]
    gates=dict(
      G0=nb>=1, G1=pm["oos_dsr"]>=G1, G2=pm["give"]<=G2_TOL+1e-15,
      G3=abs(pm["oos_mdd"])<=abs(c_mdd_oos)+G3_SLACK+1e-15,
      G4=pm["inc_cost_bp"]<=50.0, G5=pm["inc_roll252_bp"]<=75.0,
      G6=g6,
      G7=(pm["oos_dsr"]-vt["oos_dsr"])>=0.05)
    out["null"]=dict(N=Ndraw,block=BLK,mean=nmu,p95=p95,max=nmax,pval=pval)
    print("\nGATES:",gates)
    out["gates"]= {k:(bool(v) if v is not None else None) for k,v in gates.items()}
    out["g0"]=g0; out["identity"]=g1id
    json.dump(out,open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/panel_book_verify.json","w"),indent=2)
    print("\nwrote panel_book_verify.json")

if __name__=="__main__":
    main()
