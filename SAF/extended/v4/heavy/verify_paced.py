from pathlib import Path
import pandas as pd
import numpy as np
h=Path(__file__).parent
d=pd.read_csv(h/'paced.csv')
assert len(d)==5760 and d.groupby(['case','seed','gbps','rep','method']).size().eq(16).all()
assert (d.groupby(['case','seed','step'])[['row','result','preview']].nunique(dropna=False)==1).all().all()
r=pd.read_csv(h/'resident-calls.csv')
j=d.merge(r,on=['case','seed','step','method','rep'],suffixes=('','_r'),validate='many_to_one')
assert len(j)==len(d)
for x in ['row','up','down','result','preview']:assert (j[x].fillna(-1)==j[x+'_r'].fillna(-1)).all()
use=(d.gbps>0)&(d.method!='Jit4')
v=d[use];requested=v.rtt_ms*1e6+8*((v.up//3211264+v.down//3211264)*3211264)/v.gbps
assert np.abs(requested-v.scheduled_ns).max()<1
assert d[~use].scheduled_ns.eq(0).all()
d['ms']=(d.elapsed_ns+d.setup_ns)/1e6
d['extra_ms']=(d.actual_ns-d.scheduled_ns)/1e6
d['pause_ms']=d.actual_ns/1e6
assert d.ms.ge(d.pause_ms).all()
keys=['case','gbps','seed','method']
s=d.groupby(keys+['rep'])[['ms','pause_ms','extra_ms']].sum().groupby(level=[0,1,2,3]).median()
s.to_csv(h/'paced_by_seed.csv')
v=s.ms.unstack()
out=[]
for (c,b),f in v.groupby(level=[0,1]):
    g=f.median().to_dict();g['case']=c;g['gbps']=b
    for m in ('Jit4','Hand','DirtyDueKeep'):
        gain=100*(1-f.SAF/f[m])
        for op in ('min','median','max'):g[m+'_'+op]=getattr(gain,op)()
        g[m+'_wins']=int((gain>0).sum())
    out.append(g)
p=pd.DataFrame(out)
p.to_csv(h/'paced_summary.csv',index=False)
print(p.round(3).to_string(index=False))
print(s.xs('SAF',level=3).groupby(level=[0,1]).median())
u=pd.read_csv(h/'audit.csv')
w=pd.read_csv(h/'resident-audit.csv')
for f in ['worker_row_blake2b','final_full_blake2b']:
    assert pd.concat([u,w]).groupby(['case','seed','step'])[f].nunique().eq(1).all()
c=pd.read_csv(h/'value_changes.csv')
assert len(c)==560
assert (c.merge(u,on=['case','seed','step']).eval('row_digest == worker_row_blake2b')).all()
print('Paired calls, byte counts, final states and independently reconstructed per-row digests agree.')