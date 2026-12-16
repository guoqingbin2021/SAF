"""Offline matrix-only upper bound: exact changed 4 KiB pages, no metadata."""
from mutable import (ROOT,psutil,data,SEEDS,METHODS,prepare,update,matrix,digest,np,
                     pack,pickle,PAGE,L,os,csv)
import statistics
def difference(before,after):
    n=before.nbytes
    changed=(before.view('u1').ravel()!=after.view('u1').ravel())
    starts=np.arange(0,n,PAGE)
    pages=np.add.reduceat(changed,starts)>0
    return int(np.minimum(PAGE,n-starts)[pages].sum())
def replay():
    psutil.Process().cpu_affinity([int(os.environ.get('MUTABLE_CHECK_CPU','24'))])
    x,y=data()
    rows=[]
    with (ROOT/'results'/'diagnostic.csv').open() as fp:
        ref={(r['method'],int(r['seed']),int(r['step'])):r for r in csv.DictReader(fp)}
    for s in SEEDS:
        for method in METHODS:
            m,batches,probe=prepare(x,y,s,method)
            m=pickle.loads(pack(m))
            immediate=matrix(m).copy()
            delayed=immediate.copy()
            for step,(args,yb) in enumerate(batches,1):
                peak=int(np.bincount(yb,minlength=20).max())
                assert update(m,args)
                assert digest(m)==ref[method,s,step]['expected_state']
                a=matrix(m)
                initial=a.nbytes if step==1 else 0
                eager=difference(immediate,a)
                immediate[:]=a
                check=peak>=22 or step==L
                auto=difference(delayed,a) if check else 0
                if check: delayed[:]=a
                if step==L: assert np.array_equal(delayed.view('u1'),a.view('u1'))
                rows.append(dict(method=method,seed=s,step=step,sync=int(check),initial_B=initial,
                    immediate_B=eager,delayed_B=auto,immediate_duplex_B=initial+eager,
                    delayed_duplex_B=initial+auto,
                    force_full_immediate_B=initial+(a.nbytes if step==L else eager),
                    force_full_delayed_B=initial+(a.nbytes if step==L else auto)))
    def write(name,items):
        with (ROOT/'results'/name).open('w',newline='') as fp:
            w=csv.DictWriter(fp,fieldnames=list(items[0]));w.writeheader();w.writerows(items)
    write('ideal_pages.csv',rows)
    totals=[]
    keys=list(rows[0])[4:]
    for m in METHODS:
        for s in SEEDS:
            g=[r for r in rows if r['method']==m and r['seed']==s]
            totals.append(dict(method=m,seed=s,**{k:sum(r[k] for r in g) for k in keys}))
        t=[r for r in totals if r['method']==m]
        f={k:statistics.mean(z[k] for z in t) for k in keys}
        print(m,f,'savings',100*(1-f['delayed_duplex_B']/f['immediate_duplex_B']),
              100*(1-f['force_full_delayed_B']/f['force_full_immediate_B']),flush=True)
    write('ideal_sessions.csv',totals)
if __name__=='__main__': replay()
