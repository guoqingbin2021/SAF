"""Audit and rebuild summaries with seed pairing. Units are ns and framed B."""
from pathlib import Path
import numpy as np,pandas as pd
from scipy.stats import rankdata
import json,sys,hashlib,math
D=Path(__file__).resolve().parent
def signed(x):
    x=x[x!=0];ranks=np.rint(rankdata(abs(x))*2).astype(int)
    w=min(ranks[x<0].sum(),ranks[x>0].sum())
    a=np.array([1],np.int64)
    for k in ranks:a=np.pad(a,(0,k))+np.pad(a,(k,0))
    return min(1,2*a[:w+1].sum()/2**len(x))
def test(k,x,y):
    assert len(x)==len(y)==20 and np.all(y>0)
    v=np.sort(100*(1-x/y));b=x[:,None]-y
    return dict(ref=k,x=np.median(x),y=np.median(y),delta=np.median(y-x),save=np.median(v),lo=v[5],hi=v[14],wins=(x<y).sum(),a12=((b<0)+.5*(b==0)).mean(),p=signed(x-y))
def holm(g):
    for i,z in enumerate(sorted(g,key=lambda x:x['p'])):
        adj=min(1,max(adj if i else 0,(len(g)-i)*z['p']))
        z['holm']=adj
    return g
def save(df,out,n):pd.DataFrame(df).to_csv(out/(n+'.csv'),index=False,float_format='%.12g')
def tab(k,rows,tests):
    m=json.load((D/k/'run.json').open());assert m['complete']
    second=k.startswith('confirm/')
    d=pd.read_csv(D/k/'sessions.csv')
    assert len(d)==(sum(240 if v else 160 for v in m['configs'].values()) if second else 280*len(m['configs']))
    assert d.groupby(['app','seed','trial','arm']).size().eq(1).all() and set(d.seed)==set(range(20301,20321) if second else range(20201,20221))
    assert (d[['returns','observe','state']]==1).all().all()
    assert d.groupby(['app','seed']).input.nunique().eq(1).all()
    assert d.groupby('app').input.nunique().eq(20).all()
    assert d[d.arm.isin(['Span','Hand','Fresh'])].groupby(['app','seed','trial'])[['up','rounds','changed']].nunique().eq(1).all().all()
    if second:
        assert d[d.arm.isin(['Pick','Expert'])].groupby(['app','seed','trial'])[['up','rounds','changed']].nunique().eq(1).all().all()
    d['bytes']=d.up+d.down
    for (app,arm),a in d.groupby(['app','arm']):
        med=a.groupby('seed').median(numeric_only=True).median()
        rows.append(dict(route=k,app=app,arm=arm,**{n:med[n] for n in 'ns up down bytes plan prep compute codec residual rounds changed retained carry'.split()},total=a.ns.sum(),cold=a.plan.iloc[0],warm=a.plan.iloc[1:].median(),tail=a.ns.quantile(.95),p95window=a['tail'].quantile(.95)))
    for metric in ['ns','bytes']:
        family=[]
        for app,a in d.groupby('app'):
            u=a.groupby(['seed','arm'])[metric].median().unstack()
            for ref in sorted(set(u.columns)-{'Span','Pick','Expert'}):
                if ref=='Local' and metric=='bytes':continue
                family.append(dict(route=k,app=app,arm='Span',metric=metric,**test(ref,u.Span.to_numpy(),u[ref].to_numpy())))
            if 'Pick' in u:
                for ref in ['Span','Expert','Ready','Local']:
                    if ref=='Local' and metric=='bytes':continue
                    family.append(dict(route=k,app=app,arm='Pick',metric=metric,**test(ref,u.Pick.to_numpy(),u[ref].to_numpy())))
        tests.extend(holm(family))
    print(k,len(d),'RTT',np.median(m['rtt'])/1e6,'B',d.bytes.sum())
def history(out):
    d=pd.read_csv(D/'analysis.csv');m=pd.read_csv(D/'mined.csv');w=pd.read_csv(D/'fixtures.csv');t=pd.read_csv(D/'execution.csv')
    assert not t.status.isin(['error','predicate']).any()
    assert len(d)==20*m.partial.sum() and d.groupby('id').seed.nunique().eq(20).all()
    a=d.groupby('seed')[['Fresh','Repair','Stable']].sum()
    save(holm([test(name,a[name].to_numpy(),a.Fresh.to_numpy()) for name in ['Repair','Stable']]),out,'maintenance')
    results=[]
    for group,r in [('all',m),('different',m[m.different==1]),('partial',m[m.partial==1]),('primitive',w[(w.stub==0)&(w.status=='witness')]),('standin',w[(w.stub==1)&(w.status=='witness')])]:
        results.append(dict(group=group,methods=len(r),commits=r.revision.nunique(),projects=r.project.nunique(),unchanged=r.unchanged.sum(),indirect_commits=r[r.unchanged==1].revision.nunique()))
    save(results,out,'coverage')
def main(out):
    rows=[];tests=[]
    for k in [x+y for x in ['','confirm/'] for y in ['loop','sweep','match','near','far']]:
        if (D/k/'sessions.csv').exists():tab(k,rows,tests)
    save(rows,out,'medians');save(tests,out,'tests');history(out)
    df=pd.DataFrame(tests);d=df[df.metric=='ns']
    print(d.assign(win=(d['save']>0)&(d.holm<.05),loss=(d['save']<0)&(d.holm<.05)).groupby(['route','arm','ref'])[['save','win','loss']].agg(dict(save='median',win='sum',loss='sum')).round(3))
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else D)


