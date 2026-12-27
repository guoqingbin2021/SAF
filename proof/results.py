"""Seed-paired contrasts. All values in source CSVs are ns unless named otherwise."""
from pathlib import Path
import numpy as np,pandas as pd
from scipy.stats import rankdata
import csv,sys,json
D=Path(__file__).resolve().parent
dst=Path(sys.argv[1]) if len(sys.argv)>1 else D/'summary'
dst.mkdir(exist_ok=True,parents=True)
def save(x,n):x.to_csv(dst/(n+'.csv'),index=False,float_format='%.12g')
def test(x,y):
    diff=(x-y);diff=diff[diff!=0]
    ranks=np.rint(2*rankdata(abs(diff))).astype(int)
    w=min(ranks[diff>0].sum(),ranks[diff<0].sum())
    a=np.array([1],np.int64)
    for k in ranks:
        a=np.pad(a,(0,k))+np.pad(a,(k,0))
    return min(1,2*a[:w+1].sum()/2**len(ranks))
def contrast(name,scope,k,v,metric,x,y):
    x,y=x.to_numpy(),y.to_numpy()
    assert len(x)==len(y)==20 and min(y)>0
    a=np.sort((1-x/y)*100)
    b=x[:,None]-y
    return dict(family=name,scope=scope,arm=k,ref=v,metric=metric,save=np.median(a),low=a[5],high=a[14],wins=(x<y).sum(),x=np.median(x)/1e6,y=np.median(y)/1e6,delta=np.median(y-x)/1e6,p=test(x,y),A12=((b<0)+.5*(b==0)).mean())
def adjust(r):
    t=sorted(r,key=lambda q:q['p']);v=0
    for i,u in enumerate(t):
        v=max(v,min(1,(len(t)-i)*u['p']));u['holm']=v
    return r
def services():
    cases=[];timings=[]
    for name,arm in [('test','Quick'),('fast','Fast'),('lease','Lease')]:
        rows=[]
        for app in ('MultinomialNB','Cache'):
            p=D/(name+'_'+app+'.csv')
            if not p.exists():break
            a=pd.read_csv(p)
            if a.seed.nunique()!=20:break
            assert a.groupby(['scene','arm','seed']).size().eq(32).all()
            assert a[['returns','observations','close']].eq(1).all().all()
            assert a.groupby(['seed','scene']).digest.nunique().eq(1).all()
            for k in ['ns','bind']:
                vals=a.groupby(['seed','arm'])[k].sum().unstack()
                for ref in (['Free','FreeReply','Closure','HandFree'] if k=='ns' else ['Free']):
                    rows.append(contrast(arm,app,arm,ref,k,vals[arm],vals[ref]))
            m=a[a.arm.isin([arm,'Free','HandFree'])].groupby(['seed','scene','batch'])[['up','down']]
            assert m.nunique().eq(1).all().all()
            for label,part in a.groupby('arm'):
                g=part.groupby('seed').sum(numeric_only=True)
                timings.append([name,app,label,np.median(g.ns)/1e6,g.bind.median()/1e6,part[part.kind.isin(['hit','lease','given'])].bind.median()/1000,part[part.kind=='build'].bind.median()/1000,part[part.kind=='edit'].bind.median()/1000,len(part),g.up.sum()+g.down.sum(),part.ns.quantile(.95)/1e6])
        if len(rows)==10:cases+=adjust(rows)
    save(pd.DataFrame(cases),'binding')
    save(pd.DataFrame(timings,columns='round app arm time_ms bind_ms repeat_us build_us edit_us batches bytes p95_ms'.split()),'breakdown')
def routes():
    stats=[];profiles=[];hosts=[];sensitivity=[]
    for path in sorted((D/'route').rglob('sessions.csv')):
        root=path.parent;meta=json.loads((root/'run.json').read_text())
        assert meta['complete']
        a=pd.read_csv(path);case='initial' if root.parent.name=='initial' else meta['peer']
        hosts.append(dict(route=case,cores=meta['host']['cores'],worker=meta['worker']['cores'],client=meta['host']['cpu'],remote=meta['worker']['cpu'],ratio=np.median(meta['host']['parallel_ns'])/np.median(meta['worker']['parallel_ns']),rtt=np.median(meta['rtt'])/1e6,jitter=(np.quantile(meta['rtt'],.95)-np.quantile(meta['rtt'],.05))/1e6,probe_mbps=8*131072*1000/np.median(meta['transfer'])))
        assert len(a)==2800 and a.groupby(['app','seed','arm']).size().eq(2).all()
        assert a[['returns','observe','state']].eq(1).all().all()
        r=[];freebounds=[]
        for app,chunk in a.groupby('app'):
            g=chunk.groupby(['seed','arm']).median(numeric_only=True)
            t=g.ns.unstack();b=(g.up+g.down).unstack()
            for v in ('Local','Full','Closure','Free','HandFree'):
                z=contrast(case,app,'SAF',v,'ns',t.SAF,t[v])
                z['bytes']=100*np.median(1-b.SAF/b[v]) if v!='Local' else None
                r.append(z)
            # Give Closure a deliberately generous time credit. No claim that this is an observed policy.
            base=chunk[chunk.arm=='Closure'].copy()
            base['credit']=base.ns-base.plan
            freebounds.append(contrast(case,app,'SAF','ClosureLessPlan','ns',t.SAF,base.groupby('seed').credit.median().reindex(t.index)))
            for arm,part in chunk.groupby('arm'):
                q=g.xs(arm,level='arm').median()
                profiles.append([case,app,arm,q.ns/1e6,q.up,q.down,q.plan/1e6,q.prep/1e6,q.codec/1e6,q.compute/1e6,q.residual/1e6,q['peak'],q.worker_peak,part.ns.quantile(.95)/1e6,q.carried,q.reused])
        stats+=adjust(r);sensitivity+=adjust(freebounds)
    save(pd.DataFrame(stats),'routes')
    save(pd.DataFrame(sensitivity),'sensitivity')
    save(pd.DataFrame(profiles,columns='route app arm time_ms up down plan_ms prep_ms codec_ms compute_ms residual_ms client_KiB worker_KiB p95_ms carry reused'.split()),'transport')
    save(pd.DataFrame(hosts),'hosts')
