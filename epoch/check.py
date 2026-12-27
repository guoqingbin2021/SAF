"""Independent checks on the released rows. No third-party object loads."""
from pathlib import Path
import sys,tempfile,subprocess,hashlib,json
import numpy as np,pandas as pd
from scipy.stats import rankdata
D=Path(__file__).resolve().parent
def test():
    assert __debug__
    for n,h in json.loads((D/'freeze.json').read_text()).items():
        p=D.parent/'adapt/archive'/n if n in ('upstream.py','linked.py') else D/n
        assert hashlib.sha256(p.read_bytes()).hexdigest()==h,n
    with tempfile.TemporaryDirectory() as tmp:
        q=Path(tmp)
        subprocess.run([sys.executable,'-B',str(D/'summarize.py'),tmp],stdout=subprocess.DEVNULL,check=True)
        for p in (D/'summary').glob('*.csv'):
            assert p.read_text().splitlines()==(q/p.name).read_text().splitlines(),p
        subprocess.run([sys.executable,'-B',str(D/'plots.py'),tmp],check=True)
        assert {x.stem for x in q.glob('*.pdf')}=={'bindings','upstream'}
        f=pd.read_csv(q/'effects.csv');z=pd.read_csv(q/'pairs.csv');f=f[f.primary==1]
        assert len(f)==20
        for r in f.itertuples():
            s=z[(z.family==r.family)&(z.work==r.work)&(z.ref==r.ref)&(z.stage==r.stage)]
            assert s.seed.nunique()==len(s)==20
            x=s.ns.to_numpy();y=s.other_ns.to_numpy()
            d=y-x;saved=np.sort(100*(1-x/y))
            assert np.allclose([r.saving,r.lo,r.hi,r.delta_ms],[np.median(saved),saved[5],saved[14],np.median(d)/1e6])
            w=rankdata(abs(d[d!=0]));obs=w[d[d!=0]>0].sum()
            signs=np.zeros(1)
            for v in w:signs=np.concatenate((signs,signs+v))
            assert abs(r.p-min(1,2*np.mean(signs<=min(obs,w.sum()-obs))))<1e-10
        for block,col in [(g,'holm') for _,g in f.groupby('family')]+[(f[f.family.isin(['Source','Stream','Packed'])],'holm12')]:
            b=block.sort_values('p');assert np.allclose(b[col],np.minimum(1,np.maximum.accumulate(b.p.to_numpy()*np.arange(len(b),0,-1))))
    def join(glob):return pd.concat(map(pd.read_csv,sorted(D.glob(glob))))
    r=join('releases/cases*.csv')
    assert r[r.arm=='Stale'].close.eq(1).all()
    assert len(r[r.outcome=='refused'])==6
    assert len(r[(r.arm=='Stale')&(r.outcome=='mismatch')])==70
    for key in ['Fresh','Reuse','Hand']:
        x=r[r.arm==key]
        assert len(x)==460 and x.outcome.eq('ok').all() and x.groupby(['app','version']).seed.nunique().eq(20).all()
    x=r[(r.arm=='Reuse')&(r.step>0)]
    assert x.rebuilt.sum()==80 and x.body_changed.sum()==60
    for glob in ['live?_*.csv','bound?_*.csv']:
        d=join(glob)
        assert d.groupby(['stage','app','arm']).seed.nunique().eq(20).all()
        if glob.startswith('live'):
            b=d[d.arm=='Stale'];assert (b.returns.sum(),b.observed.sum(),b.final.sum())==(20,69,80)
            a=d[d.arm=='Barrier'];assert len(a)==160 and a.flushes.eq(2).all()
    versions=pd.read_csv(D/'release_check.csv')
    assert versions.identical_to_archive.all() and len(versions)==6
    for row in versions.itertuples():
        assert len(pd.read_csv(D/'releases'/('cases%d.csv'%row.step)))==row.rows
    for name,n in [('fixed',134),('widen',137)]:
        a=pd.read_csv(D/(name+'.csv'));a=a[a.seed==0]
        b=a[a.arm=='Full'].up.to_numpy();u=a[a.arm=='Refine'].copy()
        assert u.status.eq('wrong').sum()==3
        u['hit']=u.status.eq('ok')&(u.up.to_numpy()<b)
        assert u.groupby(['package','file','line','method']).hit.all().sum()==n
    a=pd.read_csv(D/'regress.csv')
    assert len(a)==240 and a.matched.eq(1).all() and a.seed.nunique()==20
    print('Extended data, twenty sign tests, two plots, releases, fixed replay and recorded regressions verified.')
if __name__=='__main__':test()
