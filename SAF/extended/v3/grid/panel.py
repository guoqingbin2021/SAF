"""Controlled page-set simulation and an independent LRU implementation check."""
from pathlib import Path
from collections import OrderedDict
import csv,json,os,itertools
import numpy as np
from numba import njit
HERE=Path(__file__).resolve().parent
SIZES=[100,400,1600]
READ=[1,5,10,25,50,75,100]
EDIT=[0,1,10,50,100]
REUSE=[0,50,90,100]
BUDGET=[5,25,100]
LENS=[1,5,10,20,50,100,500]
@njit(cache=False)
def simulate(n,r,w,shift,cap,starts,mut):
    # Pages in circular order. Local writes advance versions even if content may repeat.
    nxt=np.full(n,-1,np.int64); prev=nxt.copy()
    versions=np.zeros(n,np.int64); remote=nxt.copy()
    first=last=-1
    sz=0
    stats=np.zeros((len(mut),5),np.int64)
    for t in range(len(mut)):
        for i in range(w):
            versions[(mut[t]+i)%n]+=1
        stats[t,0]=n if t==0 else w
        stats[t,1]=r
        for j in range(r):
            p=(starts[t]+j)%n
            if remote[p]<0:
                stats[t,2]+=1
                if sz==cap:
                    old=first
                    first=nxt[old]
                    if first>=0:prev[first]=-1
                    else:last=-1
                    remote[old]=-1
                else:sz+=1
            else:
                if remote[p]!=versions[p]:stats[t,3]+=1
                l=prev[p]; h=nxt[p]
                if l>=0:nxt[l]=h
                else:first=h
                if h>=0:prev[h]=l
                else:last=l
            remote[p]=versions[p]
            prev[p]=last
            nxt[p]=-1
            if last>=0:nxt[last]=p
            else:first=p
            last=p
        stats[t,4]=sz
    return stats
def reference(n,r,w,cap,starts,mut):
    lru=OrderedDict();v=[0]*n;out=[]
    for t,(s,u) in enumerate(zip(starts,mut)):
        for i in range(w):v[(u+i)%n]+=1
        miss=stale=0
        for j in range(r):
            p=(s+j)%n
            if p not in lru:miss+=1
            elif lru[p]!=v[p]:stale+=1
            lru[p]=v[p]; lru.move_to_end(p)
            if len(lru)>cap:lru.popitem(last=False)
        out.append([n if t==0 else w,r,miss,stale,len(lru)])
    return out
def main():
    trials=verified=0
    rng=np.random.default_rng(581)
    for _ in range(120):
        n=int(rng.integers(20,150))
        r,w,cap=rng.integers(1,n+1,3)
        s,m=rng.integers(0,n,(2,40))
        assert np.array_equal(simulate(n,r,w,0,cap,s,m),reference(n,r,w,cap,s,m))
        verified+=1
    with (HERE/'prefix.csv').open('w',newline='') as f:
        log=csv.writer(f)
        log.writerow('pages read_pct edit_pct overlap_target overlap_real cap_pct seed calls dense_pages fresh_pages missing_pages stale_pages select_pages'.split())
        for n,read,write,overlap,seed in itertools.product(SIZES,READ,EDIT,REUSE,range(5)):
            r=n*read//100; w=n*write//100
            step=min(round(r*(1-overlap/100)),n-r)
            # Exact circular shift subject to integer and pigeonhole bounds.
            rng=np.random.default_rng(np.random.SeedSequence([seed,n]))
            s=(rng.integers(n)+np.r_[0,np.cumsum(rng.choice([-1,1],size=499))*step])%n
            m=rng.integers(0,n,500)
            for budget in BUDGET:
                cap=n*budget//100
                y=simulate(n,r,w,step,cap,s,m)
                assert (y[:,2:4].sum(axis=1)<=r).all() and (y[:,4]<=cap).all()
                counts=y.cumsum(axis=0)
                for t in LENS:
                    dense,allread,miss,stale,sz=counts[t-1]
                    assert budget<100 or miss+stale<=dense
                    log.writerow([n,read,write,overlap,round(1-step/r,8),budget,seed,t,dense,allread,miss,stale,miss+stale])
                trials+=1
    print(trials,'session/configurations;',trials*len(LENS),'prefixes;',verified,'reference traces')
if __name__=='__main__':main()

