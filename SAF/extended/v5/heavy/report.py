"""Validate the full endpoint experiment against the original V4 records, then aggregate."""
from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd
H=Path(__file__).resolve().parent
P=H.parents[1]/'v4'/'heavy'
meta=json.loads((H/'meta.json').read_text())
for name,digest in meta['sha256'].items():
    f=H/name if (H/name).exists() else P/name
    assert hashlib.sha256(f.read_bytes()).hexdigest()==digest,name
d=pd.read_csv(H/'calls.csv')
c=pd.read_csv(H/'calibration.csv')
assert c.shape[0]==25 and not c.duplicated(['seed','sharing']).any()
assert d.shape[0]==9600 and set(d.seed)=={11,23,37,53,71} and sorted(d.sharing.unique())==[0,1,2,3,4]
assert (d[d.method=='Jit4'].sharing==0).all() and (d[d.method=='Jit1'].sharing!=0).all()
d['arm']=np.where(d.method.isin(['Jit4','Jit1']),'Local',np.where((d.method=='SAF')&(d.gbps==0),'SAFloop',d.method))
idx=['case','sharing','seed','rep','arm']
assert not d.duplicated(idx+['step']).any()
assert d.groupby(idx).size().eq(16).all()
assert set(d.step)==set(range(16)) and set(d.rep)=={0,1,2}
assert d.groupby(idx).order.nunique().eq(1).all()
for case,arms in [('deep',{'Local','SAF','DirtyDueKeep','Hand','SAFnow','SAFloop'}),('reuse',{'Local','SAF'})]:
    g=d[d.case==case].groupby(idx[:-1])
    assert len(g)==75 and g.order.nunique().eq(len(arms)).all() and all(set(a.arm)==arms for _,a in g)
a=d.copy();a['method']=a.method.replace({'Jit1':'Jit4'})
r=pd.read_csv(P/'resident-calls.csv')
j=a.merge(r,on=['case','seed','step','method','rep'],suffixes=('','_r'),validate='many_to_one')
assert len(j)==len(d)
for x in ['row','up','down','result','preview']:
    assert (j[x].fillna(-1)==j[x+'_r'].fillna(-1)).all(),x
assert d.scheduled_ns.eq(np.where(d.gbps==1,1000000+8*3211264*((d.up//3211264)+(d.down//3211264)),0)).all()
assert (d.gbps==1).eq(~d.arm.isin(['SAFloop','Local'])).all()
assert d.elapsed_ns.ge(d.actual_ns).all() and d.setup_ns[d.step!=0].eq(0).all()
d['ms']=(d.elapsed_ns+d.setup_ns)/1e6
d['wait_ms']=d.actual_ns/1e6
d['overshoot_ms']=(d.actual_ns-d.scheduled_ns)/1e6
d['setup_ms']=d.setup_ns/1e6;d['MB']=(d.up+d.down)/1e6
d['outside_wait_ms']=d.ms-d.wait_ms
d['plan_ms']=d.plan_ns/1e6
sess=d.groupby(idx)[['ms','setup_ms','plan_ms','wait_ms','outside_wait_ms','overshoot_ms','MB']].sum()
by=sess.groupby(level=['case','sharing','seed','arm']).median()
out=[];pairs=[]
for (case,n),df in by.groupby(level=['case','sharing']):
    x=df.ms.unstack(); y=df.MB.unstack()
    z=sess.loc[case,n].ms.unstack()
    w=z.groupby(level='seed').mean()
    row={'case':case,'sharing':n,'calibration':c[c.sharing==n].cpu_fraction.median(),
         'wait_ms':df.xs('SAF',level='arm').wait_ms.median()}
    for arm in x.columns:
        row[arm+'_ms']=x[arm].median()
        row[arm+'_MB']=y[arm].median()
        if arm=='SAF':continue
        gain=100*(1-x.SAF/x[arm]);speed=x[arm]/x.SAF
        for k in ('min','median','max'):row[arm+'_'+k+'_pct']=getattr(gain,k)()
        row[arm+'_speedup']=speed.median();row[arm+'_wins']=int((gain>0).sum())
        row[arm+'_wins_allreps']=int((z.SAF<z[arm]).sum())
        row[arm+'_wins_bymean']=int((w.SAF<w[arm]).sum())
        for (_,_,seed),v in gain.items():
            pairs.append(dict(case=case,sharing=n,seed=seed,control=arm,SAF_ms=x.loc[(case,n,seed),'SAF'],ref_ms=x.loc[(case,n,seed),arm],saving_pct=v))
    out.append(row)
for frame,name in [(sess,'sessions'),(by,'seeds')]:frame.to_csv(H/(name+'.csv'),float_format='%.9f')
s=pd.DataFrame(out)
s.to_csv(H/'summary.csv',index=False,float_format='%.9f')
pd.DataFrame(pairs).to_csv(H/'paired.csv',index=False,float_format='%.9f')
print(s[['case','sharing','calibration','Local_ms','SAF_ms','Local_speedup','Local_median_pct','Local_min_pct','Local_max_pct','Local_wins','Local_wins_allreps','Local_wins_bymean','wait_ms','SAFloop_ms','Hand_ms','DirtyDueKeep_ms','SAFnow_ms']].round(3).to_string(index=False))
print('Verified',len(d),'steps,',len(sess),'cold sessions.')
