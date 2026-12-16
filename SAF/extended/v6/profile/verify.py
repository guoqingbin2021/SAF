"""Rebuild all profile summaries using only the recorded CSV and JSON files."""
from pathlib import Path
import json,hashlib
import pandas as pd
import numpy as np
H=Path(__file__).resolve().parent
BASE=H.parents[1]
F=H/'results'
V4=BASE/'v4'/'library'/'results'
methods=['SGDClassifier','MiniBatchKMeans']
seeds=[11,23,37,53,71]
units=[0,39]
arms=['Local','Auto','View']
key=['method','units','seed','repeat','arm']
blocks=[]
meta=[]
def write(df,n):
    df.to_csv(F/(n+'.csv'),index=False,float_format='%.9f')
for method in methods:
    for u in units:
        stem=f'{method}-{u}'
        q=json.loads((F/(stem+'.json')).read_text())
        assert q['units']==u and q['method']==method and q['seeds']==seeds
        assert set(q['arms'])==set(arms)
        assert q['sklearn']=='1.4.2' and q['numpy']=='1.26.4' and q['scipy']=='1.13.1'
        assert q['logicals']==32 and len(q['client'])==len(q['worker'])==1 and q['client']!=q['worker']
        assert all(p['num_threads']==1 for p in q['pools'])
        for f,v in q['versions'].items():
            assert hashlib.sha256((BASE/f).read_bytes()).hexdigest()==v,f
        meta.append(dict(method=method,units=u,client=q['client'][0],worker=q['worker'][0],
                         before=q['before']['cpu_fraction'],after=q['after']['cpu_fraction']))
        for raw,audit in [(stem,False),(stem+'-audit',True)]:
            tmp=pd.read_csv(F/(raw+'.csv'))
            assert tmp['units'].eq(u).all() and tmp.method.eq(method).all()
            assert set(tmp.repeat)==({-1} if audit else {0,1,2})
            assert set(tmp.arm)==set(arms) and set(tmp.seed)==set(seeds)
            blocks.append(tmp)
d=pd.concat(blocks,ignore_index=True)
d['audit']=d['repeat'].eq(-1)
cal=pd.DataFrame(meta)
assert cal.groupby('method').client.nunique().eq(1).all() and cal.groupby('method').worker.nunique().eq(1).all()
write(cal,'calibration')
assert len(d)==3840 and d.audit.sum()==960
assert not d.duplicated(key+['step']).any()
assert d.groupby(key).size().eq(16).all() and d.step.between(1,16).all()
assert d.groupby(key).position.nunique().eq(1).all()
assert d.groupby(key[:-1]).position.nunique().eq(3).all() and d.position.between(0,2).all()
islocal=d.arm.eq('Local')
assert d.identity.eq(1).all() and d.probe.eq(d.peak>=22).all()
assert d.fetch.eq(d.probe.eq(1) | d.step.eq(16) | islocal).all()
assert d.model_payload.gt(0).eq(d.fetch.eq(1)&~islocal).all()
assert d.first_estimator.gt(0).eq(d.step.eq(1)&~islocal).all()
assert d.state_sha.notna().eq(d.step.eq(16) | d.audit & d.fetch.eq(1)).all()
assert d.pred_sha.notna().all()
components=['decision','encode','send','header','receive','decode','local','predict']
assert d[[c+'_ns' for c in components]].sum(axis=1).eq(d.elapsed_ns).all()
assert d[[c for c in d.columns if c.endswith('_ns')]].min().min()>=0
assert d.loc[d.step>1,'setup_ns'].eq(0).all() and d.local_ns.gt(0).eq(islocal).all()
assert d.loc[islocal,['encode_ns','send_ns','header_ns','receive_ns','decode_ns','upload','download']].eq(0).all().all()
assert d.loc[~islocal,['upload','download']].gt(0).all().all()
# Independent original reference for every prediction and available client state.
orig=pd.read_csv(V4/'calls.csv')
truth=orig[(orig['mode']=='Local')&(orig['repeat']==-1)&(orig.threshold==22)]
paired=d.merge(truth[['method','seed','step','client_sha','prediction_sha','peak','probe']],
               on=['method','seed','step'],validate='many_to_one',suffixes=['','_old'])
assert len(paired)==len(d)
assert paired.pred_sha.eq(paired.prediction_sha).all() and paired.peak.eq(paired.peak_old).all() and paired.probe.eq(paired.probe_old).all()
assert paired.state_sha.eq(paired.client_sha)[paired.state_sha.notna()].all()
# Auto must match the V4 wire. View differs only by a constant per transmitted estimator.
old=orig[(orig['mode']=='Auto')&(orig['repeat']==0)&(orig.threshold==22)]
r=d[~islocal].merge(old[['method','seed','step','first_estimator','upload','download','state_available']],
                   on=['method','seed','step'],validate='many_to_one',suffixes=['','_old'])
assert len(r)==2560 and r.fetch.eq(r.state_available).all()
for col,b in [('first_estimator',r.step.eq(1)),('upload',r.step.eq(1)),('download',r.fetch.eq(1))]:
    z=r[col+'_old']-r[col]
    assert z.eq(np.where(b & r.arm.eq('View'),14,0)).all(),(col,z.value_counts())
assert (r.download-r.model_payload).eq(33).all()
d=d[~d.audit].copy()
d['session_ms']=(d.elapsed_ns+d.setup_ns)/1e6
for c in ['setup',*components,'cpu','kernel']:d[c+'_ms']=d[c+'_ns']/1e6
d['duplex_bytes']=d.upload+d.download
d['model_frames']=d.first_estimator.gt(0).astype(int)+d.model_payload.gt(0).astype(int)
d['predictions']=d.probe
cols=[c for c in d.columns if c.endswith('_ms')]+['duplex_bytes','model_frames','predictions']
a=d.groupby(key)[cols].sum()
b=a.groupby(level=['method','units','seed','arm']).mean()
med=a.groupby(level=['method','units','seed','arm']).median()
s=b.groupby(level=['method','units','arm']).mean()
assert np.allclose(s[['setup_ms']+[c+'_ms' for c in components]].sum(axis=1),s.session_ms)
write(a.reset_index(),'sessions')
write(b.reset_index(),'seeds')
write(s.reset_index(),'summary')
t=[]
for meth in methods:
    for u in units:
        x=b.loc[meth,u].session_ms.unstack()
        y=med.loc[meth,u].session_ms.unstack()
        for test,base in [('View','Auto'),('Auto','Local'),('View','Local')]:
            pct=100*(1-x[test]/x[base])
            t.append(dict(method=meth,units=u,test=test,baseline=base,mean_reduction_pct=100*(1-x[test].mean()/x[base].mean()),
                         wins=(pct>0).sum(),minimum_pct=pct.min(),maximum_pct=pct.max(),
                         median_wins=(y[test]<y[base]).sum(),median_reduction_pct=100*(1-y[test].mean()/y[base].mean())))
g=pd.DataFrame(t)
write(g,'contrasts')
r=(s.xs(39,level='units')-s.xs(0,level='units')).copy()
for c in ['setup']+components:r[c+'_share_pct']=100*r[c+'_ms']/r.session_ms
write(r.reset_index(),'growth')
print('Probe shares',cal.round(4).to_string(index=False))
print(s.round(3).to_string())
print(g.round(3).to_string(index=False))
print(r.round(2).to_string())
print('Verified',len(d),'timed calls,',len(a),'sessions and 960 separate replay steps.')
