"""Verify and tabulate the zero-analysis and manual controls."""
import json,hashlib
from pathlib import Path
import pandas as pd
from compare import hashes,ROUTES,BASE,CHECKED
H=Path(__file__).resolve().parent
out=[]
for n in [96,320]:
 b=json.loads((H/f'runs{n}.json').read_text())
 assert b['sha256']==hashes()
 setups={}
 for s in b['sessions']:
  assert len(s['rows'])==n*4 and s['calls']==n
  d=pd.DataFrame(s['rows'])
  assert d.ok.all() and d.groupby('call').protocol.nunique().eq(4).all()
  for p in ROUTES:
   x=d[d.protocol==p]
   setup=(s['compiler_ns'] if p==BASE else s['checked_setup_ns'] if p==CHECKED else 0)/1e6
   out.append(dict(calls=n,dataset=s['dataset'],seed=s['seed'],rep=s['rep'],protocol=p,
    ms=x.ns.mean()/1e6,setup=setup,with_setup=x.ns.mean()/1e6+setup/n,first=s['first_layout'],frames=(x.up_bytes+x.down_bytes).mean(),
    prep=x.prepare_ns.mean()/1e3,sent=x.sent.mean()))
w=pd.DataFrame(out)
assert len(w)==240 and w.groupby(['calls','dataset','protocol'])['first'].sum().eq(1).all()
w.to_csv(H/'sessions.csv',index=False)
r=w.groupby(['dataset','calls','protocol'])[['ms','with_setup','frames','setup','prep']].mean()
for k in ['HandScan','HandPages']:
 r['gain_'+k]=100*(1-r.with_setup/r.with_setup.xs(k,level=2))
 m=w.groupby(['dataset','calls','seed','protocol']).with_setup.mean()
 r['wins_'+k]=((m/m.xs(k,level=3))<1).groupby(['dataset','calls','protocol']).sum()
r.to_csv(H/'table.csv')
print(r[['ms','with_setup','gain_HandScan','wins_HandScan','gain_HandPages','wins_HandPages']].round(4).to_string())
p=pd.read_csv(H.parent/'live/windows_pooled.csv')
p=p[(p.phase=='prefix')&(p.file=='tcp'+p.last_call.astype(str)+'.json')]
print('Primary, one-sided setup sensitivity (%)')
for key,g in p.groupby(['dataset','last_call']):
 a=g.set_index('protocol')
 print(key,100*(1-a.loc['CompiledPlan4K','with_setup_ms']/a.loc['StaticCell4K','mean_ms']))

