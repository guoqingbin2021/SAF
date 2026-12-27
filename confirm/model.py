"""Run from experiment root. Retain timings for both sides of the simulator."""
import sys,os,csv,random,concurrent.futures as cf,time,psutil,multiprocessing as mp
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'SAF/extended/v3/correct'))
import region,apps,runtime as rt,footprint,analyze,numpy as np
ns=time.perf_counter_ns
old=rt._exec
def timed(*x):
    global kernel
    t=ns()
    try:return old(*x)
    finally:kernel+=ns()-t
rt._exec=timed
def start(q):
    psutil.Process().cpu_affinity([q.get()])
def measure(job):
    global kernel
    idx,seed=job
    cls=apps.APPS[idx]
    def make():return cls(np.random.default_rng(seed))
    ref=make()
    gold=[]
    for i in range(30):
        args=ref.client_step(i,np.random.default_rng([seed,i]))
        t=ns();ret=getattr(ref,cls.OFFLOAD)(*args);elapsed=ns()-t
        gold.append((ret,rt.digest(ref),elapsed))
    modes=analyze.BASE+['Revised','Immediate']
    random.Random(seed+idx*1000).shuffle(modes)
    results=[]
    for order,mode in enumerate(modes):
        obj=make()
        t=ns()
        if mode in ('Revised','Immediate'):
            session,_=region.create(cls,'v3')
            if mode=='Immediate':session.core.defer=False
        else:
            an=footprint.Analyzer(getattr(cls,cls.OFFLOAD)) if mode in ['FieldPrune','FieldDelta','Lazy'] else None
            session=rt.STRATEGIES[mode](cls,an)
        setup=ns()-t
        for i,(expected,digest,execution) in enumerate(gold):
            args=obj.client_step(i,np.random.default_rng([seed,i]))
            kernel=0
            t=ns();r=session.call(obj,args);wall=ns()-t
            logical=session.logical_digest(obj) if hasattr(session,'logical_digest') else rt.digest(obj)
            close=extra=0
            if i==29 and hasattr(session,'finish'):
                t=ns();extra=session.finish(obj);close=ns()-t
            ok=rt.deep_equal(expected,r.ret) and digest==logical and (i!=29 or rt.digest(obj)==digest)
            assert ok,(cls,seed,mode,i)
            results.append([cls.__name__,seed,mode,order,i,r.up,r.down+extra,r.rtt,execution,round(r.t_plan*1e9),wall,kernel,close,setup if i==0 else 0,int(ok),r.faults,int(r.fallback),getattr(session,'route','base'),digest])
    return results
if __name__=='__main__':
    q=mp.get_context('spawn').Queue()
    for k in (16,18,20,22,24,26):q.put(k)
    jobs=[(a,s) for a in range(len(apps.APPS)) for s in range(2001,2021)]
    random.Random(419).shuffle(jobs)
    with (D/'model.csv').open('w',newline='') as f,cf.ProcessPoolExecutor(6,initializer=start,initargs=(q,)) as ex:
        w=csv.writer(f)
        w.writerow('task seed mode order i up down rtt reference_ns plan_ns wall_ns kernel_ns close_ns setup_ns ok faults fallback route reference'.split())
        for j,res in enumerate(ex.map(measure,jobs)):
            w.writerows(res);f.flush()
            print(j,res[0][:2],flush=True)
