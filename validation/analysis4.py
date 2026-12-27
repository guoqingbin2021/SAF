"""Recompute descriptive and paired results from the fixed records."""
import pandas as pd,numpy as np,sys,hashlib,itertools,math
from scipy.stats import rankdata
from pathlib import Path
D=Path(__file__).resolve().parent
E=D.parent
OUT=Path(sys.argv[1]) if len(sys.argv)>1 else D/'summary'
OUT.mkdir(exist_ok=True,parents=True)
def save(d,name):
    d.to_csv(OUT/(name+'.csv'),index=False,float_format='%.12g',lineterminator='\n')
def test(x,y):
    x=np.array(x);y=np.array(y)
    d=y-x;z=d[d!=0]
    w=np.rint(2*rankdata(abs(z))).astype(int);v=w[z>0].sum()
    a=np.array([1],dtype=np.int64)
    for k in w:a=np.pad(a,(0,k))+np.pad(a,(k,0))
    p=min(1.,2*a[:int(min(v,w.sum()-v))+1].sum()/a.sum())
    s=sorted((1-x/y)*100)
    return dict(n=len(s),win=int((d>0).sum()),tie=int((d==0).sum()),saving=np.median(s),lo=s[5],hi=s[14],
        ms=np.median(x)/1e6,control_ms=np.median(y)/1e6,delta_ms=np.median(y-x)/1e6,p=p,
        A12=((y[:,None]>x)+.5*(y[:,None]==x)).mean())
def timing():
    m=pd.read_csv(D/'maps.csv');a=pd.concat([pd.read_csv(D/f'images{i}.csv') for i in range(4)])
    trials=[];effects=[]
    for ws,raw,features,candidate,controls in [('map',m,['reuse','shape','conflict','period'],'Switch',['ManualSwitch','Old']),('image',a,['rows','pattern','period','sweeps'],'SAF',['Full','Now','Field','Hand'])]:
        keys=['seed']+features
        assert len(raw)==(43200 if ws=='map' else 21600)
        assert raw.groupby(keys+['arm']).rep.nunique().eq(3).all()
        assert raw.groupby(keys+['rep']).arm.nunique().eq(6).all()
        assert raw.groupby(keys)['digest' if ws=='image' else 'trace'].nunique().eq(1).all()
        assert raw.groupby(features).seed.nunique().eq(20).all()
        raw['bytes']=raw.up+raw.down
        med=raw.groupby(keys+['arm'])[['ns','bytes','up','down','planning' if ws=='map' else 'plan']].median().reset_index()
        save(med,ws+'_med')
        if ws=='image':
            marginal=[]
            for axes in [['rows'],['period'],['pattern','sweeps']]:
                wide=med.groupby(axes+['seed','arm']).ns.sum().unstack('arm')
                for ctl in ('Full','Now','Hand'):
                    z=100*(1-wide.SAF/wide[ctl])
                    for key,group in z.groupby(level=0 if len(axes)==1 else list(range(len(axes)))):
                        v=np.sort(group.to_numpy())
                        assert len(v)==20
                        marginal.append(['+'.join(axes),str(key),ctl,np.median(v),v[5],v[14]])
            save(pd.DataFrame(marginal,columns=['factor','level','ref','saving','lo','hi']),'sensitivity')
        total=med.groupby(['seed','arm'])[['ns','bytes']].sum().unstack('arm')
        for ctl in controls+['Local']:
            x=total.ns[candidate];y=total.ns[ctl]
            z=total.bytes[candidate];u=total.bytes[ctl]
            bsave=np.nan if ctl=='Local' else np.median(100*(1-z/u))
            effects.append(dict(work=ws,arm=candidate,ref=ctl,primary=int(ctl!='Local'),bytes_pct=bsave,**test(x,y)))
            for sid in x.index:
                trials.append([ws,sid,candidate,ctl,x[sid],y[sid],z[sid],u[sid]])
    ef=pd.DataFrame(effects)
    ix=ef[ef.primary==1].sort_values('p').index
    ef.loc[ix,'holm']=np.minimum(1,np.maximum.accumulate(ef.loc[ix,'p'].values*np.arange(6,0,-1)))
    save(ef,'effects');print(ef.round(5).to_string(index=False))
    save(pd.DataFrame(trials,columns='work seed arm ref ns control_ns bytes control_bytes'.split()),'pairs')
    coverage=m[(m.arm=='Switch')&(m.rep==0)]
    assert coverage.trace.nunique()==len(coverage)
    save(coverage.groupby(['reuse','conflict'])[['hits','kills','reread','pending','probes']].sum().reset_index(),'stress')
    print('coverage',len(coverage),coverage[['hits','kills','reread','probes']].sum().to_dict())
    assert (coverage.hits==coverage.reuse*.8).all() and (coverage.kills==coverage.conflict/10).all()
    print('calls',len(m)*176,len(a)*16,'totals',len(m),len(a))
