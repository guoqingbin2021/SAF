"""Audit a complete paired block. No data acquisition or cloud connection."""
from pathlib import Path
import csv,hashlib,json,sys,statistics,math
from collections import defaultdict,Counter
def read(root):
    run=json.loads((root/'run.json').read_text())
    assert run['complete'] and run['scale']=='core'
    assert run['worker']['manifest']==run['client']['manifest']
    assert run['worker']['versions']==run['client']['versions']
    rows=list(csv.DictReader((root/'sessions.csv').open()))
    table=defaultdict(list)
    for r in rows:
        table[r['regime'],int(r['seed']),r['spec'],r['arm']].append(r)
    result={}
    expected=dict(repeat=(7101,5,256,'Old Auto Same All Local','Auto'),mixed=(7201,5,256,'Old Auto Switch ManualSwitch Local','Switch'),images=(7301,1,16,'Full Hand Now SAF Local','SAF'))
    phases=['repeat','mixed','images'] if run['mode']=='all' else ['repeat','mixed'] if run['mode']=='maps' else ['images']
    assert {k[0] for k in table}==set(phases)
    streams={}
    for stage in phases:
        first,number,calls,names,cand=expected[stage];arms=names.split()
        group=[r for r in rows if r['regime']==stage]
        assert len(group)==number*len(arms)*3*20
        specs=sorted(set(r['spec'] for r in group));assert len(specs)==number
        med=statistics.median
        totals=defaultdict(list); traces=[];pings=[]
        for seed in range(first,first+20):
            subs=[r for r in group if int(r['seed'])==seed]
            assert len(set(r['trace'] for r in subs))==1
            traces.append(subs[0]['trace']);pings.append(int(subs[0]['ping_ns'])/1e6)
            for spec in specs:
                for rep in range(3):
                    order=[int(r['order']) for r in subs if r['spec']==spec and int(r['rep'])==rep]
                    assert sorted(order)==list(range(len(arms)))
            for arm in arms:
                vals=0;traffic=0
                for spec in specs:
                    q=table[stage,seed,spec,arm]
                    assert len(q)==3 and {int(r['rep']) for r in q}=={0,1,2}
                    assert all(int(r['ns'])>0 and int(r['calls'])==calls for r in q)
                    assert all((int(r['up'])==int(r['down'])==0) == (arm=='Local') for r in q)
                    vals+=med([int(r['ns']) for r in q]);traffic+=med([int(r['up'])+int(r['down']) for r in q])
                totals[arm].append((vals,traffic))
        assert len(set(traces))==20;streams[stage]=traces
        comp={}
        for arm in sorted(set(arms)-{cand}):
            t=[100*(1-x[0]/y[0]) for x,y in zip(totals[cand],totals[arm])]
            b=[100*(1-x[1]/y[1]) for x,y in zip(totals[cand],totals[arm]) if y[1]]
            comp[arm]=dict(wins=sum(v>0 for v in t),time_saving_pct=med(t),pointwise=[sorted(t)[5],sorted(t)[14]],bytes_saving_pct=med(b) if b else None)
        result[stage]=dict(sessions=len(group),streams=len(traces),calls=sum(int(r['calls']) for r in group),
           total_bytes=sum(int(r['up'])+int(r['down']) for r in group),median_app_ping_ms=med(pings),candidate=cand,comparison=comp)
    return run['transport'],result,streams
if __name__=='__main__':
    reference={}
    for folder in sys.argv[1:]:
        name,data,streams=read(Path(folder))
        for k,t in streams.items():assert reference.setdefault(k,t)==t
        print(name,sum(z['sessions'] for z in data.values()),sum(z['calls'] for z in data.values()),sum(z['total_bytes'] for z in data.values()))
        print(json.dumps(data,indent=2))

