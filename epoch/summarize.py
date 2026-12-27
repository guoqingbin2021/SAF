"""Reconstruct the extended studies. All comparisons use paired seed totals."""
from pathlib import Path
import pandas as pd,numpy as np,hashlib,sys,csv,json,os
D=Path(__file__).resolve().parent
E=D.parent
O=Path(sys.argv[1]) if len(sys.argv)>1 else D/'summary'
O.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(E/'validation'))
args=sys.argv;sys.argv=[args[0],str(O)]
from analysis4 import test
sys.argv=args
def read(n):return pd.read_csv(D/n)
def stack(pattern):
    return pd.concat([pd.read_csv(f) for f in sorted(D.glob(pattern))],ignore_index=True)
def dump(df,n):
    df.to_csv(O/(n+'.csv'),index=False,float_format='%.12g',lineterminator='\n')
effects=[];pairs=[]
def compare(fam,name,stage,frame,ref,primary=False):
    x=frame.ns.Reuse;y=frame.ns[ref]
    assert len(x)==20 and len(y)==20 and x.notna().all() and y.notna().all()
    z=test(x,y)
    bt=frame.bytes
    a=100*(1-bt.Reuse/bt[ref]) if ref!='Local' else np.full(len(x),np.nan)
    effects.append(dict(family=fam,work=name,stage=stage,ref=ref,primary=int(primary),**z,bytes_pct=np.median(a),diff_B=np.median(bt[ref]-bt.Reuse) if ref!='Local' else np.nan))
    for i in x.index:pairs.append([fam,name,stage,ref,int(primary),i,x.loc[i],y.loc[i],bt.Reuse.loc[i],bt[ref].loc[i]])
def holm(ef,ix,k):
    j=ef.loc[ix].sort_values('p').index
    ef.loc[j,k]=np.minimum(1,np.maximum.accumulate(np.arange(len(j),0,-1)*ef.loc[j,'p'].to_numpy()))
def grids():
    crossing=[];plans=[];spread=[]
    for fam,paths in [('Source',['raster?.csv','keyed.csv']),('Stream',['rows2?.csv','keys2.csv']),('Packed',['compact/rows2?.csv','compact/keys2.csv'])]:
        for name,f,keys,size in [('Image',paths[0],['rows','pattern','period','sweeps'],60),('Maps',paths[1],['reuse','shape','conflict','period'],120)]:
            a=stack(f);a['bytes']=a.up+a.down
            assert len(a)==20*size*5*5,(f,len(a))
            assert a.groupby(keys).seed.nunique().eq(20).all()
            g=a.groupby(['seed',*keys,'cycle'])
            assert g.arm.nunique().eq(5).all() and g.digest.nunique().eq(1).all()
            r=a[a.arm=='Reuse'];assert r.built.eq(r.cycle.isin([0,4]).astype(int)).all()
            # Neither legacy map arm includes preflight in its planning subcounter.
            cols=['ns','setup','plan','service','bytes']
            for phase,subset in [('cold',[0]),('hot',[1,2,3]),('edit',[4]),('total',list(range(5)))]:
                sub=a[a.cycle.isin(subset)]
                med=sub.groupby(['seed',*keys,'arm'])[cols].agg('sum' if phase=='total' else 'median')
                xx=med.groupby(level=[0,len(keys)+1]).sum().unstack()
                for ref in ['Hand','Prior','Local','Full' if name=='Image' else 'Worker']:
                    compare(fam,name,phase,xx,ref,phase=='total' and ref in ('Hand','Prior'))
                    v=med.ns.unstack()
                    ss=100*(1-v.Reuse/v[ref])
                    cell=ss.groupby(level=list(range(1,len(keys)+1))).median()
                    spread.append([fam,name,phase,ref,(cell>0).sum(),len(cell),cell.min(),cell.max()])
                for arm,d in sub.groupby('arm'):
                    plans.append([fam,name,phase,arm,*[d[c].median() for c in cols]])
            for count in [1,2,3,4,5]:
                xx=a[a.cycle<count].groupby(['seed','arm']).ns.sum().unstack()
                for ref in ['Hand','Prior']:
                    z=(1-xx.Reuse/xx[ref])*100
                    crossing.append([fam,name,count,ref,z.median(),(z>0).sum()])
    dump(pd.DataFrame(plans,columns='family work phase arm ns setup plan service bytes'.split()),'planning')
    dump(pd.DataFrame(spread,columns='family work phase ref wins cells min max'.split()),'cells')
    dump(pd.DataFrame(crossing,columns='family work count ref saving win'.split()),'prefix')
