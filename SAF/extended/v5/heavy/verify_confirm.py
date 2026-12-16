"""Check the fresh-seed replication under the second resource control."""
from pathlib import Path
import pandas as pd,numpy as np,json
h=Path(__file__).resolve().parent
data=[]
for u in (0,156,78):
    x=pd.read_csv(h/f'check{u}.csv')
    m=json.loads((h/f'check{u}.json').read_text())
    assert x.units.eq(u).all() and u==m['units'] and len(x)==960 and m['client']==[1] and m['worker']==[8,9,10,11]
    print(u,m['start']['cpu_fraction'],m['end']['cpu_fraction'])
    data.append(x)
d=pd.concat(data,ignore_index=True)
idx=['case','units','seed','rep','method']
assert set(d.seed)=={101,103,107,109,113} and set(d.rep)=={0,1,2}
assert set(d.method)=={'Jit1','SAF'} and set(d.case)=={'reuse','deep'}
assert d.groupby(idx).size().eq(16).all() and not d.duplicated(idx+['step']).any()
assert d.groupby(['case','seed','step'])[['result','preview','row','final_digest']].nunique(dropna=False).eq(1).all().all()
assert d.groupby(['case','seed']).final_digest.nunique().eq(1).all()
assert d.gbps.eq(1).equals(d.method.eq('SAF'))
assert d.scheduled_ns.eq(np.where(d.gbps==1,1000000+8*3211264*((d.up//3211264)+(d.down//3211264)),0)).all()
assert (d.elapsed_ns>=d.actual_ns).all()
d['ms']=(d.elapsed_ns+d.setup_ns)*1.e-6;d['wait']=d.actual_ns*1.e-6
s=d.groupby(idx)[['ms','wait','up','down']].sum()
assert s.xs('SAF',level='method').up.floordiv(3211264).eq(2).all()
assert s.xs('SAF',level='method').down.floordiv(3211264).eq(4).all()
t=s.groupby(level=['case','units','seed','method']).median()
t.to_csv(h/'confirm_seeds.csv')
out=[]
for (c,u),df in t.groupby(level=['case','units']):
    q=df.ms.unstack()
    other=s.loc[(c,u)].ms.unstack().groupby(level='seed').mean()
    z=q.Jit1/q.SAF
    out.append(dict(case=c,units=u,local=q.Jit1.median(),off=q.SAF.median(),speedup=z.median(),wins=(z>1).sum(),
         wins_mean=(other.Jit1>other.SAF).sum(),win_min=z.min(),win_max=z.max(),wait_ms=df.xs('SAF',level='method').wait.median()))
q=pd.DataFrame(out)
q.to_csv(h/'confirm_summary.csv',index=False)
print(q.round(3).to_string(index=False))