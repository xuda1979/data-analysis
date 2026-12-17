"""
FRONTIER_BOUNDS_1 / part 6e - is the panel vol-conditioner edge robust or a single
2020 COVID episode? Compute faithful OOS dSR EXCLUDING 2020, and the share of the
edge carried by 2020. Report-only.
"""
import sys, json, glob
import numpy as np, pandas as pd
sys.path.insert(0,"/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, apply_scale,
                               load_etf, sr, cagr, mdd, PANEL, CHAMP, IS_END)

ROOT="/home/david/software/data-analysis"

def main():
    B=load_B()
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    relw=load_pinned_relw(B); df,Wg=base_book(B,relw)
    idx=df.index; C=champ.reindex(idx).values
    ism=np.asarray(idx<IS_END); oos=~ism
    rets={}
    for f in sorted(glob.glob(PANEL)):
        if f.endswith("coverage_report.json"): continue
        rets[f.split("/")[-1][:-5]]=load_etf(f).reindex(idx).astype(float)
    Rp=pd.concat(rets,axis=1).fillna(0.0).mean(axis=1)
    rv=(Rp.rolling(21).std().shift(1)*np.sqrt(252)).values
    rvp=np.where(np.isfinite(rv),rv,np.nanmedian(rv[ism])); vbar=float(np.nanmean(rvp[ism]))
    th=0.5; vt=np.clip(vbar/rvp,0.4,1.2); s=1.0+th*(vt-1.0)
    net,_,_=apply_scale(B,df,Wg,s); nv=net.reindex(idx).values

    yr=np.asarray(idx.year)
    ex20=oos&(yr!=2020); only20=oos&(yr==2020)
    full=oos
    def d(m): return sr(nv[m])-sr(C[m])
    print("OOS window      n     PM_SR   champ_SR  dSR")
    for name,m in [("ALL OOS",full),("ex-2020",ex20),("2020 only",only20)]:
        print("  %-12s %5d  %.4f  %.4f  %+.4f"%(name,int(m.sum()),sr(nv[m]),sr(C[m]),d(m)))
    # ex-2020 tradeoff: give & mdd over full window (cost/CAGR is window-wide)
    give=cagr(C)-cagr(nv)
    print("\nfull-window CAGR give %.4fpp ; ex-2020 dSR %+.4f (vs G1 +0.150)"%(give*100,d(ex20)))
    print("2020 share of edge: dSR_all %+.4f = ex20 %+.4f + 2020 %+.4f"
          %(d(full),d(ex20),d(only20)))
    out=dict(all_oos=float(d(full)),ex2020=float(d(ex20)),only2020=float(d(only20)),
             give=float(give),
             pm_sr_ex2020=float(sr(nv[ex20])),champ_sr_ex2020=float(sr(C[ex20])))
    json.dump(out,open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/panel_book_ex2020.json","w"),indent=2)

if __name__=="__main__":
    main()
