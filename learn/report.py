"""Summarize matched streams and the selected history separately from project counts."""
from pathlib import Path
import numpy as np,pandas as pd,sys,itertools
D=Path(__file__).resolve().parent;E=D.parent
O=Path(sys.argv[1]) if len(sys.argv)>1 else D/'summary'
O.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(E/'validation'));sys.argv=['report',str(O)]
from analysis4 import test
def read(n):return pd.read_csv(D/(n+'.csv'))
def save(n,rows):pd.DataFrame(rows).to_csv(O/(n+'.csv'),index=False,lineterminator='\n',float_format='%.12g')
effects=[];pairs=[];rates=[];overlap=[];leaves=[];atoms=[]
def compare(d,family,panel,subset,method,refs,primary=()):
    t=d.groupby(['seed','arm'])[['ns','bytes','bind']].sum().unstack()
    assert len(t)==20
    for ref in refs:
        x=t.ns[method];u=t.bytes[method]
        if ref=='Best':
            y=t.ns[['Keys','Closure']].min(axis=1);v=t.bytes.Keys.where(t.ns.Keys<=t.ns.Closure,t.bytes.Closure)
        else:y=t.ns[ref];v=t.bytes[ref]
        assert x.notna().all() and y.notna().all()
        z=test(x,y);tag=int(ref in primary)
        effects.append(dict(family=family,panel=panel,subset=subset,method=method,ref=ref,primary=tag,**z,B=np.median(u),refB=np.median(v),bytes=np.median(100*(1-u/v)) if v.min() else np.nan,setup_ms=t.bind[method].median()/1e6))
        if tag:
            for j in x.index:pairs.append([family,panel,method,ref,j,x[j],y[j],u[j],v[j]])
for name in ('MultinomialNB','Cache'):
    a=read('main_'+name);a['bytes']=a.up+a.down
    assert len(a)==96000 and a[['returns','observations','close']].eq(1).all().all()
    assert a.groupby('scene').digest.nunique().eq(20).all() and a.groupby(['scene','seed']).digest.nunique().eq(1).all()
    assert a.groupby(['scene','seed','batch']).arm.nunique().eq(10).all()
    for key,g in read('main_'+name+'_idx').groupby('scene'):
        indices=[set(map(int,t.split())) for t in g.indices]
        overlap.append([name,key,len(set.union(*indices)),np.median([len(i) for i in indices]),np.median([len(i&j) for i,j in itertools.combinations(indices,2)])])
    sub=[('all',a),('large',a[a.scene.isin(['keep','ordered','hot','expand','contract'])]),('four',a[a.scene.isin(['dense','drift','reverse','pulse'])]),('loss',a[a.scene.isin(['reload','churn'])]),('medium',a[a.scene.isin(['grow','shrink'])]),('warm',a[(a.scene=='keep')&(a.batch>1)]),('noloss',a[~a.scene.isin(['reload','churn','cap'])])]
    for key,g in sub+list(a.groupby('scene')):
        refs=['Keys','Gate','Hand','Closure','Up','Dense','Local','Best','Eager']
        compare(g,'policy',name,key,'Budget',refs,('Keys','Gate','Hand','Closure') if key=='all' else ())
        if key=='all':compare(g,'policy',name,key,'Keys',['Prior','Hand'])
        for arm in ('Budget','Gate','Keys','Closure','Hand','Up'):
            z=g[g.arm==arm]
            rates.append(dict(name=name,subset=key,arm=arm,n=len(z),field=z.full.sum(),sw=z.switch.sum(),loss_sw=z[z.loss==1].switch.sum(),paid=z.promote.sum(),reply=z.wide.sum(),flips=z.reply_flip.sum(),loss_flips=z[z.loss==1].reply_flip.sum(),decide_us=(z.decision+z.mode_ns).median()/1e3,total_ms=z.ns.sum()/1e6,octets=z.bytes.sum(),pending=z.resets.sum()))
    for k,g in a.groupby(['arm','kind']):atoms.append(['policy',name,*k,len(g),g.bind.median()/1e3])
for family in ['bindings','extended']:
    a=read(family)
    assert a[['returns','observations','close']].eq(1).all().all() and a.groupby('cls').digest.nunique().eq(20).all()
    assert a.groupby(['cls','seed']).digest.nunique().eq(1).all()
    for panel,g in a.groupby('panel'):
        for label,h in [('all',g)]+list(g.groupby('cls')):
            compare(h,family,panel,label,'Auto',['Partial','Manual','Closure','Local'],('Partial','Manual','Closure') if family=='bindings' and label=='all' else ())
        for (arm,batch),h in g.groupby(['arm','batch']):atoms.append([family,panel,arm,str(batch),len(h),h.bind.median()/1e3])
    if family=='extended':
        b=a[a.cls.isin(a[a.arm=='Built'].cls)].copy()
        b.ns+=b.factory
        for n,h in [('all',b)]+list(b.groupby('cls')):compare(h,'constructor','followup',n,'Built',['Manual','Auto'])
for label in ('methods','extra'):
    a=pd.read_csv(E/('adapt/'+label+'.csv'));a=a[~a.app.str.startswith('Native')]
    for omit in ['none']+sorted(a.app.unique()):
        b=a[a.app!=omit].groupby(['seed','arm']).ns.sum().unstack()
        leaves.append(dict(panel=label,omit=omit,**test(b.Compact,b.Closure)))
d=pd.DataFrame(effects)
for name,g in d[d.primary==1].groupby('family'):
    top=0.
    for j,(i,r) in enumerate(g.sort_values('p').iterrows()):
        top=max(top,min(1,(len(g)-j)*r.p));d.loc[i,'holm']=top
save('effects',d);save('rates',rates);save('leave',leaves)
for key,rows,cols in [('pairs',pairs,'family panel method ref seed ns ref_ns B refB'),('input',overlap,'app scene distinct unique_per_seed overlap'),('setup',atoms,'family panel arm kind n bind_us')]:save(key,pd.DataFrame(rows,columns=cols.split()))
a=read('events');b=read('revisions');assert len(a)==2880 and len(b)==24 and a.witness.eq(1).all()
x=a.groupby(['id','arm']).ns.median().unstack()
r=b.merge(x,left_on='id',right_index=True)
s=a[a.arm=='Stale'].groupby(['id','status']).size().unstack(fill_value=0)
save('updates',r.merge(s,left_on='id',right_index=True))
print(d[d.primary==1][['family','panel','ref','saving','lo','hi','bytes','win','holm']].round(3).to_string(index=False))
