"""Check 270 image and 120 estimator sessions, recompute six summary tables."""
from pathlib import Path
from hashlib import sha256
import pandas as pd
import numpy as np
import json
P=Path(__file__).resolve().parent
S=P.parents[1];V=S/'v4'
links={1000:1,300:10,200:20,100:30,0:0}
seeds={11,23,37,53,71}
def save(t,f):
    t.to_csv(P/f,index=False,float_format='%.9f')
def image():
    m=json.loads((P/'images.json').read_text())
    assert sha256((V/'heavy'/'kernel.py').read_bytes()).hexdigest()==m['kernel']
    assert m['client']==[1] and m['worker']==[8,9,10,11]
    d=pd.read_csv(P/'images.csv')
    i=['jobs','seed','rep','method','mbps']
    assert len(d)==4320 and set(d.seed)==seeds and set(d.jobs)=={2,3} and set(d.rep)=={0,1,2}
    assert d.groupby(i).size().eq(16).all() and d.groupby(i).step.nunique().eq(16).all()
    assert d.groupby(i[:3]).position.nunique().eq(9).all() and d.groupby(i).position.nunique().eq(1).all()
    assert set(zip(d.method,d.mbps))=={('Local',0)}|{(k,b) for k in ('Row','Tile') for b in [1000,300,200,100]}
    assert d.rtt.eq(d.mbps.map(links)).all() and d.setup_ns[d.step!=0].eq(0).all()
    z=d.method.eq('Local');t=d.method.eq('Tile')
    need=np.where(z,0,4096*(np.isin(d.step,[0,8])*np.where(t,324,784)+(d.step%4==3)*np.where(t,256,784)))
    assert d.payload.eq(need).all()
    assert (d.up+d.down>=need).all() and d.wait_ns.eq(np.rint(d.rtt*1e6+8000.0*need/d.mbps.clip(lower=1))).all()
    assert (d.actual_ns<=d.elapsed_ns).all() and d.actual_ns.eq(0).eq(z).all()
    ref=pd.read_csv(V/'heavy/resident-calls.csv').query("case=='deep' and method=='Jit4' and rep==0")
    audit=pd.read_csv(V/'heavy/resident-audit.csv').query("case=='deep' and method=='Jit4'")
    x=d.merge(ref[['seed','step','row','result','preview']],on=['seed','step','row'],how='left',suffixes=['','_ref'],validate='many_to_one')
    x=x.merge(audit[['seed','step','worker_row_blake2b','final_full_blake2b']],on=['seed','step'],validate='many_to_one')
    assert len(x)==4320 and x.value.eq(x.result).all() and x.preview.fillna(-1).eq(x.preview_ref.fillna(-1)).all()
    for c,cr,w in [('preview_hash','worker_row_blake2b',x.step%4==3),('final_hash','final_full_blake2b',x.step==15)]:
        assert x[c].notna().eq(w).all() and x.loc[w,c].eq(x.loc[w,cr]).all()
    d['ms']=(d.elapsed_ns+d.setup_ns)/1e6
    d['requested_ms']=d.wait_ns/1e6;d['sleep_ms']=d.actual_ns/1e6
    d['bytes']=d.up+d.down
    a=d.groupby(i)[['ms','requested_ms','sleep_ms','payload','bytes']].sum().reset_index()
    b=a.groupby(['jobs','seed','method','mbps']).median(numeric_only=True).drop(columns='rep').reset_index()
    b=b.merge(b.loc[b.method.eq('Local'),['jobs','seed','ms']].rename(columns={'ms':'local_ms'}),on=['jobs','seed'],validate='many_to_one')
    b['saving']=100*(1-b.ms/b.local_ms);b['speed']=b.local_ms/b.ms
    r=[]
    for (jobs,rate),sub in b[b.mbps>0].groupby(['jobs','mbps']):
        group=lambda name:sub[sub.method.eq(name)].set_index('seed').sort_index()
        row=group('Row');tile=group('Tile')
        assert len(tile)==len(row)==5
        dct=dict(jobs=jobs,mbps=rate,rtt=links[rate],share=d[d.jobs==jobs].drop_duplicates('seed').cpu_share.median(),
                 local=row.local_ms.median(),tile_vs_row=100*(1-tile.ms/row.ms).median(),finer_wins=(tile.ms<row.ms).sum())
        for tag,subg in [('row',row),('tile',tile)]:
            for metric in ['ms','requested_ms','sleep_ms','bytes','payload','saving','speed']:
                dct[tag+'_'+metric]=subg[metric].median()
            dct[tag+'_wins']=(subg.ms<subg.local_ms).sum()
            for k in ['min','max']:dct[tag+'_'+k]=getattr(subg.speed,k)()
        r.append(dct)
    c=pd.DataFrame(r)
    for f,frame in zip(['sessions','seeds','summary'],[a,b,c]):save(frame,'image_'+f+'.csv')
    print(c[['jobs','share','mbps','local','row_ms','row_wins','row_speed','tile_ms','tile_wins','tile_speed','tile_vs_row','finer_wins','row_bytes','tile_bytes']].round(3).to_string(index=False))
