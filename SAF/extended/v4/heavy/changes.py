"""Audit how many values actually change. Reproduce worker row hashes with a CPU stencil."""
from run import *
from collections import defaultdict
def check():
    pin([12,13,14,15])
    refs={}
    with (H/'audit.csv').open() as fp:
        for r in csv.DictReader(fp):
            refs[r['case'],int(r['seed']),int(r['step'])]=r['worker_row_blake2b']
    raw=data()
    with (H/'value_changes.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(('case','seed','step','row','assigned_bytes','interior_bytes','changed_bytes','changed_pages','row_digest'))
        for case,(_,b,_,period,n) in CASES.items():
            for seed in SEEDS:
                state,keys=trace(raw,seed,case)
                ob=Inpaint(state)
                for t,k in enumerate(keys):
                    old=ob.images[k].copy();ob.update(k,n,'native')
                    h=digest(ob.images[k]);assert h==refs[case,seed,t]
                    d=old!=ob.images[k]
                    assert not d.reshape(-1,28,28)[:,:6,:].any()
                    w.writerow((case,seed,t,k,old.nbytes,b*16*16*4,int(d.sum())*4,d.reshape(-1,1024).any(axis=1).sum(),h))
if __name__=='__main__':check()