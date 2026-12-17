"""
FRONTIER_BOUNDS_1 / part 7 - causal YIELD-CURVE book conditioning (the last untested
on-disk exogenous regime axis: FRED DGS10 / DGS3MO, 2007-2026, IS-covered).

Same faithful book machinery as panel_book_verify (pinned weights, scale actual Wg_t,
full |dW| turnover). A small PRINCIPLED family of causal (shift-1) term-spread
signals risk-scales the book; theta IS-selected (max IS SR s.t. IS give<=G2 and IS MDD
within champ+slack); then OOS evaluated AND decomposed ex-2020 (single-episode check,
the lesson from part 6). Report-only.
"""
import sys, json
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

    # causal yield features: align FRED daily onto book index, ffill; shift(1)
    d10=load_fred("DGS10").reindex(idx,method="ffill").shift(1)
    d3=load_fred("DGS3MO").reindex(idx,method="ffill").shift(1)
    spread=(d10-d3).values            # 10y-3m term spread, already shifted-1
    level=d10.values
    chg10=(d10-d10.shift(21)).values  # 1-month change in 10y

    def zIS(x):
        v=np.where(np.isfinite(x),x,np.nan)
        mu=float(np.nanmean(v[ism])); sd=float(np.nanstd(v[ism]))
        z=(v-mu)/sd if sd>1e-12 else np.zeros_like(v)
        return np.where(np.isfinite(z),z,0.0)

    zs=zIS(spread); zl=zIS(level); zc=zIS(chg10)

    # scale builders: linear in a standardized signal; sign flips direction
    # clip to +-1 so |s-1|<=theta (bounded risk-scaling like the panel arm)
    def mk(sig_sign):
        def f(th):
            return 1.0+th*np.clip(sig_sign,0.0,None) if False else 1.0+th*sig_sign
        return f
    # signal families (each returns the "risk-on direction" in [-1,1])
    fams={
      "spread_steep_on":  np.clip(zs/2.0,-1,1),     # steep curve -> risk on
      "spread_steep_off": -np.clip(zs/2.0,-1,1),    # steep -> risk off (contrarian)
      "level_high_on":    np.clip(zl/2.0,-1,1),     # high 10y -> risk on
      "level_high_off":  -np.clip(zl/2.0,-1,1),
      "chg10_up_on":      np.clip(zc/2.0,-1,1),     # rising 10y -> risk on
      "chg10_up_off":    -np.clip(zc/2.0,-1,1),
      "inversion_off":   -np.where(spread<0,1.0,0.0),  # inverted -> de-risk (gate)
    }

    thetas=np.round(np.linspace(0,1,21),3)

    def evaluate(sig):
        """IS-select theta; return OOS metrics + ex2020 for the selected theta."""
        best=None
        for th in thetas:
            s=1.0+th*sig
            net,_,_=apply_scale(B,df,Wg,s); nv=net.reindex(idx).values
            give_is=cagr(C[ism])-cagr(nv[ism]); m_is=mdd(nv[ism])
            ok=(give_is<=G2_TOL+1e-15 and abs(m_is)<=abs(c_mdd_is)+G3_SLACK+1e-15)
            v=(ok,sr(nv[ism]))
            if best is None or v>best[0]: best=(v,th)
        th=best[1]; s=1.0+th*sig
        net,_,_=apply_scale(B,df,Wg,s); nv=net.reindex(idx).values
        ex20=oos&(yr!=2020); only20=oos&(yr==2020)
        return dict(theta=th,
                    is_sr=sr(nv[ism]),
                    oos_sr=sr(nv[oos]), oos_dsr=sr(nv[oos])-c_oos,
                    give=c_full-cagr(nv), oos_mdd=mdd(nv[oos]),
                    ex20_dsr=sr(nv[ex20])-sr(C[ex20]),
                    y2020_dsr=sr(nv[only20])-sr(C[only20]) if only20.sum()>5 else np.nan)

    print("champ: OOS SR %.4f  full CAGR %.4f  OOS MDD %.4f  (G1 bar +0.150)\n"
          %(c_oos,c_full,c_mdd_oos))
    out={}
    for name,sig in fams.items():
        r=evaluate(sig); out[name]=r
        g123=(r["oos_dsr"]>=G1 and r["give"]<=G2_TOL+1e-15
              and abs(r["oos_mdd"])<=abs(c_mdd_oos)+G3_SLACK+1e-15)
        print("%-18s th=%.2f  OOS dSR %+.4f  give %.3fpp  OOS_MDD %.4f  "
              "ex2020 %+.4f  2020 %+.4f  G123=%s"
              %(name,r["theta"],r["oos_dsr"],r["give"]*100,r["oos_mdd"],
                r["ex20_dsr"],r["y2020_dsr"],g123))

    # best by OOS dSR among G1/G2/G3-passing AND ex-2020>=G1 (robust criterion)
    robust={k:v for k,v in out.items()
            if v["oos_dsr"]>=G1 and v["give"]<=G2_TOL and v["ex20_dsr"]>=G1}
    print("\nROBUST (G1 & G2 & ex-2020>=G1):", list(robust) or "NONE")
    json.dump(out,open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/yield_cond_probe.json","w"),indent=2)
    print("wrote yield_cond_probe.json")

if __name__=="__main__":
    main()
