"""Post hoc serialization-only study of second-level keys on a NetworkX graph."""
import csv,statistics,pickle,random
from benchmark import request,reconstruct,dump,check_equal,writecsv
from queries import SEEDS,N,HERE,analyze,records,streams
HOLDOUT=(83,97,103,109,127)

def edge_patch(o,a,args,seen):
    (path,mode),=records(a,o,args)
    assert [k for k,v in path]==['a','s','s'] and mode=='r'
    attr,u,v=[value for kind,value in path]
    key=attr,u,v
    if key in seen:return 'hit',None,None
    seen.add(key)
    return 'nested',type(o),(attr,u,v,getattr(o,attr)[u][v])

def rebuild(pkt,previous):
    kind,cls,data=pkt
    if kind!='nested':return reconstruct(pkt,previous)
    attr,u,v,value=data
    if previous is None:
        previous=object.__new__(cls);object.__setattr__(previous,attr,{})
    getattr(previous,attr).setdefault(u,{})[v]=value
    return previous
def run(seed):
    o,name,qs,_=next(s for s in streams(seed) if type(s[0]).__name__=='Graph')
    a=analyze(o,name)
    test=seed in HOLDOUT
    if not test:
        with (HERE/f'traces-{seed}.csv').open(encoding='utf8') as src:
            control={(r['variant'],int(r['call'])):int(r['up'])+int(r['down']) for r in csv.DictReader(src) if r['project']=='networkx'}
    row={'seed':seed,'new_seed':test,'distinct_nodes':len({u for u,v in qs}),'distinct_edges':len(set(qs))}
    for j,variant in enumerate(('FullCached','FieldsCached','PlanCached','NestedCached')):
        seen=set();p=None;total=0
        for i,args in enumerate(qs):
            pkt=edge_patch(o,a,args,seen) if variant=='NestedCached' else request(variant,o,a,args,seen)[0]
            # The integer code and reset flag occupy the same size as in the original wire format.
            body=dump((j,i==0,name,args,pkt))
            _,_,_,remote_args,patch=pickle.loads(body)
            p=rebuild(patch,p)
            answer=getattr(p,name)(*remote_args)
            assert check_equal(answer,getattr(o,name)(*args))
            count=16+len(body)+len(dump((True,answer)))
            if not test and variant!='NestedCached':assert count==control[variant,i]
            total+=count
        row[variant]=total
    return row
if __name__=='__main__':
    rows=[run(s) for s in (*SEEDS,*HOLDOUT)]
    writecsv(HERE/'nested.csv',rows)
    for h in [False,True]:
        group=[r for r in rows if r['new_seed']==h]
        for v in ('PlanCached','NestedCached'):
            scores=[r['FullCached']/r[v] for r in group]
            print('new seeds',h,v,statistics.median(scores),sum(s>1 for s in scores))

