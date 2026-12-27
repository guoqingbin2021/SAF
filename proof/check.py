"""Reproduce the local checks from a clean evidence archive with no network access."""
import sys,tempfile,subprocess,json,hashlib,itertools,statistics
from pathlib import Path
import pandas as pd, numpy as np
from scipy.stats import rankdata
D=Path(__file__).resolve().parent
def read(path):return pd.read_csv(D/(path+'.csv'))
def run(name,*args):subprocess.run([sys.executable,'-B',str(D/name),*map(str,args)],check=True,cwd=D.parent)
def checks():
    assert __debug__
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        for n,m in [('aliases','aliases'),('../traceplan/edges','edges')]:
            run(n+'.py',p/(m+'.csv'))
            assert (D/(m+'.csv')).read_text()==(p/(m+'.csv')).read_text()
        a=read('aliases')
        assert len(a)==20020 and len(a.query("group=='alias' and status=='pass'"))==7000
        assert a.query("group=='alias'").stale.sum()==4454
        g=read('guardtest')
        assert g.groupby(['binder','app','case']).seed.nunique().eq(20).all() and len(g)==960 and (g.result=='cancel').sum()==720
        assert read('contracts').status.value_counts().to_dict()=={'ok':360,'refused':120}
        c=read('events')
        assert c.query("arm=='Stale'").status.value_counts().to_dict()=={'different':40,'match':60,'exception':380}
        t=read('summary/versions');assert len(t)==36 and t.ok0Frozen.sum()==36
        inv=t.query('ok1Frozen==0')
        assert set(inv.id)=={149,150,151,496,497,500,670,1483,1486}
        assert inv.rev.nunique()==4 and inv.strict1.sum()==5 and inv.query('strict1==1').rev.nunique()==2
        assert t.query('ok0DirectOld==0 and ok1DirectOld==0').shape[0]==8
        assert t.strict1.sum()==12 and t.ok1Repair.sum()==t.ok1Fresh.sum()==t.ok1Hand.sum()==36
        good=t[t.wire==1];assert len(good)==29 and (good.Repair_bytes<good.Full_bytes).sum()==11
        assert (good.Repair_us>=good.Full_us).all() and (good.Repair_bytes>=good.Closure_bytes).all()
        q=read('summary/paired')
        for key,expect in [('third',(13,354,213,110,229,2574)),('holdout',(4,27,5,8,17,226))]:
            m=q.query('panel==@key and eligible==1')
            assert (m.project.nunique(),len(m),m.changed.sum(),m.strict.sum(),m.full.sum(),m.follows.sum())==expect
            assert (m[['predecessor','frozen','revised']]==1).all().all()
            assert read(key+'/replay').fresh.dropna().eq('match').all()
        a=read('returns');assert len(a)==180 and len(a.query("decision=='return'"))==156 and a.query("decision=='return'").fingerprint.nunique()==5
        for typ in ['test','fast','lease']:
            for app in ['Cache','MultinomialNB']:
                name=typ+'_'+app
                z=read(name)
                assert z.groupby('scene').digest.nunique().eq(20).all()
                z=read(name+'_idx')
                for scene in ('keep','reviews','dense'):
                    sets=[set(row.split()) for row in z[z.scene==scene].indices]
                    assert len(sets)==20
                    j=statistics.median(len(a&b)/len(a|b) for a,b in itertools.combinations(sets,2))
                    print(name,scene,round(j,4))
        for name in ['route','route/initial']:
            v=D/name
            h=json.loads((v/'manifest.json').read_text())
            assert h['runner.py']==hashlib.sha256((v/'runner.py').read_bytes()).hexdigest()
            assert h['link.py']==hashlib.sha256((D/('route/reuse_proof.py' if name=='route' else '../traceplan/link_proof.py')).read_bytes()).hexdigest()
        a=read('route/loop/sessions')
        for k,u in a.groupby('app'):
            assert set(u.seed)==set(range(17701,17721)) and (u[u.arm=='SAF'].reused==dict(Retry=1,Specifier=3).get(k,0)).all()
        run('results.py',p/'stats')
        for f in (D/'summary').glob('*.csv'):
            pd.testing.assert_frame_equal(pd.read_csv(f),pd.read_csv(p/'stats'/f.name),check_exact=False,rtol=1e-9)
        # Independently enumerate signed sums for every new route and the corresponding local sessions.
        for route in ['loop','match','near','far']:
            z=read('route/'+route+'/sessions')
            meta=json.loads((D/'route'/route/'run.json').read_text())
            assert meta['complete'] and meta['peer']==route and len(meta['rtt'])==12
            if route!='loop':
                assert meta['host']['cores']==2 and meta['worker']['cores']==(2 if route=='match' else 8)
                assert meta['host']['numpy']==meta['worker']['numpy']=='1.26.4'
            assert (z[['returns','observe','state']]==1).all().all()
            assert z[['app','seed','trial','rank','arm','carried','reused']].equals(a[['app','seed','trial','rank','arm','carried','reused']])
            t=read('summary/routes').query("family==@route")
            assert len(t)==35
            raw=[]
            for k,u in z.groupby('app'):
                m=u.groupby(['seed','arm']).ns.median().unstack()
                assert len(m)==20
                for r in t[t.scope==k].itertuples():
                    x=m.SAF.to_numpy();y=m[r.ref].to_numpy();d=x-y;d=d[d!=0]
                    rank=np.rint(2*rankdata(abs(d))).astype(int)
                    sums=np.array([0],dtype=np.int16)
                    for i in rank:sums=np.concatenate([sums,sums+int(i)])
                    threshold=abs(rank[d>0].sum()-rank[d<0].sum())
                    pv=np.mean(abs(2*sums-rank.sum())>=threshold)
                    raw.append((pv,r.holm))
                    assert np.isclose(pv,r.p,atol=1e-13)
                    lo,med,hi=np.percentile(100*(y-x)/y,[500/19,50,1400/19])
                    np.testing.assert_allclose([lo,med,hi],[r.low,r.save,r.high],atol=1e-9)
            largest=0
            for i,(pv,h) in enumerate(sorted(raw)):
                largest=min(1,max(largest,(35-i)*pv))
                assert np.isclose(largest,h,atol=1e-13)
            print(route,len(z),'sessions, paired intervals, signed ranks and Holm verified')
        from route.ready import build
        digest=hashlib.sha256(build(D/'route')).hexdigest()
        for route in ['loop','match','near','far']:
            z=read('ready/'+route+'/sessions')
            meta=json.loads((D/'ready'/route/'run.json').read_text())
            assert meta['client_source']==digest and meta['complete']
            assert z[['app','seed','trial','rank','arm','carried','reused']].equals(read('ready/loop/sessions')[['app','seed','trial','rank','arm','carried','reused']])
            assert set(z.arm)=={'Closure','EagerMirror','ReadyMirror','SAF','HandFree'}
            f=read('summary/ready').query('family==@route')
            assert len(f)==28
            raw=[]
            assert (z[z.arm=='SAF'].groupby('app').carried.min().drop('Dense')>0).all()
            assert z[(z.arm=='SAF')&(z.app=='Dense')].carried.eq(0).all()
            for key,v in z.groupby('app'):
                times=v.groupby(['seed','arm']).ns.median().unstack()
                for row in f[f.scope==key].itertuples():
                    w=times[row.ref];x=times.SAF
                    assert np.isclose(row.save,statistics.median((w-x)*100/w),atol=1e-8)
                    assert row.wins==int((w>x).sum())
                    diff=(w-x).to_numpy();diff=diff[diff!=0]
                    ranks=(rankdata(abs(diff))*2).astype('int16')
                    dist=np.array([0],dtype='int16')
                    for v in ranks:dist=np.concatenate((dist+v,dist-v))
                    pv=np.mean(abs(dist)>=abs((np.sign(diff)*ranks).sum()))
                    raw.append((pv,row.holm))
                    assert abs(pv-row.p)<1e-10
            lim=0
            for j,(pv,corrected) in enumerate(sorted(raw)):
                lim=min(1,max(lim,pv*(28-j)))
                assert abs(lim-corrected)<1e-10
            print(route,'ready field controls verified')
        run('figures.py',p/'fig')
        assert len(list((p/'fig').glob('*.pdf')))==4
        print('Alias, binding, matched migration, release-level denominators, paired timing and new figures verified.')
if __name__=='__main__':checks()
