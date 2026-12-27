"""Separate planner, build, and object binding microbenchmarks.
Timing is outside tracemalloc. Measurements concern new Python allocations.
"""
import csv,time,sys,tracemalloc,statistics,random,ast
from pathlib import Path
import numpy as np
from check_indices import m,b
from lower import PageSelector
from joint import session,init
ns=time.perf_counter_ns
D=Path(__file__).resolve().parent
def check(f):
    tracemalloc.start()
    result=f()
    peak=tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    del result
    ts=[]
    for _ in range(5):
        t=ns();f();ts.append(ns()-t)
    return int(statistics.median(ts)),peak
def main():
    m.pin(28)
    rows=[]
    for seed in range(2001,2021):
        rng=np.random.default_rng(seed)
        for n in (2**12,2**16,2**20):
            # One 64-byte row. No trace allocation in the planner interval.
            obj=b.Fixture()
            obj.tally=np.zeros(1027,dtype='i8')
            obj.samples=np.zeros((n,8),dtype='i8')
            lay=m.Layout(m.schema(obj))
            guard=b.guard_for(b.Fixture.gather)
            sel=m.PageSelector(obj,guard,lay)
            bind,bindmem=check(lambda:m.bind(obj,lay))
            for k in (1,16,256,4096):
                a=rng.integers(-n,n,k)
                pages,_=sel(obj,(a,1),lay)
                assert set(pages)=={int(i)%n//64 for i in a}|{lay.bases['tally']}
                plan,mem=check(lambda:sel(obj,(a,1),lay))
                rows.append([seed,n,k,len(pages),plan,mem,bind,bindmem])
        print(seed,flush=True)
    with (D/'scale.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('seed rows indices pages select_ns select_peak bind_ns bind_peak'.split());w.writerows(rows)
    with (D/'build.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('seed mode setup_ns setup_peak'.split())
        for seed in range(2001,2021):
            x,_=session(seed)
            for mode in ('Joint','Hand','Logged','FullCache'):
                w.writerow([seed,mode,*check(lambda:init(x,mode))])
if __name__=='__main__':main()
