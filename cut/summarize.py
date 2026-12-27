"""Reconstruct inferential families. No hypotheses use a block as an independent replicate."""
import sys,json
from pathlib import Path
import numpy as np,pandas as pd
D=Path(__file__).resolve().parent
sys.path.append(str(D.parent/'span'))
from report import test,holm
def panel(k,out):
 t=pd.read_csv(D/k/'sessions.csv')
 assert json.loads((D/k/'run.json').read_text())['complete']
 assert t.groupby(['app','seed','trial','arm']).size().eq(1).all() and t.groupby(['app','arm']).size().eq(40).all()
 assert t.groupby('app').input.nunique().eq(20).all() and t.groupby(['app','seed']).input.nunique().eq(1).all()
 assert t[['returns','observe','state']].eq(1).all().all()
 assert t[t.arm.isin(['Auto','Hand'])].groupby(['app','seed','trial'])[['rounds','up','changed']].nunique().eq(1).all().all()
 assert t[t.arm.isin(['Auto','Row','Ready','Hand','Field','Full','Dirty'])].groupby(['app','seed','trial']).rounds.nunique().eq(1).all()
 t['bytes']=t.up+t.down
 arms=sorted(set(t.arm)-{'Auto'})
 rows=[]
 for metric in ['ns','bytes','up']:
    contrasts=[]
    for app,a in t.groupby('app'):
        q=a.groupby(['seed','arm'])[metric].median().unstack()
        for ref in arms:
            if metric!='ns' and ref=='Local':continue
            contrasts.append(dict(route=k,app=app,metric=metric,**test(ref,q.Auto.to_numpy(),q[ref].to_numpy())))
    rows.extend(holm(contrasts))
 return rows
def lifecycle(out):
 t=pd.read_csv(D/'loop/life.csv')
 assert json.loads((D/'loop/life.json').read_text())['complete']
 assert len(t)==20*3*512*4 and t.ok.eq(1).all() and t.groupby(['app','seed','arm']).i.nunique().eq(512).all()
 assert t.groupby(['app','seed','i']).input.nunique().eq(1).all() and t.groupby('app').input.nunique().eq(10240).all()
 assert t[t.arm.isin(['Auto','Hand'])].groupby(['app','seed','i']).up.nunique().eq(1).all()
 assert t[(t.arm=='Auto')&(t.i==1)].parsed.gt(0).all() and t[t.i>1].parsed.eq(0).all()
 t['elapsed']=t.groupby(['app','seed','arm']).ns.cumsum()
 rows=[];prefix=[2**i for i in range(10)]
 for (app,n),x in t[t.i.isin(prefix)].groupby(['app','i']):
    u=x.pivot(index='seed',columns='arm',values='elapsed')
    for k in ['Ready','Row','Hand']:
        rows.append(dict(app=app,N=n,**test(k,u.Auto.to_numpy(),u[k].to_numpy())))
 z=pd.DataFrame(holm(rows));z.to_csv(out/'prefix.csv',index=False,float_format='%.12g')
 print(z[z.N.isin([1,512])].pivot(index=['app','N'],columns='ref',values='save').round(2))
 for (n,k),a in z.groupby(['app','ref']):
    print('sustained median',n,k,next((j for j in prefix if a[a.N>=j].save.gt(0).all()),None))
def main(out):
 rows=[]
 for k in ['loop','near','far']:
    if (D/k/'run.json').is_file():rows.extend(panel(k,out))
 r=pd.DataFrame(rows);r.to_csv(out/'effects.csv',index=False,float_format='%.12g')
 if (D/'loop/life.json').exists() and json.load((D/'loop/life.json').open())['complete']:lifecycle(out)
 for k,d in r[r.ref.eq('Row')].groupby('route'):
    print(k,d.pivot(index='app',columns='metric',values='save').round(2))
    print(d[d.metric=='ns'][['app','lo','hi','holm']].round(3).to_string(index=False))
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else D)
