"""Recompute every new numeric exhibit from measurements. No external downloads."""
import sys,csv,hashlib,pandas as pd,numpy as np
from pathlib import Path
D=Path(__file__).resolve().parent
O=Path(sys.argv[1]) if len(sys.argv)>1 else D/'summary';O.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(D.parent/'validation'))
sys.argv=[sys.argv[0],str(O)]
from analysis4 import test
def read(n):return pd.read_csv(D/(n+'.csv'))
def dump(a,n):a.to_csv(O/(n+'.csv'),index=False,float_format='%.12g',lineterminator='\n')
out=[];pairs=[]
def comp(a,study,name,policy,count,primary):
    assert len(a)==20 and a.notna().all().all()
    for ref in a.ns.columns:
        if ref=='Auto':continue
        x=a.ns.Auto;y=a.ns[ref];u=a.total.Auto;v=a.total[ref]
        z=test(x,y);flag=int(primary and ref in ('Hand','Closure'))
        out.append(dict(study=study,app=name,condition=policy,prefix=count,ref=ref,primary=flag,**z,bytes=np.median(u),ref_B=np.median(v),saved_B=np.median(v-u),pct_B=np.median(100*(1-u/v)) if ref!='Local' else np.nan,setup_ms=np.median(a.setup.Auto)/1e6,setup_ref_ms=np.median(a.setup[ref])/1e6))
        if flag:
            for i in a.index:pairs.append([study,name,ref,i,x[i],y[i],u[i],v[i]])
def costs(a):a['total']=a.up+a.down;return a
def verify(a):
    assert a[['returns','reads','close']].min().min()==1
    assert a.seed.nunique()==20
cols=['ns','total','setup']
def resident():
    diagnostics=[];details=[];sections=[]
    for name in ['MultinomialNB','Cache']:
        t=costs(read('resident_'+name));verify(t)
        assert len(t)==60800
        assert t.groupby(['seed','hot','ratio','policy','diagnostic','session']).arm.nunique().eq(5).all()
        for diag,z in t[t.arm=='Auto'].groupby('diagnostic'):
            assert z.built.gt(0).eq((z.session==1)|((z.session==13)&(diag==1))).all()
            diagnostics.append([name,diag,len(z),*z[['opens','hit','stale','carry','flush','close']].sum().to_list()])
        d=t[t.diagnostic==0]
        subsets=[('all',d),('intact',d[(d.hot==0)&(d.policy=='keep')&(d.ratio==0)])]
        for k in ['policy','hot','ratio']:
            subsets.extend((k+str(value),g) for value,g in d.groupby(k))
        for key,b in subsets:
            for count in [1,2,4,8,16,32]:
                comp(b[b.session<=count].groupby(['seed','arm'])[cols].sum().unstack(),'resident',name,key,count,key=='all' and count==32)
            comp(b[b.session>1].groupby(['seed','arm'])[cols].sum().unstack(),'resident',name,key,31,False)
        for key,g in d.groupby(['hot','ratio','policy']):
            a=g.groupby(['seed','arm'])[cols].sum().unstack()
            s=test(a.ns.Auto,a.ns.Closure)
            details.append([name,*key,s['saving'],s['win'],s['delta_ms'],np.median(100*(1-a.total.Auto/a.total.Closure)),g[g.arm=='Auto'].stale.sum()])
        for (arm,ph),g in d.groupby(['arm',d.session.eq(1)]):
            sections.append([name,arm,ph,*[g[k].median() for k in ['ns','setup','total']]])
    dump(pd.DataFrame(diagnostics,columns='app diagnostic sessions opens hit stale carry flush close'.split()),'events')
    dump(pd.DataFrame(details,columns='app hot ratio policy saving wins ms bytes stale'.split()),'conditions')
    dump(pd.DataFrame(sections,columns='app arm first ns setup bytes'.split()),'stages')
def applications():
    for s in ['independent','native']:
        d=costs(read(s))
        assert len(d)==(6400 if s=='independent' else 5760)
        for name,a in d.groupby('app'):
            verify(a)
            assert a[a.arm=='Auto'].built.eq(a[a.arm=='Auto'].session.isin([1,5]).astype(int)).all()
            assert a.groupby(['seed','arm']+(['rep'] if s=='native' else [])).session.nunique().eq(8).all()
            for k in [1,4,5,8]:
                b=a[a.session<=k]
                if s=='native':
                    t=b.groupby(['seed','arm','rep'])[cols].sum().groupby(level=[0,1]).median()
                else:t=b.groupby(['seed','arm'])[cols].sum()
                comp(t.unstack(),s,name,'all',k,k==8)
def maintenance():
    z=read('witness');info=read('transitions')
    assert len(z)==2900 and z.groupby(['id','arm']).seed.nunique().eq(20).all()
    assert info.rev.nunique()==29 and z.groupby('id').changed.max().eq(1).all()
    assert z[z.arm.isin(['Fresh','Repair','Hand'])].outcome.eq('match').all()
    c=z.groupby(['ctor','unchanged','arm','outcome']).size().reset_index(name='count')
    dump(c,'witness')
    k=z[z.arm=='Stale'].groupby('id').agg(different=('changed','sum'),returns=('return_changed','sum'),stale=('outcome',lambda x:(x!='match').sum()))
    dump(info[['id','project','fn','unchanged','edits','nodes']].merge(k,on='id'),'edits')
def holm(f):
    for study,g in f[f.primary==1].groupby('study'):
        order=g.sort_values('p').index
        f.loc[order,'holm']=np.minimum(1,np.maximum.accumulate(f.loc[order,'p'].to_numpy()*np.arange(len(g),0,-1)))
def main():
    resident();applications();maintenance()
    f=pd.DataFrame(out);holm(f)
    for _,g in f[(f.study=='independent') & (f.primary==1)].groupby('app'):
        order=g.sort_values('p').index
        f.loc[order,'holm2']=np.minimum(1,np.maximum.accumulate(f.loc[order,'p'].to_numpy()*np.array([2,1])))
    dump(f,'effects');dump(pd.DataFrame(pairs,columns='study app ref seed ns other_ns bytes other_bytes'.split()),'pairs')
    print(f[f.primary==1][['study','app','ref','saving','lo','hi','delta_ms','win','pct_B','holm']].round(3).to_string(index=False))
if __name__=='__main__':main()
