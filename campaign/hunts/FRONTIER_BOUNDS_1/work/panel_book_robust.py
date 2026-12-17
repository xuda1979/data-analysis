"""
FRONTIER_BOUNDS_1 / part 6d - robustness audit of the panel vol-conditioner (PM)
BEFORE promoting: is the +0.374 faithful OOS dSR (a) stable across OOS sub-periods,
(b) robust across theta, (c) outside the null for multiple block sizes / more draws?

Report-only, reuses panel_book_verify machinery (cached base book).
"""
import sys, json, glob
import numpy as np, pandas as pd
sys.path.insert(0, "/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
import panel_book_verify as V
from panel_book_verify import (load_B, load_pinned_relw, base_book, apply_scale,
                               load_etf, sr, cagr, mdd, PANEL, CHAMP, IS_END,
                               G2_TOL, G3_SLACK)

ROOT="/home/david/software/data-analysis"

def main():
    B=load_B()
    champ=pd.read_csv(CHAMP,index_col=0,parse_dates=True)["ret"].astype(float)
    relw=load_pinned_relw(B)
    df,Wg=base_book(B,relw)
    idx=df.index; C=champ.reindex(idx).values
    ism=np.asarray(idx<IS_END); oos=~ism
    c_oos=sr(C[oos])

    rets={}
    for f in sorted(glob.glob(PANEL)):
        if f.endswith("coverage_report.json"): continue
        rets[f.split("/")[-1][:-5]]=load_etf(f).reindex(idx).astype(float)
    Rp=pd.concat(rets,axis=1).fillna(0.0).mean(axis=1)
    rv=(Rp.rolling(21).std().shift(1)*np.sqrt(252)).values
    rvp=np.where(np.isfinite(rv),rv,np.nanmedian(rv[ism]))
    vbar=float(np.nanmean(rvp[ism]))

    def scale_of(rvpath,th):
        vt=np.clip(vbar/rvpath,0.4,1.2); return 1.0+th*(vt-1.0)

    # ---- (b) theta robustness: faithful OOS dSR & give across theta ----
    print("THETA ROBUSTNESS (faithful book)")
    rows=[]
    for th in np.round(np.linspace(0,1,21),3):
        net,_,_=apply_scale(B,df,Wg,scale_of(rvp,th))
        nv=net.reindex(idx).values
        rows.append((th, sr(nv[oos])-c_oos, cagr(C)-cagr(nv)))
        print("  th=%.2f  OOS dSR %+.4f  give %.4fpp"%(th,rows[-1][1],rows[-1][2]*100))

    # ---- (a) sub-period stability at theta=0.5 ----
    th=0.5; net,_,_=apply_scale(B,df,Wg,scale_of(rvp,th)); nv=net.reindex(idx).values
    print("\nSUB-PERIOD STABILITY (theta=0.5)")
    periods=[("2017-2019","2017-01-01","2019-12-31"),("2020-2021","2020-01-01","2021-12-31"),
             ("2022-2023","2022-01-01","2023-12-31"),("2024-2026","2024-01-01","2026-12-31")]
    subd={}
    for name,a,b in periods:
        m=(idx>=pd.Timestamp(a))&(idx<=pd.Timestamp(b))
        cd=sr(nv[m])-sr(C[m]); subd[name]=cd
        print("  %s  PM SR %.4f  champ SR %.4f  dSR %+.4f  n=%d"
              %(name,sr(nv[m]),sr(C[m]),cd,int(m.sum())))
    # yearly dSR
    print("  yearly OOS dSR:")
    yrs=pd.Series(idx[oos]).dt.year.unique()
    for y in yrs:
        m=oos&(np.asarray(idx.year)==y)
        if m.sum()>20:
            print("    %d  dSR %+.4f"%(y,sr(nv[m])-sr(C[m])))

    # ---- (c) heavier null: block sizes x N draws, theta fixed 0.5 ----
    print("\nHEAVY NULL (theta=0.5)")
    rng=np.random.default_rng(7); n=len(rvp)
    nres={}
    for BLK in (5,21,63):
        nblk=int(np.ceil(n/BLK)); ds=[]
        for _ in range(400):
            order=rng.permutation(nblk)
            perm=np.concatenate([rvp[b*BLK:(b+1)*BLK] for b in order])[:n]
            nn,_,_=apply_scale(B,df,Wg,scale_of(perm,th))
            ds.append(sr(nn.reindex(idx).values[oos])-c_oos)
        ds=np.array(ds); obs=sr(nv[oos])-c_oos
        p=float((ds>=obs).mean())
        nres[BLK]=dict(mean=float(ds.mean()),p95=float(np.percentile(ds,95)),
                       max=float(ds.max()),p=p)
        print("  BLK=%2d N=400 mean %+.4f p95 %+.4f max %+.4f p=%.4f"
              %(BLK,ds.mean(),np.percentile(ds,95),ds.max(),p))

    json.dump(dict(theta_sweep=rows,subperiod=subd,null=nres,
                   obs_oos_dsr=sr(nv[oos])-c_oos),
              open(f"{ROOT}/campaign/hunts/FRONTIER_BOUNDS_1/work/panel_book_robust.json","w"),indent=2)
    print("\nwrote panel_book_robust.json")

if __name__=="__main__":
    main()
