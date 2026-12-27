"""Offline check of the actual callback counterexample and all frozen analyses."""
from pathlib import Path
import tempfile,sys,subprocess,csv,hashlib,math
import numpy as np,pandas as pd
from scipy.stats import rankdata
D=Path(__file__).resolve().parent
def check():
    assert __debug__
    for p in list(D.glob('*.lock'))+[D/'lock.txt']:
        for line in p.read_text().splitlines():
            h,k=line.split()
            assert hashlib.sha256((D.parent/k).read_bytes()).hexdigest()==h,k
    def read(k):return pd.read_csv(D/(k+'.csv'))
    m=read('observations')
    assert len(m)==160 and sum(m.observations==0)==20 and m[m.scenario!='Prior'].observations.min()==1
    assert sum(m.drained>0)==100
    b=read('fallback')
    assert len(b)==40 and b.groupby('app').seed.nunique().eq(20).all() and (b.local==20).all()
    a=read('projects');w=read('writers');r=read('roles')
    assert len(a)==430 and a.methods.sum()==240382 and len(w)==3903 and w.status.eq('plain').sum()==98
    assert len(r)==31 and set(r[r.role=='adapted'].cls)==set(read('extra').app)
    assert len(read('extra'))+len(read('methods'))==17280
    assert len(read('methods'))==9600
    for name in ('Cache','MultinomialNB'):
        assert len(read(name))==len(read('cohort_'+name))==51200
        assert read('cohort_'+name).groupby('seed')['rank'].nunique().eq(10).all()
    with tempfile.TemporaryDirectory() as folder:
        z=Path(folder)
        for fn,target in [('observe',z/'observations.csv'),('report',z),('charts',z)]:
            subprocess.run([sys.executable,'-B',str(D/(fn+'.py')),str(target)],check=True,stdout=subprocess.DEVNULL)
        for p in list((D/'summary').glob('*.csv'))+[D/'observations.csv']:
            assert p.read_text('utf8').splitlines()==(z/p.name).read_text('utf8').splitlines(),p
        assert {i.stem for i in z.glob('*.pdf')}=={'gate','descriptor'}
    effects=read('summary/effects');pairs=read('summary/pairs')
    primary=effects[effects.primary==1]
    assert len(primary)==19 and len(pairs)==380
    for r in primary.itertuples():
        g=pairs[(pairs.study==r.study)&(pairs.app==r.app)&(pairs.method==r.method)&(pairs.ref==r.ref)]
        assert g.seed.nunique()==len(g)==20
        x=g.ns.to_numpy();y=g.ref_ns.to_numpy()
        diff=y-x;z=diff[diff!=0];s=np.sort(100*(1-x/y))
        assert np.allclose([r.saving,r.lo,r.hi,r.delta_ms],[np.median(s),s[5],s[14],np.median(diff)/1e6])
        ranks=rankdata(abs(z));v=ranks[z>0].sum();totals=np.array([0.])
        for w in ranks:totals=np.concatenate([totals,totals+w])
        p=min(1.,2*np.mean(totals<=min(v,ranks.sum()-v)))
        assert math.isclose(p,r.p) and math.isclose(np.median(100*(1-g.B/g.ref_B)),r.bytes)
        assert math.isclose(r.A12,sum(1 if a<b else .5 if a==b else 0 for a in x for b in y)/400)
    for _,g in primary.groupby('study'):
        q=g.sort_values('p')
        assert np.allclose(q.holm,np.minimum(1,np.maximum.accumulate(q.p.to_numpy()*np.arange(len(q),0,-1))))
    print('Verified 19 exact signed-rank tests, two new figures, 222080 timed batches, and 20 archived/140 revised callback streams.')
if __name__=='__main__':check()
