from pathlib import Path
import numpy as np,pandas as pd,sys,itertools
D=Path(__file__).resolve().parent
O=Path(sys.argv[1]) if len(sys.argv)>1 else D/'summary'
O.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(D.parent/'validation'));sys.argv=['report',str(O)]
from analysis4 import test
def read(n):return pd.read_csv(D/(n+'.csv'))
def save(n,rows):pd.DataFrame(rows).to_csv(O/(n+'.csv'),index=False,lineterminator='\n',float_format='%.12g')
for prefix in (('main_','test_') if (D/'test_MultinomialNB.csv').exists() else ('main_',)):
    effects=[];pairs=[];rates=[];overlap=[]
    refs='Free FreeReply ScoutUp Keys Budget Closure Hand HandFree'.split()
    for app in ('MultinomialNB','Cache'):
        for scene,g in read(prefix+app+'_idx').groupby('scene'):
            s=[set(map(int,x.split())) for x in g.indices]
            overlap.append(dict(app=app,scene=scene,distinct=len(set.union(*s)),overlap=np.median([len(i&j) for i,j in itertools.combinations(s,2)])))
        a=read(prefix+app);a['bytes']=a.up+a.down
        assert len(a)==126720 and a.groupby(['scene','seed','batch']).arm.nunique().eq(11).all()
        assert a.groupby('scene').digest.nunique().eq(20).all() and a.groupby(['scene','seed']).digest.nunique().eq(1).all()
        assert a[['returns','observations','close']].eq(1).all().all()
        sub=[('all',a),('four',a[a.scene.isin(['dense','drift','pulse','reverse'])]),('loss',a[a.scene.isin(['reload','churn'])]),('large',a[a.scene.isin(['ordered','keep','hot','expand','contract'])]),('paired',a[a.scene.isin(['widen','narrow','grow','shrink'])])]
        for label,g in sub+list(a.groupby('scene')):
            t=g.groupby(['seed','arm'])[['ns','bytes']].sum().unstack()
            for arm in ['Scout','Free','FreeReply','ScoutUp','Budget','Keys','Closure','HandFree']:
                z=g[g.arm==arm]
                rates.append(dict(app=app,subset=label,arm=arm,n=len(z),switch=z.switch.sum(),paid=z.promote.sum(),loss=z[z.loss==1].switch.sum(),wide=z.wide.sum(),flips=z.reply_flip.sum(),us=(z.decision+z.mode_ns).median()/1e3))
            for arm,other in [('Scout',refs+['Best','Local','Eager']),('ScoutUp',['Free']),('FreeReply',['Free']),('Free',['Keys']),('HandFree',['Hand'])]:
                x=t.ns[arm];u=t.bytes[arm]
                for ref in other:
                    if ref=='Best':
                        f=t.ns[['Free','FreeReply','Closure','Keys']];y=f.min(axis=1)
                        v=pd.Series([t.bytes.loc[j,k] for j,k in f.idxmin(axis=1).items()],index=f.index)
                    else:y=t.ns[ref];v=t.bytes[ref]
                    primary=int(ref in refs and label=='all' and arm=='Scout')
                    effects.append(dict(app=app,subset=label,arm=arm,ref=ref,primary=primary,**test(x,y),bytes=np.median(100*(1-u/v)) if v.min() else np.nan,B=u.median(),refB=v.median()))
                    if primary:
                        for j in x.index:pairs.append(dict(app=app,ref=ref,seed=j,x=x[j],y=y[j],B=u[j],refB=v[j]))
    d=pd.DataFrame(effects);g=d[d.primary==1].sort_values('p');top=0.
    for j,(i,x) in enumerate(g.iterrows()):
        top=max(top,min(1,x.p*(len(g)-j)));d.loc[i,'holm']=top
    save(prefix+'effects',d);save(prefix+'pairs',pairs);save(prefix+'rates',rates);save(prefix+'overlap',overlap)

effects=[];pairs=[];counts=[]
for name in ('probes','seconds','mapping'):
    a=read(name);a['B']=a['bytes'] if name=='mapping' else a.up+a.down
    assert a[['returns','observations','close']].eq(1).all().all()
    assert a.groupby(['cls'] if name=='mapping' else ['width','share','phase']).digest.nunique().eq(20).all()
    if name!='mapping':
        assert len(a)==103680
        for (width,share,m),g in a.groupby(['width','share','arm']):
            counts.append(dict(panel=name,width=width,share=share,arm=m,paid=g.promote.sum(),sw=g.switch.sum(),wide=g.wide.sum()))
    for which,g in [('all',a)]+list(a.groupby('panel' if name=='mapping' else 'width')):
        t=g.groupby(['seed','arm'])[['ns','B']].sum().unstack()
        arm='Auto' if name=='mapping' else 'Scout'
        for ref in t.ns:
            if arm==ref:continue
            x=t.ns[arm];y=t.ns[ref];u=t.B[arm];v=t.B[ref]
            tag=int(ref!='Local' and (name=='mapping')!=(which=='all'))
            effects.append(dict(family=name,subset=which,ref=ref,primary=tag,**test(x,y),bytes=np.median(100*(1-u/v)) if v.min()>0 else np.nan))
            if tag:
                for i in x.index:pairs.append([name,which,ref,i,x[i],y[i],u[i],v[i]])
d=pd.DataFrame(effects)
for n,g in d[d.primary==1].groupby('family'):
    top=0
    for j,(i,r) in enumerate(g.sort_values('p').iterrows()):
        top=max(top,min(1,(len(g)-j)*r.p));d.loc[i,'holm']=top
save('additional',d);save('counts',counts)
save('additional_pairs',pd.DataFrame(pairs,columns='family subset ref seed x y B refB'.split()))
x=read('calls');v=read('screen');w=[]
for r in v.itertuples():
    if min(r.n0,r.n1)!=20:continue
    g=x[x.id==r.id];z=g[g.endpoint==1];h=g[g.arm=='Full'].groupby('seed')
    a=z[z.arm=='Repair'].iloc[0]
    w.append(dict(id=r.id,project=r.project,rev=r.rev,fn=r.fn,cls=r.cls,indirect=r.indirect,full=a.full,reused=a.reused,count=a['count'],
           returns=h.reference.nunique().eq(2).sum(),outcomes=h.final.nunique().eq(2).sum(),edits=len(set(('' if pd.isna(r.fields0) else str(r.fields0)).split())^set(('' if pd.isna(r.fields1) else str(r.fields1)).split())),
           **{m:len(z[(z.arm==m)&(z.status=='ok')]) for m in z.arm.unique()},**{m+'_us':z[z.arm==m].ns.median()/1000 for m in ['Linked','Repair','Unchanged']}))
save('native_summary',w)

