"""Read-only audit of collected measurements and independent signed-rank enumeration."""
import sys,subprocess,hashlib,tempfile,json
from pathlib import Path
import pandas as pd,numpy as np
from scipy.stats import rankdata
D=Path(__file__).resolve().parent
assert __debug__
def read(name):return pd.read_csv(D/(name+'.csv'))
def eq(x,y):assert np.allclose(x,y,rtol=1e-8,atol=1e-11),(x,y)
for f in D.glob('*.lock'):
    for line in f.read_text('utf8').splitlines():
        h,k=line.split('  ',1);assert hashlib.sha256((D/k).read_bytes()).hexdigest()==h,k
raw={}
for app,sw,pay,reply,flips in [('Cache',114,0,1258,273),('MultinomialNB',109,6,1142,417)]:
    v=read('main_'+app)
    assert set(v.seed)==set(range(13101,13121)) and len(v)==96000
    assert len(v.drop_duplicates(['scene','seed','arm','batch']))==96000
    assert v.groupby(['scene','seed','arm']).size().eq(32).all()
    assert v.groupby(['seed','scene']).position.nunique().eq(10).all()
    z=v[v.arm=='Budget']
    assert z[['switch','promote','wide','reply_flip']].sum().tolist()==[sw,pay,reply,flips]
    assert not z[z.loss==1].switch.any()
    assert set(z[z.reply_flip==1].scene)<=set(['dense','pulse','drift','reverse'])
    assert not z[z.scene.isin(['expand','contract','hot','keep','ordered'])].switch.any()
    v['bytes']=v.up+v.down
    raw['policy',app]=v
for k,n,s in [('bindings',6400,13201),('extended',10080,13501)]:
    v=read(k);assert len(v)==n and set(v.seed)==set(range(s,s+20))
    assert len(v.drop_duplicates(['cls','seed','arm','batch']))==n
    for p,a in v.groupby('panel'):raw[k,p]=a
t=read('summary/effects')
for family,m in [('policy',8),('bindings',6)]:
    results=[]
    for r in t[(t.family==family)&(t.primary==1)].itertuples():
        z=raw[family,r.panel].groupby(['seed','arm'])[['ns','bytes']].sum().unstack()
        x=z.ns[r.method].to_numpy();y=z.ns[r.ref].to_numpy()
        assert len(x)==20 and (x<y).sum()==r.win
        s=np.sort(100*(1-x/y))
        eq([np.median(s),s[5],s[14],np.median(y-x)*1e-6,np.median(100*(1-z.bytes[r.method]/z.bytes[r.ref]))],[r.saving,r.lo,r.hi,r.delta_ms,r.bytes])
        d=y-x;d=d[d!=0];scores=rankdata(abs(d))
        w=min(scores[d>0].sum(),scores[d<0].sum())
        values=np.zeros(1)
        for v in scores:values=np.concatenate((values,values+v))
        p=min(1.,2*float((values<=w).mean()))
        eq(p,r.p);eq(r.A12,sum(1 if a<b else .5 if a==b else 0 for a in x for b in y)/400)
        results.append((p,r.holm))
    assert len(results)==m
    last=0.
    for j,(p,adj) in enumerate(sorted(results)):
        last=max(last,min(1.,(m-j)*p));eq(last,adj)
w=read('wheels');assert len(w)==202 and (w.status=='ok').sum()==175
assert list(w[['files','classes','methods','setters']].sum())==[4561,12073,50750,208]
assert len(read('matches'))==10
for f,n,c in [('coverage',8,0),('expanded',12,3)]:
    z=read(f);assert len(z)==21 and z.auto.sum()==n and z.ctor.sum()==c
    assert z[(z.panel=='held')&(z.auto==1)].project.nunique()==4
u=read('files');v=read('revisions');e=read('events')
assert len(u)==6193 and u.rev.nunique()==3311 and u.project.nunique()==40 and u.matched.sum()==182901 and u.changed.sum()==1572
assert u[u.changed>0].rev.nunique()==482
assert len(v)==v.rev.nunique()==24 and v.project.nunique()==14 and v.indirect.sum()==3
assert v[['changes','pieces','reused']].sum().tolist()==[43,28,4]
assert len(v.drop_duplicates(['project','cls','fn']))==23
assert set(v.id)==set(map(int,json.loads((D/'reviewed.json').read_text())))
assert len(e)==2880 and e.groupby(['id','arm']).seed.nunique().eq(20).all()
assert e[e.arm=='Stale'].status.value_counts().to_dict()=={'exception':380,'different':40,'match':60}
assert e[e.arm=='Unbound'].status.value_counts().to_dict()=={'match':180,'refused':300}
assert e[~e.arm.isin(['Stale','Unbound'])].status.eq('match').all()
n=read('native');assert len(n)==320 and n.id.nunique()==8 and n.groupby(['id','endpoint']).seed.nunique().eq(20).all()
assert set(n.id)<=set(v.id)
assert n.groupby(['id','seed']).output.nunique().groupby(level=0).max().eq(2).sum()==1
assert read('omission').status.value_counts().to_dict()==dict(match=320,AttributeError=140,different=20)
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    def run(script,arg):subprocess.run([sys.executable,'-B',str(D/script),str(arg)],cwd=D.parent,check=True,stdout=subprocess.PIPE)
    run('boundaries.py',p/'boundary.csv')
    assert (p/'boundary.csv').read_text()==(D/'boundary.csv').read_text()
    run('report.py',p)
    for f in (D/'summary').glob('*.csv'):
        assert (p/f.name).read_text('utf8').splitlines()==f.read_text('utf8').splitlines(),f
    run('figures.py',p)
    assert {x.stem for x in p.glob('*.pdf')}=={'pulse','budget','revisions'}
print('Checked 14 primary contrasts from raw data, signed ranks, Holm, A12, 24 transitions, binding regressions and three figures.')

