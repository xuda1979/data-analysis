"""Paired block inference on a fixed retrospective family, conditional on selection."""
import json

import numpy as np
import pandas as pd
from .. import champion_etf as e

PICK = "guard_cash_combo"


def resample(data,block,nrep=5000):
    n=len(data)
    rate=e.cash_rates(data.index).to_numpy()
    excess=data.to_numpy()-rate[:,None]
    looks=[data.columns.get_loc(x) for x in ('reference','ridge',PICK)]
    challenger=looks[2]
    comparison=looks[1]
    pool=np.arange(3,excess.shape[1])
    actual=excess.mean(0)*np.sqrt(252)/excess.std(0,ddof=1)
    if list(data.columns[:3]) != ['reference','dollar','ridge']:
        raise ValueError('Incorrect controls')
    if len(pool) != 51:
        raise ValueError("Incomplete search family")
    rng=np.random.default_rng(20261225)
    # Circular-block sums for exact repeated SR calculations on all alternatives.
    moments=np.column_stack([excess,excess**2])
    cumulative=np.vstack([np.zeros(moments.shape[1]),np.vstack([moments,moments[:block]]).cumsum(0)])
    full=cumulative[block:block+n]-cumulative[:n]
    fullcount,last=divmod(n,block)
    logret=np.log1p(data.to_numpy()[:,looks])
    years=(data.index[-1]-data.index[0]).days/365.25
    draws=[]
    for start in range(0,nrep,100):
        size=min(nrep-start,100)
        pos=rng.integers(0,n,(size,fullcount+int(last!=0)))
        stats=full[pos[:,:fullcount]].sum(axis=1)
        if last:
            stats+=cumulative[pos[:,-1]+last]-cumulative[pos[:,-1]]
        mean,sq=np.split(stats/n,2,axis=1)
        sr=mean*np.sqrt(252)/np.sqrt((sq-mean*mean)*n/(n-1))
        ids=((pos[:,:,None]+np.arange(block))%n).reshape(size,-1)[:,:n]
        if start==0:
            # Cross-check optimized moments against direct resampling.
            direct=excess[ids[:2]]
            np.testing.assert_allclose(sr[:2],direct.mean(1)*np.sqrt(252)/direct.std(1,ddof=1),
                                       atol=1e-11,rtol=0)
        z=logret[ids].cumsum(axis=1)
        gains=np.expm1(z[:,-1]/years)
        risks=-np.expm1((z-np.maximum.accumulate(z,axis=1).clip(min=0)).min(axis=1))
        draws.append((sr,gains,risks))
    boot,gains,risks=[np.vstack(parts) for parts in zip(*draws)]
    diff=boot[:,pool]-boot[:,[comparison]]
    observed=actual[pool]-actual[comparison]
    sigma=diff.std(0,ddof=1)
    centered=(diff-observed)/sigma
    j=list(pool).index(challenger)
    max_t=np.abs(centered).max(axis=1)
    margin=np.quantile(max_t,.95)*sigma[j]
    def ci(x):
        return np.quantile(x,[.025,.975]).tolist()
    out={'samples':nrep,'block':block,'family_size':len(pool),
         'candidate_excess_sharpe':ci(boot[:,challenger]),
         'simultaneous_95pct_delta_SR_vs_Ridge':[
             float(observed[j]-margin),float(observed[j]+margin)],
         'adjusted_two_sided_p_vs_Ridge':float(
             (1+np.sum(max_t>=abs(observed[j]/sigma[j])))/(nrep+1))}
    for i,label in enumerate(['reference','ridge']):
        out[label]={'CAGR_gain':ci(gains[:,2]-gains[:,i]),
                    'DD_reduction':ci(risks[:,i]-risks[:,2]),
                    'excess_SR_gain':ci(boot[:,challenger]-boot[:,looks[i]])}
    return out


def intervals(data, path):
    result = [resample(data, block) for block in (21, 63)]
    path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
