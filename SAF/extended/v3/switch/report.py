from pathlib import Path
import json, pandas as pd,numpy as np
here=Path(__file__).resolve().parent
def series(d):
 data=[]
 for file in sorted((here/d).glob('*.json')):
  blob=json.loads(file.read_text())
  for s in blob['sessions']:
   t=pd.DataFrame(s['rows'],columns=s['fields'])
   t['protocol']=t.route.apply(lambda n:blob['routes'][n])
   for j in ['link','seed','backend','rep','dataset']:t[j]=s[j]
   t['ms']=t.elapsed/1e6
   t['host']=(t.elapsed-t.up_wait-t.down_wait)/1e6
   t['wire']=(t.up_goal+t.down_goal)/1e6
   t['norm']=t.host+t.wire
   t['excess']=t.ms-t['norm']
   data.append(t)
 return pd.concat(data,ignore_index=True)

def main():
 frames=[]
 for mode in ('paced','loop'):
  for name in ('original','lower'):
   f=series(mode+'_'+name)
   calls=96 if mode=='paced' else 320
   assert len(f)==(23040 if mode=='paced' else 38400) and f.ok.eq(1).all()
   assert f.groupby(['link','seed','rep','dataset','protocol']).size().eq(calls).all()
   f['total']=f.up+f.down
   f['plan_us']=f.plan/1e3
   key=['dataset','link','backend','protocol','seed','rep']
   for m in (1,8,16,32,64,96,320):
    if m>calls:continue
    x=f.loc[f.call<m].groupby(key)
    y=x[['ms','host','wire','norm','excess','plan_us','up','down','total','dense']].mean()
    y['switched']=x.switched.sum()
    y['calls']=m
    frames.append(y.reset_index())
 a=pd.concat(frames,ignore_index=True)
 a.to_csv(here/'by_session.csv',index=False)
 k=['dataset','link','backend','calls']
 g=a.groupby(k+['protocol','seed']).mean(numeric_only=True).reset_index()
 p=g.groupby(k+['protocol']).mean(numeric_only=True).drop(columns=['seed','rep'])
 b=p.ms.unstack()
 b['fixed']=b[['sparse','dense']].min(axis=1)
 for j in ['sparse','payback','dense','after8']:
  b[j+'_gap']=100*(b[j]/b.fixed-1)
 b['sparse_gain']=100*(1-b['sparse']/b.dense)
 b['switch_pct']=p.switched.unstack().payback*100
 b['sparse_bytes_gain']=100*(1-p.total.unstack()['sparse']/p.total.unstack().dense)
 b['sparse_excess']=p.excess.unstack()['sparse']
 b['sparse_plan_us']=p.plan_us.unstack()['sparse']
 pair=g.set_index(k+['seed','protocol']).ms.unstack()
 b['sparse_wins']=(pair['sparse']<pair.dense).groupby(k).sum()
 p.to_csv(here/'means.csv')
 b.to_csv(here/'comparison.csv')
 print(b.reset_index().query("(link!='loop' and calls==96) or (link=='loop' and calls==320)").round(4).to_string(index=False))
if __name__=='__main__':main()

