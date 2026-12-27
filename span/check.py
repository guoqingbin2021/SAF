"""Offline checks. No upstream execution, cloud resources or network required."""
import tempfile,hashlib,json,sys,subprocess
from pathlib import Path
import pandas as pd,numpy as np
from refine import build
D=Path(__file__).resolve().parent
def verify():
    assert __debug__
    for k,h in json.load((D/'manifest.json').open()).items():assert hashlib.sha256((D/k).read_bytes()).hexdigest()==h
    assert build(D)==(D/'second.py').read_bytes()
    for k in ('','confirm/'):
        a=pd.read_csv(D/k/'loop/sessions.csv')
        for task in ['match','near','far']:
            b=pd.read_csv(D/k/task/'sessions.csv')
            # Stream identity uses input digests within environment and the
            # deterministic arm order, workload parameters and call counts across hosts.
            cols='app seed trial rank arm rounds carry changed'.split()
            assert a[cols].equals(b[cols]),task
            assert (b.groupby(['app','seed']).input.nunique()==1).all()
            assert b.groupby('app').input.nunique().eq(20).all()
    with tempfile.TemporaryDirectory() as t:
        out=Path(t)
        for py,params in [('regress',['regression.csv']),('guards',['guards.csv']),('native_summary',['.']),('report',['.']),('extra',['.']),('plot',['.'])]:
            subprocess.run([sys.executable,'-B',str(D/(py+'.py')),*map(lambda z:str(out/z),params)],check=True,stdout=subprocess.DEVNULL)
        for p in out.glob('*.csv'):
            pd.testing.assert_frame_equal(pd.read_csv(p),pd.read_csv(D/p.name),rtol=1e-8,atol=1e-9)
        assert (out/'spanhost.pdf').is_file()
    n=pd.read_csv(D/'rechecked.csv').query('eligible==1')
    z=n[n.method.isin(pd.read_csv(D/'natural.csv').method)]
    assert len(z)==381 and z.pre.sum()==z.fresh.sum()==381 and z.frozen.sum()==378 and z.strict.sum()==299
    assert z.partial.sum()==3 and len(n)==382
    m=pd.read_csv(D/'focused.csv')
    assert len(m)==280 and m.rev.nunique()==7 and m.groupby('id').seed.nunique().eq(20).all() and (m.stale=='AttributeError').all()
    assert (m[['manual','repaired','full']]==1).all().all()
    f=pd.read_csv(D/'fair.csv');ok=f.query("arm in ('Repair','Fresh','Hand')")
    assert len(ok)==4320 and ok.status.eq('match').all()
    v=pd.read_csv(D/'fixtures.csv').query("stub==0 and status=='witness'")
    assert len(v)==43 and v.project.nunique()==17 and v.revision.nunique()==36
    assert set(pd.read_csv(D/'older/files.csv').rev).isdisjoint(pd.read_csv(D.parent/'learn/files.csv').rev)
    # Independent numerical check of every reported time effect and direction.
    for name,g in pd.read_csv(D/'tests.csv').query("metric=='ns'").groupby('route'):
        times=pd.read_csv(D/name/'sessions.csv').groupby(['app','arm','seed']).ns.median()
        for r in g.itertuples():
            x=times.loc[r.app,r.arm].sort_index().values;y=times.loc[r.app,r.ref].sort_index().values
            assert len(x)==20 and np.isclose(r.save,np.median((y-x)*100/y),atol=1e-7)
            assert (x<y).sum()==r.wins
    print('Shared effects, row ownership, real version pairs, route samples, timing contrasts and figure generation verified.')
if __name__=='__main__':verify()

