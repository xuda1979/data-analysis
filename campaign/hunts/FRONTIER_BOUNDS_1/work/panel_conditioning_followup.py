"""
FRONTIER_BOUNDS_1 / part 6b - rigorous follow-up on exogenous vol-conditioning.

The part-6 grid found the vol-target family dominates (OOS dSR +0.61) but the
single parameterisation missed a gate. This probe:
  1. sweeps a CONTINUOUS intensity theta for the mild scaler
        s_t = 1 + theta * (clip(vbar_IS / rv_t, 0.4, 1.2) - 1)
     and selects theta on IS ONLY (max IS SR s.t. IS CAGR giveup<=G2 and
     IS MDD within champ+slack), then reports the OOS gate result.
  2. per-rule null: block-permuted (21d) scale path, N=400, compare real vs max.
  3. NEGATIVE/ATTRIBUTION control: same construction using the CHAMPION'S OWN
     trailing realised vol instead of the panel composite -> tells us whether the
     edge is 'vol-timing' generically or specifically the exogenous panel signal.
Everything report-only; champion untouched.
"""
import glob, json
import numpy as np, pandas as pd

CHAMP="campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
PANEL="research/data/panel/*.json"
BPS=6.4; G1,G2_TOL,G3_SLACK=0.150,0.005,0.01
IS_END=pd.Timestamp("2017-01-01"); OOS_START=pd.Timestamp("2017-01-02")
SEED=20261130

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

def main():
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    idx=champ.index; C=champ.values
    ism=idx<IS_END; oos=idx>=OOS_START
    c_full,c_oos,sr_oos=sr(C[oos]),None,None
    c_full=cagr(C); sr_oos=sr(C[oos]); c_oos_mdd=mdd(C[oos])
    print("champ fullCAGR %.6f OOS SR %.6f OOS MDD %.6f"%(c_full,sr_oos,c_oos_mdd))

    rets={}
    for f in sorted(glob.glob(PANEL)):
        if f.endswith("coverage_report.json"): continue
        rets[f.split("/")[-1][:-5]]=load_etf(f).reindex(idx).astype(float)
    Rp=pd.concat(rets,axis=1).fillna(0.0).mean(axis=1)
    rv_panel=(Rp.rolling(21).std().shift(1)*np.sqrt(252)).values
    # champion own trailing vol (annualised)
    ch=pd.Series(C,index=idx)
    rv_self=(ch.rolling(21).std().shift(1)*np.sqrt(252)).values

    def clean(x):
        v=np.where(np.isfinite(x),x,np.nanmedian(x[ism])); return v

    def apply_scale(s):
        dsc=np.abs(np.diff(np.concatenate([[s[0]],s])))
        return C*s - dsc*BPS/1e4

    def met(rb):
        return dict(oos_dsr=sr(rb[oos])-sr_oos, give=c_full-cagr(rb), mdd=mdd(rb[oos]))

    def gates(m):
        return dict(G1=m["oos_dsr"]>=G1, G2=m["give"]<=G2_TOL+1e-15,
                    G3=abs(m["mdd"])<=abs(c_oos_mdd)+G3_SLACK+1e-15)

    def build(rv,theta,lo=0.4,hi=1.2):
        rv=clean(rv); vbar=float(np.nanmean(rv[ism]))
        vt=np.clip(vbar/rv,lo,hi)
        return 1.0+theta*(vt-1.0)

    thetas=np.round(np.linspace(0.0,1.0,41),3)

    def select_theta(rv):
        best=None
        for th in thetas:
            s=build(rv,th); rb=apply_scale(s)
            is_give=cagr(C[ism])-cagr(rb[ism]); is_mdd=mdd(rb[ism])
            ok=(is_give<=G2_TOL+1e-15 and abs(is_mdd)<=abs(mdd(C[ism]))+G3_SLACK+1e-15)
            is_sr=sr(rb[ism])
            cand=(is_sr,th,ok)
            if best is None or (ok,is_sr)>(best[2],best[0]): best=cand
        return best

    def null_max(s,blk=21,N=400):
        rng=np.random.default_rng(SEED); n=len(s); out=[]
        for _ in range(N):
            offs=rng.integers(0,n,size=int(np.ceil(n/blk)))
            perm=np.concatenate([np.arange(o,o+blk)%n for o in offs])[:n]
            out.append(sr(apply_scale(s[perm])[oos])-sr_oos)
        return np.array(out)

    results={}
    for label,rv in [("PANEL",rv_panel),("SELF",rv_self)]:
        is_sr,th,ok=select_theta(rv)
        s=build(rv,th); rb=apply_scale(s); m=met(rb); g=gates(m)
        nm=null_max(s)
        results[label]=dict(theta=th, selected_ok=bool(ok), oos_sr=float(sr(rb[oos])),
                            oos_dsr=m["oos_dsr"], give=m["give"], mdd=m["mdd"],
                            gates={k:bool(v) for k,v in g.items()},
                            null_mean=float(nm.mean()), null_p95=float(np.percentile(nm,95)),
                            null_max=float(nm.max()),
                            outside_null=bool(m["oos_dsr"]>nm.max()))
        r=results[label]
        print("\n[%s] theta=%.3f (IS-ok=%s)"%(label,th,ok))
        print("  OOS SR %.4f  dSR %+.4f  give %.4fpp  MDD %.4f"%(r["oos_sr"],r["oos_dsr"],r["give"]*100,r["mdd"]))
        print("  gates G1=%s G2=%s G3=%s"%(g["G1"],g["G2"],g["G3"]))
        print("  null mean %+.4f p95 %+.4f max %+.4f -> outside=%s"
              %(r["null_mean"],r["null_p95"],r["null_max"],r["outside_null"]))

    # Also: force a G2-only-constrained pick for PANEL (find max theta with give<=G2 at OOS as diagnostic)
    print("\n-- diagnostic: OOS give vs theta (PANEL) --")
    for th in [0.3,0.5,0.7,0.85,1.0]:
        s=build(rv_panel,th); m=met(apply_scale(s))
        print("  th %.2f dSR %+.4f give %.4fpp mdd %.4f G1%s G2%s G3%s"
              %(th,m["oos_dsr"],m["give"]*100,m["mdd"],
                m["oos_dsr"]>=G1,m["give"]<=G2_TOL+1e-15,abs(m["mdd"])<=abs(c_oos_mdd)+G3_SLACK))

    json.dump(results,open("campaign/hunts/FRONTIER_BOUNDS_1/work/panel_conditioning_followup.json","w"),indent=2)
    print("\nwrote panel_conditioning_followup.json")

if __name__=="__main__":
    main()
