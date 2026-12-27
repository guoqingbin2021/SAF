"""Offline verification of the repaired studies and primary paired statistics."""
import sys,subprocess,tempfile,hashlib,json
import numpy as np,pandas as pd
from pathlib import Path
from scipy.stats import rankdata
D=Path(__file__).resolve().parent
def read(n):return pd.read_csv(D/(n+'.csv'))
def main():
    assert __debug__
    for row in (D/'lock.txt').read_text().splitlines():
        h,name=row.split()
        assert hashlib.sha256((D/name).read_bytes()).hexdigest()==h
    for f in ['epoch','guard/before']:
        if f=='epoch':continue
        old=json.loads((D/'preceding/freeze.json').read_text())
        for name in ['keys2.py','rows2.py','stream.py','packed.py','speed.py']:
            assert hashlib.sha256((D/'before'/name).read_bytes()).hexdigest()==old[name]
    assert len(read('before'))==80 and read('before').returns.sum()==0
    x=read('cutover')
    assert len(x)==880 and x.ok.eq(1).all() and x.settled.sum()==80
    q=read('projects');w=read('writers');r=read('roles')
    assert len(q)==87 and q.version.notna().sum()==77
    assert q.methods.sum()==102891 and len(w)==q.writers.sum()==1332
    assert len(w[w.status=='plain'])==len(r)==51
    assert w[w.status=='plain'].project.nunique()==19
    assert r.cases.sum()==1000 and r.fn.eq('__setitem__').sum()==16
    assert set(r[r.status=='live'].cls)==set(read('independent').app)
    assert r[r.status=='live'].project.nunique()==6
    assert read('transitions').project.nunique()==18
    a=read('witness')
    assert a[a.ctor==False].id.nunique()==20
    assert a[(a.arm=='Stale')&(a.ctor==False)].outcome.value_counts().to_dict()==dict(match=30,trap=320,different=50)
    assert a[(a.arm=='Stale')&(a.ctor==False)&(a.unchanged==1)].outcome.eq('trap').all()
    for n in ['resident_Cache','resident_MultinomialNB','native','independent']:
        b=read(n);assert b[['returns','reads','close']].min().min()==1
        if n.startswith('resident'):
            c=b[(b.diagnostic==0)&(b.arm=='Closure')]
            assert c.opens.eq(((c.session==1)|((c.policy=='reload')&(c.session%8==1))).astype(int)).all()
            assert len(b[b.diagnostic==1])==3200
            assert b[(b.arm=='Auto')&(b.diagnostic==1)].flush.eq(2).all()
    with tempfile.TemporaryDirectory() as z:
        t=Path(z)
        def run(name,dest):
            a=subprocess.run([sys.executable,'-B',str(D/(name+'.py')),str(dest)],capture_output=True)
            if a.returncode:print(a.stderr.decode(errors='replace')[-1800:])
            a.check_returncode()
        run('analysis',t)
        for f in (D/'summary').glob('*.csv'):
            assert f.read_text().splitlines()==(t/f.name).read_text().splitlines(),f
        run('plots',t)
        assert {i.stem for i in t.glob('*.pdf')}=={'resident','independent'}
        for script,n in [('before_trial','before'),('cutover','cutover')]:
            run(script,t/(n+'.csv'))
            assert (D/(n+'.csv')).read_text().splitlines()==(t/(n+'.csv')).read_text().splitlines()
    f=read('summary/effects');p=read('summary/pairs')
    f=f[f.primary==1]
    assert len(f)==24
    for a in f.itertuples():
        sel=p[(p.study==a.study)&(p.app==a.app)&(p.ref==a.ref)]
        assert len(sel)==sel.seed.nunique()==20
        x=sel.ns.to_numpy();y=sel.other_ns.to_numpy()
        sav=np.sort((1-x/y)*100)
        assert np.allclose([a.saving,a.lo,a.hi,a.delta_ms],[np.median(sav),sav[5],sav[14],np.median(y-x)/1e6])
        diff=y-x;diff=diff[diff!=0]
        ranks=rankdata(np.abs(diff));v=ranks[diff>0].sum()
        values=np.zeros(1)
        for k in ranks:values=np.concatenate([values,values+k])
        assert abs(a.p-min(1,2*np.mean(values<=min(v,ranks.sum()-v))))<1e-10
    for _,group in f.groupby('study'):
        g=group.sort_values('p')
        assert np.allclose(g.holm,np.minimum(1,np.maximum.accumulate(g.p.to_numpy()*np.arange(len(g),0,-1))))
    print('Verified 24 new exact sign tests, both figures, screening, all reported sessions and the 80/880 live regressions.')
if __name__=='__main__':main()