def census():
    m=['package','file','method','line'];p=m+['pre']
    d=read('fixed.csv')
    assert len(d)==39792 and d.seed.nunique()==21
    def build(x,legacy):
        x=x.copy();x['bytes']=x.up+x.down
        z=x[x.arm=='Full'].set_index(p)
        assert len(z)==1548 and len(z.groupby(level=m))==140
        sets={};b={};meta={}
        for tag in x.arm.unique():
            y=x[x.arm==tag].set_index(p).reindex(z.index)
            passed=(y.status.eq('ok')&(y.up<z.up)).groupby(level=m).all()
            sets[tag]=set(passed[passed].index)
            b[tag]=y.bytes;meta[tag]=[y.status.eq('trap').sum(),y.status.eq('wrong').sum(),y.status.ne('ok').sum()]
        for k in sets:
            if k in ('Closure','Full'):continue
            common=sets['Closure']&sets[k]
            ix=z.index.droplevel('pre').isin(common)
            q=b['Closure'][ix];r=b[k][ix];s=(q-r).groupby(level=m).sum()
            c=[legacy,k,len(sets['Closure']),len(sets[k]),len(common),len(sets[k]-sets['Closure']),len(sets['Closure']-sets[k]),ix.sum(),q.sum(),r.sum(),100*(1-r.sum()/q.sum()),(s>0).sum(),(s<0).sum(),s.median(),*meta[k]]
            table.append(c)
            if legacy=='common':
                timed=d[d.seed!=0].copy();timed['bytes']=timed.up+timed.down
                t=timed[timed.set_index(m).index.isin(common)]
                data=t.groupby(['seed','arm',*m])[['ns','bytes']].median()
                a=data.groupby(level=[0,1]).sum().unstack()
                f=data.ns.unstack('arm')
                frame=(a.ns.Closure-a.ns[k])/1e6
                time.append([k,frame.median(),(frame>0).sum(),(100*(1-a.ns[k]/a.ns.Closure)).median(),(f.Closure-f[k]).median()/1e3,a.ns.Closure.median()/1e6,a.ns[k].median()/1e6])
    table=[];time=[]
    build(d[d.seed==0],'common')
    old=read('../validation/replay.csv')
    skip=read('../auto/wire_audit.csv');skip=skip[skip.result.ne('skip')]
    old=old[old.arm.isin(['closure','selected','full'])&old.set_index(p).index.isin(skip.set_index(p).index)].copy()
    old['arm']=old.arm.map(dict(full='Full',selected='Prior',closure='Closure'))
    build(old,'original')
    dump(pd.DataFrame(table,columns='encoding arm closure admitted common added lost snapshots old_B new_B saving gain loss median_B trap wrong failed'.split()),'fixed')
    dump(pd.DataFrame(time,columns='arm ms_saved win pct_saved median_us old_ms new_ms'.split()),'fixed_t')
    table=[];time=[]
    d=read('widen.csv');assert len(d)==39792
    build(d[d.seed==0],'common')
    paired=d[d.seed==0].pivot(index=p,columns='arm',values='status')
    assert len(paired)==1548 and paired.Full.eq(paired.Refine).all()
    dump(paired.groupby(['Full','Closure','Prior','Refine']).size().reset_index(name='inputs'),'replay_outcomes')
    dump(pd.DataFrame(table,columns='encoding arm closure admitted common added lost snapshots old_B new_B saving gain loss median_B trap wrong failed'.split()),'widen')
    dump(pd.DataFrame(time,columns='arm ms_saved win pct_saved median_us old_ms new_ms'.split()),'widen_t')