def train():
    items=[]
    for name in ('SGDClassifier','MiniBatchKMeans'):
        m=json.loads((P/(name+'.json')).read_text())
        assert m['units']==39 and m['client']!=m['worker'] and set(m['pools'])=={1}
        for f,h in m['versions'].items():assert sha256((S/f).read_bytes()).hexdigest()==h
        a=pd.read_csv(P/(name+'.csv'));assert a.method.eq(name).all()
        items.append(a)
    d=pd.concat(items,ignore_index=True)
    i=['method','seed','repeat','arm']
    assert len(d)==1920 and set(d.seed)==seeds and set(d.repeat)=={0,1,2} and set(d.arm)=={'Local','L300','L200','L100'}
    assert d.groupby(i).size().eq(16).all() and d.groupby(i).step.nunique().eq(16).all()
    assert d.groupby(i[:3]).position.nunique().eq(4).all() and d.groupby(i).position.nunique().eq(1).all()
    assert d.ok.eq(1).all() and d.threshold.eq(22).all() and d.self_return.eq(1).all() and d.units.eq(39).all()
    d['rate']=d.arm.map({'Local':0,'L300':300,'L200':200,'L100':100})
    d['bytes']=d.upload+d.download
    assert d.wait_ns.eq(np.rint(d.rate.map(links)*1e6+8000*d.bytes/d.rate.clip(lower=1))).all()
    assert (d.elapsed_ns>=d.wall_wait_ns).all() and d.wall_wait_ns.eq(0).eq(d.rate.eq(0)).all()
    assert d['mode'].eq(np.where(d.rate.eq(0),'Local','Auto')).all()
    t=pd.read_csv(V/'library/results/calls.csv')
    k=['method','seed','step']
    x=d.merge(t[(t['mode']=='Local')&(t.repeat==-1)&(t.threshold==22)],on=k,validate='many_to_one',suffixes=['','_ref'])
    assert len(x)==len(d) and d.client_sha.notna().eq(d.step.eq(16)).all()
    for c in ['peak','probe','prediction_sha']:assert x[c].eq(x[c+'_ref']).all()
    assert x[x.step==16].eval('client_sha==client_sha_ref').all()
    x=d.merge(t[(t.repeat==0)&(t.threshold==22)],on=k+['mode'],validate='many_to_one',suffixes=['','_ref'])
    assert len(x)==len(d)
    for c in ['upload','download','first_estimator','state_available']:assert x[c].eq(x[c+'_ref']).all()
    d['ms']=(d.elapsed_ns+d.setup_ns)/1e6
    d['requested_ms']=d.wait_ns/1e6;d['sleep_ms']=d.wall_wait_ns/1e6
    a=d.groupby(i)[['ms','requested_ms','sleep_ms','bytes']].sum().reset_index()
    b=a.groupby(['method','seed','arm']).mean(numeric_only=True).drop(columns='repeat').reset_index()
    b=b.merge(b.loc[b.arm.eq('Local'),['method','seed','ms']].rename(columns={'ms':'local_ms'}),on=['method','seed'],validate='many_to_one')
    r=[]
    for (method,arm),u in b[b.arm.ne('Local')].groupby(['method','arm']):
        assert len(u)==5
        r.append(dict(method=method,arm=arm,local_ms=u.local_ms.mean(),remote_ms=u.ms.mean(),wait_ms=u.requested_ms.mean(),actual_ms=u.sleep_ms.mean(),bytes=u.bytes.mean(),wins=(u.ms<u.local_ms).sum(),lower_bound_wins=(u.requested_ms<u.local_ms).sum(),ratio=u.ms.mean()/u.local_ms.mean()))
    c=pd.DataFrame(r)
    for f,frame in zip(['sessions','seeds','summary'],[a,b,c]):save(frame,'train_'+f+'.csv')
    print(c.round(3).to_string(index=False))
if __name__=='__main__':
    image();train()
