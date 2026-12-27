"""Offline audit from raw sessions, stored metadata and regression fixtures."""
import sys,tempfile,subprocess,json,hashlib
from pathlib import Path
import pandas as pd,numpy as np
D=Path(__file__).resolve().parent
def run(cmd,*args):
    subprocess.run([sys.executable,'-B',str(D/(cmd+'.py')),*args],check=True,stdout=subprocess.DEVNULL)
def check():
    assert __debug__
    for k,h in json.load((D/'manifest.json').open()).items():
        assert hashlib.sha256((D/k).read_bytes()).hexdigest()==h,k
    read=lambda p:pd.read_csv(D/(p+'.csv'),keep_default_na=False)
    src=read('loop/sessions')
    assert len(src)==4320 and src.seed.nunique()==20
    for key in ('near','far'):
        v=read(key+'/sessions')
        assert len(v)==2880 and v.seed.nunique()==20
        idx=['app','seed','trial','rank','arm','rounds','carry','changed']
        assert src[src.app.isin(v.app)][idx].reset_index(drop=True).equals(v[idx])
        x=json.loads((D/key/'run.json').read_text())
        assert x['complete'] and x['host']['cores']==2 and x['worker']['cores']==8 and len(x['rtt'])==12
    f=read('files');m=read('mined');e=read('fixtures');r=read('varied')
    assert len(m)==f.changed.sum()==34216 and f.matched.sum()==494769
    assert set(m[m.partial==1].id)==set(e.id) and len(e)==1767
    assert len(read('history'))==4820 and len(r)==4820
    assert r.groupby('id').seed.nunique().eq(20).all() and not (r.outcome=='error').any()
    v=e[(e.status=='witness') & (e.ctor==0)]
    assert (len(v),v.project.nunique(),v.rev.nunique(),v.same.sum())==(71,19,59,2)
    t=r.assign(bad=~r.outcome.isin(['match','unsupported','error'])).groupby('id').agg(n=('input','nunique'),fail=('bad','sum'))
    q=v.join(t,on='id');q=q[(q.n==20)&(q.fail==20)]
    assert (len(q),q.project.nunique(),q.rev.nunique(),q.same.sum())==(56,17,47,1)
    p=read('../proof/summary/paired');g=read('../span/rechecked')
    old=g.merge(p[p.eligible==1][['panel','project','method']],on=['project','panel','method'])
    assert (len(old),sum(old.project=='arrow'),old[old.project!='arrow'].strict.sum(),old.frozen.sum())==(381,221,85,378)
    new=read('rechecked');new=new[new.eligible==1]
    assert (len(new),new.project.nunique(),new.frozen.sum(),new.strict.sum(),new.changed.sum())==(85,4,85,48,0)
    z=read('layouts')
    assert (len(z),z.ok.sum(),z.retained.sum(),z.trials.sum())==(3672,9,19,180)
    with tempfile.TemporaryDirectory() as temp:
        out=Path(temp)
        for cmd in ['regress','boundary','transitions','native_summary','summarize','plot']:
            run(cmd,out/'regression.csv' if cmd=='regress' else out)
        for q in ['regression','side_cases','regressions','shadows','plans','callers','migration','effects','prefix','rechecked']:
            pd.testing.assert_frame_equal(read(q),pd.read_csv(out/(q+'.csv'),keep_default_na=False),rtol=1e-8,atol=1e-10)
        for k in ['cutlife','cutroutes']:assert (out/(k+'.pdf')).stat().st_size>8000
        run('remote','--pilot','--out',out/'test')
        assert len(pd.read_csv(out/'test/sessions.csv'))==144
    print('Current study passed. 10080 sessions, 122880 reuse records, 34216 contexts and 85 independent release pairs.')
if __name__=='__main__':check()
