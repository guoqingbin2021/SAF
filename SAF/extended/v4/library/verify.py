"""Recheck the raw audit and timed sessions and produce paired summaries."""
from collections import defaultdict
from pathlib import Path
import csv, statistics, sys
from itertools import product

H=Path(__file__).resolve().parent/('pilot' if '--pilot' in sys.argv else 'results')
PILOT=H.name=='pilot'
seeds=(11,) if PILOT else (11,23,37,53,71)
methods=('SGDClassifier','MiniBatchKMeans')
thresholds=(22,) if PILOT else (22,0)
modes=('Local','Eager','Delta','Auto','Hand')
reps=range(-1,1 if PILOT else 3)
mean=statistics.mean

def write(name,rows):
    with (H/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
groups=defaultdict(list)
with (H/'calls.csv').open() as src:
    calls=list(csv.DictReader(src))
for row in calls:
    for k in row:
        if not (k in ('method','mode') or k.endswith('_sha')): row[k]=int(row[k])
    groups[row['method'],row['seed'],row['threshold'],row['repeat'],row['mode']].append(row)
assert len(calls)==len(seeds)*len(methods)*len(thresholds)*len(modes)*len(reps)*16
sessions=[]
for method,seed,th,rep,mode in product(methods,seeds,thresholds,reps,modes):
    rows=groups[method,seed,th,rep,mode]
    audit=groups[method,seed,th,-1,'Local']
    assert len(rows)==16
    for i,(r,g) in enumerate(zip(rows,audit),start=1):
        assert r['step']==i and r['ok']==r['self_return']==1
        assert r['peak']==g['peak']
        assert r['probe']==g['probe']==(r['peak']>=th)
        assert r['state_available']==(mode not in ('Auto','Hand') or i==16 or bool(r['probe']))
        assert r['prediction_sha']==g['prediction_sha']
        assert r['remote_sha']==(g['remote_sha'] if rep<0 else '')
        assert g['client_sha']==g['remote_sha'] and len(g['client_sha'])==64
        assert r['client_sha']==(g['client_sha'] if (i==16 or (rep<0 and r['state_available'])) else '')
        if mode=='Local':
            assert r['upload']==r['download']==0
        else:
            assert (r['first_estimator']>20_000_000)==(i==1)
            assert r['upload']>0 and r['download']>0
            if mode in ('Auto','Hand'):
                assert (r['download']>20_000_000)==bool(r['state_available'])
    if rep<0: continue
    def total(key):return sum(r[key] for r in rows)
    sessions.append(dict(method=method,seed=seed,threshold=th,repeat=rep,mode=mode,
        n_probes=total('probe'),state_arrivals=total('state_available') if mode!='Local' else 0,
        setup_us=total('setup_ns')/1000,estimator_B=total('first_estimator'),upload_B=total('upload'),
        reply_B=total('download'),duplex_B=total('upload')+total('download'),
        session_ms=(total('elapsed_ns')+total('setup_ns'))/1e6,
        warm_ms=sum(r['elapsed_ns'] for r in rows[1:])/1e6,
        kernel_ms=total('kernel_ns')/1e6,first_ms=rows[0]['elapsed_ns']/1e6,
        final_reply_B=rows[-1]['download']))
write('sessions.csv',sessions)
byseed={}
keys=tuple(sessions[0])[5:]
for m,t,seed,mode in product(methods,thresholds,seeds,modes):
    g=[r for r in sessions if r['method']==m and r['threshold']==t and r['seed']==seed and r['mode']==mode]
    assert len(g)==len(reps)-1
    byseed[m,t,seed,mode]=dict(method=m,seed=seed,threshold=t,mode=mode,**{k:mean(z[k] for z in g) for k in keys})
write('by_seed.csv',list(byseed.values()))
summary=[]
for m,t,mode in product(methods,thresholds,modes):
    tests=[byseed[m,t,s,mode] for s in seeds]
    a=[byseed[m,t,s,'Auto'] for s in seeds]
    r=dict(method=m,threshold=t,mode=mode,**{k:mean(z[k] for z in tests) for k in keys})
    d=[100*(1-z['session_ms']/b['session_ms']) for z,b in zip(a,tests)]
    r.update(auto_time_saving=100*(1-mean(z['session_ms'] for z in a)/r['session_ms']),
            min_seed_saving=min(d),max_seed_saving=max(d),auto_faster=sum(v>0 for v in d),
            auto_bytes_saving=100*(1-mean(z['duplex_B'] for z in a)/r['duplex_B']) if r['duplex_B'] else '')
    summary.append(r)
    print(m,t,mode,'  MB, ms, Auto time %, wins, bytes %:',
          *(round(v,3) if v!='' else 'NA' for v in [r['duplex_B']/1e6,r['session_ms'],r['auto_time_saving'],r['auto_faster'],r['auto_bytes_saving']]))
write('summary.csv',summary)
print('validated',len(calls),'steps including',sum(r['repeat']<0 for r in calls),'audit steps')
if not PILOT:
    with (H/'diagnostic.csv').open() as fp:
        tests=list(csv.DictReader(fp))
    assert len(tests)==160
    seen=set()
    for t in tests:
        k=(t['method'],int(t['seed']),int(t['step']))
        assert k not in seen
        seen.add(k)
        ref=groups[k[0],k[1],22,-1,'Local'][k[2]-1]
        assert t['expected_state']==ref['client_sha'] and t['expected_prediction']==ref['prediction_sha']
        assert int(t['client_missed_read'])==int(t['incorrect_state'])==(int(t['peak'])==22 and k[2]!=16)
        assert int(t['incorrect_labels'])==0 or int(t['incorrect_state'])==1
    print('Independent diagnostic matches the reference for all 160 steps.')
