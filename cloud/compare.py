"""Matched comparisons for the two remote CPU paths. Python 3.10+, stdlib."""
from pathlib import Path
import json,sys,csv,itertools,statistics,math,hashlib
from collections import Counter,defaultdict
from check_results import read
med=statistics.median

def signed(delta):
    # Scale every tied average rank by two to keep subset sums integral.
    d=[v for v in delta if v]
    a=sorted(abs(x) for x in d)
    r=[a.index(abs(v))+1+len(a)-a[::-1].index(abs(v)) for v in d]
    obs=sum(w for w,x in zip(r,d) if x>0)
    cut=min(obs,sum(r)-obs)
    hist=Counter({0:1})
    for w in r:hist.update({k+w:v for k,v in hist.items()})
    return min(1.,2*sum(v for k,v in hist.items() if k<=cut)/2**len(d))

def pair(data):
    a,b=zip(*data)
    diff=[y-x for x,y in data]
    save=sorted(100*(y-x)/y for x,y in data)
    count=sum(x<y for x in a for y in b)+.5*sum(x==y for x in a for y in b)
    assert len(diff)==20
    return dict(median_candidate_ms=med(a)/1e6,median_reference_ms=med(b)/1e6,
        saving_pct=med(save),ci_lo=save[5],ci_hi=save[14],wins=sum(v>0 for v in diff),
        ties=diff.count(0),A12=count/400,p=signed(diff))

def output(folder,name,rows):
    with (folder/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def analyze(root,mode='ssh'):
    seedrows=[];out=[];paths=[];seq={};manifest=None
    for site,work in itertools.product(('near','far'),('maps','images')):
        path=root/(site+'-'+work)
        conf=json.loads((path/'run.json').read_text())
        transport,data,streams=read(path)
        assert conf['mode']==work and transport==mode
        for group,q in streams.items():assert seq.setdefault(group,q)==q
        if manifest is None:manifest=conf['worker']['manifest']
        assert manifest==conf['worker']['manifest']
        tab=list(csv.DictReader((path/'sessions.csv').open()))
        for group,info in data.items():
            selection=[r for r in tab if r['regime']==group]
            seeds=sorted(set(int(r['seed']) for r in selection))
            specs=sorted(set(r['spec'] for r in selection))
            arms=sorted(set(r['arm'] for r in selection))
            d=defaultdict(list)
            for r in selection:d[int(r['seed']),r['spec'],r['arm']].append(r)
            values={}
            for seed,arm in itertools.product(seeds,arms):
                def total(*cols):
                    return sum(med(sum(int(row[c]) for c in cols) for row in d[seed,spec,arm]) for spec in specs)
                row=dict(site=site,regime=group,seed=seed,arm=arm,ns=total('ns'),bytes=total('up','down'),
                    up=total('up'),down=total('down'),plan_ns=total('plan_ns'),worker_ns=total('worker_ns'))
                values[seed,arm]=row;seedrows.append(row)
            paths.append(dict(site=site,regime=group,sessions=info['sessions'],calls=info['calls'],
                    measured_bytes=info['total_bytes'],median_echo_ms=info['median_app_ping_ms'],startup_ms=conf['startup_ns']/1e6))
            a=info['candidate']
            for b in arms:
                if b==a:continue
                tt=pair([(values[s,a]['ns'],values[s,b]['ns']) for s in seeds])
                ref=info['comparison'][b]
                assert abs(ref['time_saving_pct']-tt['saving_pct'])<1E-6 and ref['wins']==tt['wins']
                out.append(dict(site=site,regime=group,candidate=a,reference=b,**tt,bytes_saved_pct=ref['bytes_saving_pct']))
    assert len(out)==24 and len(seedrows)==600
    hi=0.
    for i,r in enumerate(sorted(out,key=lambda z:z['p'])):
        hi=max(hi,r['p']*(len(out)-i));r['holm']=min(1.,hi)
    return out,seedrows,paths
if __name__=='__main__':
    assert __debug__ and signed([1]*20)==2**-19 and signed([0,-2,2])==1.0
    root=Path(sys.argv[1]);out,seedrows,paths=analyze(root)
    output(root,'paired',out);output(root,'seed',seedrows);output(root,'paths',paths)
    print('Verified',sum(z['sessions'] for z in paths),'sessions,',sum(z['calls'] for z in paths),'calls')
    for r in out:print(r['site'],r['regime'],r['reference'],*[round(r[k],5) for k in ('saving_pct','ci_lo','ci_hi','wins','holm')])