def ready():
    stats=[];details=[]
    for path in sorted((D/'ready').rglob('sessions.csv')):
        meta=json.loads((path.parent/'run.json').read_text());route=meta['peer']
        a=pd.read_csv(path)
        assert meta['complete'] and route==path.parent.name
        assert set(a.seed)==set(range(17801,17821)) and len(a)==1400
        assert a.groupby(['app','seed','trial','arm']).size().eq(1).all()
        assert a[['returns','observe','state']].eq(1).all().all()
        assert a.groupby(['app','seed','trial']).arm.nunique().eq(5).all()
        r=[]
        for app,chunk in a.groupby('app'):
            g=chunk.groupby(['seed','arm']).median(numeric_only=True)
            t=g.ns.unstack();b=(g.up+g.down).unstack()
            for ref in ('Closure','EagerMirror','ReadyMirror','HandFree'):
                z=contrast(route,app,'SAF',ref,'ns',t.SAF,t[ref])
                z['bytes']=100*np.median(1-b.SAF/b[ref]);r.append(z)
            for arm,part in chunk.groupby('arm'):
                q=g.xs(arm,level='arm').median()
                details.append([route,app,arm,q.ns/1e6,q.up,q.down,q.plan/1e6,q.prep/1e6,q.codec/1e6,q.compute/1e6,q.residual/1e6,q['peak'],q.worker_peak,part.ns.quantile(.95)/1e6,q.carried,q.reused])
        assert len(r)==28
        stats+=adjust(r)
    save(pd.DataFrame(stats),'ready')
    save(pd.DataFrame(details,columns='route app arm time_ms up down plan_ms prep_ms codec_ms compute_ms residual_ms client_KiB worker_KiB p95_ms carry reused'.split()),'ready_detail')
def fair():
    a=pd.read_csv(D/'fair.csv');w=pd.read_csv(D/'wire.csv')
    jobs=json.loads((D.parent/'traceplan/selected.json').read_text())
    out=[]
    for i,g in a.groupby('id'):
        d=jobs[str(i)]
        if len(g)!=280:continue
        r={k:d[k] for k in ('project','rev','cls','fn','indirect')};r['id']=i
        for j,u in g.groupby('endpoint'):
            for arm,x in u.groupby('arm'):
                assert len(x)==20
                r['ok'+str(j)+arm]=int(x.status.eq('match').all())
            m=u[u.arm=='Fresh']
            r['strict'+str(j)]=int((m.kept<m.fields).all())
            r['n'+str(j)]=m.fields.iloc[0];r['kept'+str(j)]=m.kept.iloc[0]
        wire=w[w.id==i];r['wire']=int(len(wire)==200 and wire.status.eq('match').all())
        if r['wire']:
            for k,u in wire.groupby('arm'):
                v=u.groupby('seed')[['ns','up','down']].sum()
                r[k+'_bytes']=(v.up+v.down).median();r[k+'_us']=v.ns.median()/1000
        out.append(r)
    save(pd.DataFrame(out),'versions')
def upstream():
    out=[]
    for p in [D,D/'second',D/'third',D/'holdout']:
        if not (p/'suite.csv').exists():continue
        x=pd.read_csv(p/'replay.csv');s=pd.read_csv(p/'suite.csv')
        g=json.loads((p/'plans.json').read_text())
        for project,(a,b) in g.items():
            valid=s[s.project==project].exit.eq(0).all()
            for key in set(a)&set(b):
                part=x[(x.project==project)&(x.method==key)&(x.status=='paired')]
                before=part[part.endpoint==0];after=part[part.endpoint==1]
                if before.empty or after.empty:continue
                old=a[key];now=b[key]
                out.append([p.name,project,key,int(valid),int(old['deps']!=now['deps']),len(before),len(after),int(before.fresh.eq('match').all()),int(after.frozen.eq('match').all()),int(after.fresh.eq('match').all()),int((after.kept<after.fields).all()),int(now['mask'] is None),len(now['helper']),len([k for k in now['deps'] if k.startswith('$')]),after.continuation.eq('match').sum()])
    save(pd.DataFrame(out,columns='panel project method eligible changed old_n new_n predecessor frozen revised strict full helper external follows'.split()).sort_values(['panel','project','method']),'paired')
if __name__=='__main__':services();routes();ready();fair();upstream()

