"""Compute matched totals from archived records. No fresh package loads."""
from pathlib import Path
import sys,hashlib,math,itertools,numpy as np,pandas as pd
D=Path(__file__).resolve().parent
O=Path(sys.argv[1]) if len(sys.argv)>1 else D/'summary'
O.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(D.parent/'validation'))
sys.argv=['report',str(O)]
from analysis4 import test
def save(a,name):pd.DataFrame(a).to_csv(O/(name+'.csv'),index=False,lineterminator='\n',float_format='%.12g')
def read(k):return pd.read_csv(D/(k+'.csv'))
effects=[];pairs=[];costs=[];rates=[];inputs=[]
def compare(g,study,name,block,method,controls,primary=()):
    t=g.groupby(['seed','arm'])[['ns','bind','B']].sum().unstack()
    assert len(t)==20 and t.notna().all().all()
    for ref in controls:
        x=t.ns[method];u=t.B[method];z=t.bind[method]
        if ref=='Best':
            y=t.ns[['Keys','Closure']].min(axis=1);v=t.B.Keys.where(t.ns.Keys<t.ns.Closure,t.B.Closure)
        else:y=t.ns[ref];v=t.B[ref]
        tag=ref in primary
        effects.append(dict(study=study,app=name,block=block,method=method,ref=ref,primary=int(tag),**test(x,y),B=np.median(u),refB=np.median(v),bytes=np.median(100*(1-u/v)) if ref!='Local' else np.nan,bind_ms=np.median(z)/1e6,ref_bind_ms=np.nan if ref=='Best' else np.median(t.bind[ref])/1e6))
        if tag:
            for j in t.index:pairs.append([study,name,method,ref,j,x[j],y[j],u[j],v[j]])
def audit(a,keys,n):
    assert a[['returns','observations','close']].eq(1).all().all()
    assert a.groupby(keys).digest.nunique().eq(20).all()
    assert a.groupby(keys+['seed','batch']).arm.nunique().eq(n).all()
    assert a.groupby(keys+['seed']).digest.nunique().eq(1).all()
    assert a.groupby(keys+['seed','arm']).batch.nunique().eq(int(a.batch.max())).all()
    assert not a.duplicated(keys+['arm','seed','batch']).any()
    a['B']=a.up+a.down
def measure(a,family,app):
    for (arm,k),g in a.groupby(['arm','kind']):
        if k=='given':continue
        costs.append([family,app,arm,k,len(g),g.bind.median()/1e3,g.ns.median()/1e6])
def timing(study,prefix,who):
    for name in ('MultinomialNB','Cache'):
        a=read(prefix+name);audit(a,['scene'],8)
        assert len(a)==51200
        assert (a[a.arm==who].groupby('seed').kind.apply(lambda x:sum(x=='build'))==(1 if prefix else 10)).all()
        for key,g in read(prefix+name+'_idx').groupby('scene'):
            sets=[set(map(int,z.split())) for z in g.indices]
            inputs.append([study,name,key,len(set.union(*sets)),np.median([len(z) for z in sets]),np.median([len(i&j) for i,j in itertools.combinations(sets,2)])])
        measure(a,study,name)
        common=['Closure','Keys','Hand','Best','Prior','Eager','Local','Adaptive' if prefix else 'Static']
        compare(a,study,name,'all',who,common,('Closure','Keys','Hand','Adaptive') if prefix else ('Closure','Keys','Hand'))
        compare(a,study,name,'all','Keys',['Prior','Hand'],() if prefix else ('Prior',))
        cases=list(a.groupby('scene'))+[('warm',a[(a.scene=='keep')&(a.batch>1)]),('intact',a[a.scene.isin(['keep','edit','hot'])&(a.batch>1)]),('first',a[a.batch==1]),('rest',a[a.batch>1])]
        if prefix:cases.extend([('cold_receiver',a[a['rank']==0]),('reuse',a[a['rank']>0])])
        for block,g in cases:
            compare(g,study,name,block,who,common)
        for key,g in [('all',a)]+list(a.groupby('scene')):
            for arm,h in g.groupby('arm'):
                rates.append([study,name,key,arm,len(h),*h[['full','switch','promote','open','loss','keys','upload','reads','resets','carry']].sum(),*list(h[['decision','barrier','check','transit']].median()/1e3),h.ns.sum(),h.B.sum()])
def mapping(label):
    a=read(label);audit(a,['app'],6)
    k=a[~a.app.str.startswith('Native')]
    measure(k,label,'panel')
    compare(k,label,'panel','all','Compact',['Source','Closure','Hand','Local','Eager'],('Source','Closure','Hand') if label=='methods' else ())
    compare(k[k.batch==5],label,'panel','cross','Compact',['Source','Hand'])
    for app,z in a.groupby('app'):
        measure(z,label,app)
        compare(z,label,app,'all','Compact',['Source','Closure','Hand','Local','Eager'])
def main():
    timing('single','','Adaptive')
    if (D/'cohort_Cache.csv').exists() and (D/'cohort_MultinomialNB.csv').exists():timing('cohort','cohort_','Gate')
    mapping('methods')
    if (D/'extra.csv').exists():mapping('extra')
    a=pd.DataFrame(effects)
    for k,g in a[a.primary==1].groupby('study'):
        top=0.
        for j,(i,r) in enumerate(g.sort_values('p').iterrows()):
            top=max(top,min(1,(len(g)-j)*r.p));a.loc[i,'holm']=top
    save(a,'effects')
    for name,rows,cols in [('pairs',pairs,'study app method ref seed ns ref_ns B ref_B'),('costs',costs,'study app arm kind batches bind_us total_ms'),('rates',rates,'study app scene arm batches full switch promote open loss keys upload reads resets carry decision_us barrier_us check_us transit_us ns B'),('inputs',inputs,'study app scene distinct unique_per_seed pair_overlap')]:
        save(pd.DataFrame(rows,columns=cols.split()),name)
    print(a[a.primary==1][['study','app','method','ref','saving','lo','hi','bytes','win','holm']].round(3).to_string(index=False))
if __name__=='__main__':main()
