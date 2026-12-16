"""Rebuild all descriptive comparisons from recorded sessions, without a GPU."""
import sys,hashlib,json
from pathlib import Path
import pandas as pd
import numpy as np
H=Path(__file__).resolve().parent
idx=['case','seed','rep','method']
def summarise(prefix):
    meta=json.loads((H/(prefix+'meta.json')).read_text())
    for k,fn in [('kernel','kernel.py'),('run','resident.py' if prefix else 'run.py')]:
        assert hashlib.sha256((H/fn).read_bytes()).hexdigest()==meta[k+'_sha256']
    data=pd.read_csv(H/(prefix+'calls.csv'));audit=pd.read_csv(H/(prefix+'audit.csv'))
    assert len(data)==(9600 if prefix else 15600) and len(audit)*3==len(data)
    assert data.groupby(idx).size().eq(16).all()
    assert sorted(data.seed.unique())==[11,23,37,53,71] and sorted(data.rep.unique())==[0,1,2]
    assert (data.groupby(idx).step.nunique()==16).all() and (data.step.between(0,15)).all()
    assert (data.groupby(['case','seed','step'])[['row','result','preview']].nunique(dropna=False)==1).all().all()
    assert (audit.groupby(['case','seed','step']).worker_row_blake2b.nunique()==1).all()
    assert (audit.groupby(['case','seed']).final_full_blake2b.nunique()==1).all()
    assert not audit.duplicated(['case','seed','method','step']).any()
    assert set(map(tuple,audit[['case','seed','method','step']].values))==set(map(tuple,data[['case','seed','method','step']].values))
    data['total_ms']=(data.elapsed_ns+data.setup_ns)*1e-6
    data['MB']=(data.up+data.down)/1e6
    data['warm_ms']=np.where(data.step>=1,data.total_ms,0)
    data['ms']=data.total_ms/16
    data['postfirst_MB']=np.where(data.step>=1,data.MB,0)
    data['plan_us']=data.plan_ns/16000
    data['first_ms']=data.total_ms-data.warm_ms
    data['setup_ms']=data.setup_ns*1e-6
    for c,df in data.groupby('case'):
        rows,b,distinct,q,n=meta['cases'][c]
        width=b*784*4
        assert ((df.step+1)%q==0).equals(df.preview.notna())
        for method,md in df.groupby('method'):
            if method in ('Jit1','Jit4','Torch1','GPU','GPUkeep'):
                assert ((md.up+md.down)==0).all();continue
            assert (md.up//width).groupby([md.seed,md.rep]).sum().eq(rows if method.startswith('Dirty') else distinct).all()
            outs=16 if method in ('Dirty','DirtyKeep','SAFnow') or q==1 or distinct==16 else 4
            assert (md.down//width).groupby([md.seed,md.rep]).sum().eq(outs).all()
        print(c,df.shape[0],end=' ')
    print('checked')
    cols=['ms','total_ms','MB','warm_ms','postfirst_MB','first_ms','setup_ms','plan_us','up','down']
    sessions=data.groupby(idx)[cols].sum()
    assert sessions.groupby(level=['case','method']).size().eq(15).all()
    seeds=sessions.groupby(level=['case','seed','method']).median()
    summary=seeds.groupby(level=['case','method']).median()
    def dump(df,name):df.to_csv(H/(prefix+name+'.csv'),float_format='%.9f')
    for df,name in ((sessions,'sessions'),(seeds,'by_seed'),(summary,'summary')):dump(df,name)
    p=[]
    for case,ctrl in summary.index:
        if ctrl=='SAF':continue
        a=seeds.loc[case].xs('SAF',level='method');b=seeds.loc[case].xs(ctrl,level='method')
        row=dict(case=case,vs=ctrl,ms=summary.loc[(case,'SAF'),'ms'],ref_ms=summary.loc[(case,ctrl),'ms'])
        for var in ['total_ms','MB','warm_ms','postfirst_MB']:
            if (b[var]>0).all():
                gain=100*(1-a[var]/b[var])
                row.update({var+'_'+s:v for s,v in [('median',gain.median()),('min',gain.min()),('max',gain.max()),('wins',sum(gain>0))]})
        p.append(row)
    p=pd.DataFrame(p).set_index(['case','vs'])
    dump(p,'paired')
    for col in ['ms','MB']:print(summary[col].unstack().round(3).to_string())
    print(p[['total_ms_median','total_ms_min','total_ms_max','total_ms_wins','MB_median','warm_ms_median']].round(2).to_string())
if __name__=='__main__':
    if 'resident' not in sys.argv:summarise('')
    if 'first' not in sys.argv:summarise('resident-')
