"""Differential selector validation. Invalid inputs run locally in switch.py."""
import sys, json, collections
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'SAF/extended/v3/live'))
import boundary as b, lower_before as old, numpy as np
m=b.m
def fixture(n,t):
    o=b.Fixture()
    o.samples=np.arange(n,dtype=np.int64).reshape(n,1)
    o.tally=np.zeros(t,dtype=np.int64)
    lay=m.Layout(m.schema(o))
    guard=b.guard_for(b.Fixture.gather)
    assert not guard.fallback
    return o,lay,guard
def run():
    o,l,g=fixture(1024,1027)
    report={}
    for tag,cls in [('old',old.PageSelector),('new',m.PageSelector)]:
        history=[]
        for r,s in [(True,1),(1,True),(np.uint64(775),1),(np.array([0,1024]),1)]:
            o.tally.fill(0)
            try:pred=cls(o,g,l)(o,(r,s),l)
            except Exception as e:pred=type(e).__name__
            try:
                o.gather(r,s)
                truth=[sorted(b.expected_pages(o.samples,r,0)),int(o.tally.sum())]
            except Exception as e:truth=type(e).__name__
            history.append(dict(args=repr((r,s)),selection=pred,observed=truth))
        report[tag]=history
    assert 1 not in report['old'][0]['selection'][0] and report['old'][1]['observed'][1]==1027
    assert report['old'][2]['selection']=='TypeError'
    counts=collections.Counter()
    for n,t in [(5,7),(1024,7),(1024,1027),(5,1027)]:
        o,l,g=fixture(n,t)
        rows=[0,-1,np.int64(-n),np.uint64(n-1),np.uint16(1),np.int8(1),np.array([1,-1,-1]),np.array([],dtype=np.uint64),np.array([n-1,1],dtype=np.uint64)]
        bad=[True,False,np.bool_(True),np.array(1),np.array(True),1.,np.timedelta64(1,'D'),np.array([True]),np.array([[1]]),n,-n-1,np.array([0,n]),np.array([-n-1,0]),np.array([2**64-1],dtype='u8'),np.uint64(2**64-1)]
        for cls in [m.PageSelector,b.t.FastGather]:
            p=cls(o,g,l)
            for r in rows:
                for k in [-t,0,np.int8(-1),np.uint64(t-1)]:
                    pages,w=p(o,(r,k),l)
                    assert b.expected_pages(o.samples,r,l.bases['samples'])|b.expected_pages(o.tally,k,l.bases['tally'])<=set(pages)
                    assert w==[('tally',int(k)%t)]
                    counts['valid']+=1
            for r in bad:counts['rejected']+=b.check_rejection(p,o,(r,1),l)
            for k in [True,False,np.bool_(False),np.array(1),np.array([1]),np.float32(1),np.timedelta64(1,'D'),-t-1,t,np.uint64(2**64-1)]:
                counts['rejected']+=b.check_rejection(p,o,(1,k),l)
            intervals=cls(o,b.guard_for(b.Fixture.interval),l)
            for left in [True,np.array(1),1.5]:counts['rejected']+=b.check_rejection(intervals,o,(left,2,1),l)
    report['edge']=dict(counts)
    report['seeds']={s:b.run(s) for s in range(2001,2021)}
    report['total']=dict(sum((collections.Counter(z) for z in report['seeds'].values()),collections.Counter()))
    report['threshold']=b.threshold()
    report['negative']=b.negative_controls()
    print(report['old'],report['new'],counts,report['total'])
    (D/'indices.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':run()