def applications():
    d=stack('live?_*.csv')
    assert len(d)==3120
    ok=['returns','observed','final'];assert d[d.arm!='Stale'][ok].min().min()==1
    assert d.groupby(['stage','app','arm']).seed.nunique().eq(20).all()
    d['bytes']=d.up+d.down
    audit=d.groupby(['stage','app','arm']).agg(n=('ns','size'),returns=('returns','sum'),observed=('observed','sum'),final=('final','sum'),conflicts=('conflicts','sum'),carried=('carried','sum'),flushes=('flushes','sum'),rebuilt=('rebuilt','median'),setup=('setup','median')).reset_index()
    dump(audit,'checks')
    for app,z in d.groupby('app'):
        z=z[~z.arm.isin(['Barrier','Stale'])]
        assert z.groupby(['stage','seed','rep']).arm.nunique().eq(6).all()
        q=z.groupby(['stage','seed','arm'])[['ns','bytes']].median().groupby(level=[1,2]).sum().unstack()
        for ref in ('Closure','Hand','Eager','Fresh','Local'):
            compare('Version',app,'total',q,ref,app in ['Cache','MultinomialNB'] and ref in ('Closure','Hand'))
    d=stack('bound?_*.csv')
    assert len(d)==3840 and d[ok].min().min()==1
    assert d.groupby(['stage','app','seed','rep','cycle']).arm.nunique().eq(4).all()
    assert d[d.arm=='Reuse'].rebuilt.gt(0).eq(d[d.arm=='Reuse'].cycle==0).all()
    d['bytes']=d.up+d.down
    dump(d.groupby(['app','arm','stage','cycle'])[['ns','setup','plan','bytes','rebuilt']].median().reset_index(),'hot')
    partial=[]
    for app,z in d.groupby('app'):
        for k in range(1,5):
            v=z[z.cycle<k].groupby(['stage','seed','arm','rep']).ns.sum().groupby(level=[0,1,2]).median().groupby(level=[1,2]).sum().unstack()
            for ref in ['Closure','Hand','Fresh']:
                w=test(v.Reuse,v[ref])
                partial.append(dict(app=app,count=k,ref=ref,**w))
        for stage,mask in [('cold',z.cycle==0),('hot',z.cycle>0),('total',z.cycle>=0)]:
            a=z[mask].groupby(['stage','seed','arm','rep'])[['ns','bytes']].sum()
            q=a.groupby(level=[0,1,2]).median().groupby(level=[1,2]).sum().unstack()
            for ref in ['Closure','Hand','Fresh']:compare('Bound',app,stage,q,ref,stage=='total' and ref!='Fresh')
    dump(pd.DataFrame(partial),'bound_prefix')
def main():
    grids();census()
    rel=stack('releases/cases?.csv')
    view=rel.groupby(['step','app','version','arm']).agg(samples=('seed','count'),nodes=('nodes','first'),rebuilt=('rebuilt','first'),changed=('body_changed','first'),passed=('outcome',lambda x:(x=='ok').sum()),declined=('outcome',lambda x:(x=='refused').sum()),matched_return=('returns','sum'),matched_probe=('reads','sum'),matched_close=('close','sum')).reset_index()
    dump(view,'releases')
    if not '--grid' in args:applications()
    ef=pd.DataFrame(effects)
    for family in ef.family.unique():
        ix=(ef.family==family)&(ef.primary==1);assert ix.sum()==4
        holm(ef,ix,'holm')
    holm(ef,ef.family.isin(['Source','Stream','Packed'])&(ef.primary==1),'holm12')
    dump(ef,'effects')
    dump(pd.DataFrame(pairs,columns='family work stage ref primary seed ns other_ns bytes other_bytes'.split()),'pairs')
    print(ef[ef.primary==1][['family','work','ref','saving','lo','hi','win','bytes_pct','delta_ms','holm']].round(4).to_string(index=False))
if __name__=='__main__':main()

