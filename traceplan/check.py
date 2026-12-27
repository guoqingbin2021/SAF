"""Offline execution tests, denominator checks and independent statistics."""
import sys,subprocess,itertools,tempfile,hashlib,json,math
from pathlib import Path
import pandas as pd,numpy as np
from scipy.stats import rankdata
D=Path(__file__).resolve().parent
def get(s):return pd.read_csv(D/(s+'.csv'))
def check():
    assert __debug__
    for f in D.glob('*.lock'):
        for line in f.read_text().splitlines():
            h,p=line.split('  ');assert hashlib.sha256((D/p).read_bytes()).hexdigest()==h,p
    a=get('events')
    assert len(a)==2880 and a.groupby(['id','arm']).seed.nunique().eq(20).all()
    assert a[a.arm=='Stale'].status.value_counts().to_dict()==dict(exception=380,different=40,match=60)
    assert a[~a.arm.isin(['Stale','Unbound'])].status.eq('match').all()
    c=get('contracts');assert c.status.value_counts().to_dict()==dict(ok=360,refused=120)
    assert c[c.helper.notna()].id.nunique()==3
    c=get('census');assert len(c)==1572 and c.indirect.sum()==541 and (c.ok==20).sum()==2
    n=get('calls');s=get('screen');u=get('summary/native_summary')
    assert n[n.arm=='Full'].status.eq('ok').all()
    assert (len(s),len(u),u.project.nunique(),u.rev.nunique(),u.indirect.sum())==(41,36,6,17,16)
    assert not set(s.rev)&set(get('revisions').rev)
    assert u[['full','reused','count']].sum().tolist()==[14,88,144]
    assert u[['Repair','Linked','Unchanged']].eq(20).all().all() and u.Generated.sum()==480 and u.Old.sum()==200
    assert u[u.full==0].Generated.sum()==300
    a=get('observed');assert len(a[(a.status=='match')&(a.suite_exit==0)])==883 and not a.status.str.startswith(('different','projected')).any()
    assert len(get('suites'))==38 and get('clickcheck').endpoint.nunique()==1
    assert get('guarded').groupby('panel').auto.sum().to_dict()==dict(held=5,prior=11)
    assert len(get('mapping'))==12800 and get('mapping').groupby('cls').digest.nunique().eq(20).all()
    assert len(get('extra'))==70 and (get('extra').status=='ok').sum()==51
    num=0
    for prefix in ('main_','test_','additional'):
        extra=prefix=='additional'
        d=get('summary/'+prefix+('' if extra else 'effects'));d=d[d.primary==1]
        for name,g in d.groupby('family' if extra else 'subset'):
            assert len(g)==(6 if name=='mapping' else 7 if extra else 16)
            result=[]
            for r in g.itertuples():
                if extra:
                    a=get(name)
                    if name=='mapping':a=a[a.panel==r.subset]
                    target='Auto' if name=='mapping' else 'Scout'
                else:a=get(prefix+r.app);target='Scout'
                z=a.groupby(['seed','arm']).ns.sum().unstack();x=z[target].to_numpy();y=z[r.ref].to_numpy()
                assert len(x)==20
                saved=np.sort(100*(1-x/y))
                assert np.allclose([np.median(saved),saved[5],saved[14],np.median(y-x)/1e6],[r.saving,r.lo,r.hi,r.delta_ms])
                diff=x-y;diff=diff[diff!=0]
                ranks=rankdata(abs(diff));minimum=min(ranks[diff>0].sum(),ranks[diff<0].sum())
                sums=np.zeros(1)
                for rank in ranks:sums=np.concatenate((sums,sums+rank))
                p=min(1.,2*(sums<=minimum).mean())
                assert np.isclose(p,r.p,atol=1e-11)
                assert math.isclose(r.A12,sum((1 if i<j else .5 if i==j else 0) for i in x for j in y)/400)
                result.append((p,r.holm));num+=1
            top=0
            for j,(p,h) in enumerate(sorted(result)):
                top=max(top,min(1.,p*(len(result)-j)));assert math.isclose(top,h)
    assert num==52
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)
        def call(k,p):subprocess.run([sys.executable,'-B',str(D/(k+'.py')),str(p)],cwd=D.parent,check=True)
        call('oracle_tests',out/'mutations.csv');call('edges_trace',out/'edges.csv')
        for k in ('mutations.csv','edges.csv'):assert (out/k).read_text()==(D/k).read_text()
        call('report',out)
        for f in (D/'summary').glob('*.csv'):assert f.read_text('utf8').splitlines()==(out/f.name).read_text('utf8').splitlines(),f
        call('figures',out)
        assert len(list(out.glob('*.pdf')))==2
    print('Typed oracle, external effects, 52 primary signed-rank comparisons, two plots, release and test counts verified.')
if __name__=='__main__':check()