def replay():
    k=['package','file','method','line'];p=k+['pre']
    audit=pd.read_csv(E/'auto/wire_audit.csv')
    times=pd.read_csv(E/'auto/wire_times.csv')
    d=pd.read_csv(D/'replay.csv')
    assert len(audit)==1605 and len(d)==len(audit)*10
    for tag,items in d.groupby('arm',sort=False):
        assert items[p].reset_index(drop=True).equals(audit[p])
    ok=audit[audit.result!='skip'].groupby(k).result.apply(lambda x:x.eq('ok').all())
    ids=set(ok[ok].index)
    snap=audit[audit.set_index(k).index.isin(ids)&audit.result.eq('ok')].copy()
    snap['type']=np.where(snap.plan.str.endswith('_keys'),'key',snap.plan)
    table=snap.groupby(k).agg(plan=('type','first'),states=('pre','size'),mutable=('changed','max')).reset_index()
    save(table,'membership')
    print('scope',table.groupby('plan')[['states','mutable']].agg({'states':['size','sum'],'mutable':'sum'}).to_string())
    t=times[times.set_index(k).index.isin(ids)].copy()
    t['bytes']=t.up+t.down
    amounts=t.groupby('arm').bytes.sum()
    zz=t.groupby(p+['arm'])[['ns','bytes']].median().unstack('arm')
    diff=pd.DataFrame({c:zz[c].Full-zz[c].Partial for c in ['ns','bytes']}).groupby(k).median()
    save(diff.reset_index(),'absolute')
    print('framed',amounts.to_dict(),1-amounts.Partial/amounts.Full,'medians',diff.median().to_dict())
    # Same attempted records for every policy. Never include the original calibration skips.
    v=d[d.arm=='full'].reset_index(drop=True)
    stats=[];sets={}
    for tag,x in d.groupby('arm'):
        x=x.reset_index(drop=True)
        x['pass']=x.status.eq('ok')&(x.up<v.up)
        x['use']=audit.result.ne('skip')
        x.loc[x.use].groupby(k).size()
        good=x[x.use].groupby(k)['pass'].all()
        sets[tag]=set(good[good].index)
        matched=x[x.use&x.set_index(k).index.isin(ids)]
        stats.append(dict(arm=tag,records=x.use.sum(),unavailable=(x.use&x.status.isin(['refused','ineligible'])).sum(),
            traps=(x.use&x.status.eq('trap')).sum(),wrong=(x.use&x.status.eq('wrong')).sum(),
            pass_states=(x.use&x['pass']).sum(),passed=good.sum(),matched_down=matched.down.sum()))
    stats=pd.DataFrame(stats)
    stats['extra_direct']=[len(sets[i]-sets['direct']) for i in stats.arm]
    prior=sets['direct']|sets['closure']
    stats['extra_fields']=[len(sets[i]-prior) for i in stats.arm]
    save(stats,'ablation')
    print('ablation',stats.to_string(index=False),'union',len(prior),len(set.union(*sets.values())))
    print('success identifiers overlap',len(ids&sets['selected']))
def checks():
    d=pd.concat([pd.read_csv(x) for x in sorted(D.glob('order_*.csv'))])
    assert d.intermediate.min()==d.close.min()==1
    assert d[d.version.isin(['fixed','cloud'])].result.min()==1
    save(d.groupby(['version','engine','arm','consumer']).result.agg(['sum','size']).reset_index(),'order')
    c=pd.read_csv(D/'legacy_traces.csv')
    assert len(c)==80 and c.trace.nunique()==40 and c.hits.sum()==c.pending.sum()==0
    v=pd.read_csv(D/'versions.csv');assert v.groupby(['case','arm']).seed.nunique().eq(20).all()
    vv=v.groupby(['case','repo','method','arm','outcome']).size().reset_index(name='n');save(vv,'repair')
    print(v.groupby(['arm','outcome']).size().to_string())
if __name__=='__main__':timing();replay();checks()
