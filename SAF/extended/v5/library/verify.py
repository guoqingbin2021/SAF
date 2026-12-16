"""Recompute relative slowdowns, seed wins, controls and wall-time accounting."""
from pathlib import Path
import json,hashlib,sys
import numpy as np
import pandas as pd
H=Path(__file__).resolve().parent
V=H.parents[1]/'v4'/'library'
folder=H/'results'
METHODS=['SGDClassifier','MiniBatchKMeans']
UNITS=[0,156,78,39]
ARM=['Local','Auto','Auto1G','Eager']
SEEDS=[11,23,37,53,71]
dfs=[];metas=[]
for f in sorted(folder.glob('cap*.csv')):
    meta=json.loads(f.with_suffix('.json').read_text())
    for n,v in meta['versions'].items():
        assert hashlib.sha256((V/n).read_bytes()).hexdigest()==v
    assert meta['sklearn']=='1.4.2' and meta['numpy']=='1.26.4'
    assert meta['client']!=meta['worker'] and len(meta['client'])==len(meta['worker'])==1
    assert all(p['num_threads']==1 for p in meta['pools'])
    frame=pd.read_csv(f)
    assert frame.units.eq(meta['units']).all()
    frame['client']=meta['client'][0];frame['worker']=meta['worker'][0]
    metas.append(dict(name=f.stem,units=meta['units'],cpu=meta['client'][0],worker=meta['worker'][0],
          busy_before=meta['before']['cpu_fraction'],busy_after=meta['after']['cpu_fraction'],
          hashes_per_sec_before=meta['before']['orders_per_s'],hashes_per_sec_after=meta['after']['orders_per_s']))
    dfs.append(frame)
print(pd.DataFrame(metas).round(3).to_string(index=False))
d=pd.concat(dfs,ignore_index=True)
assert len(d)==7680
for k,vs in [('method',METHODS),('seed',SEEDS),('repeat',[0,1,2]),('arm',ARM),('units',UNITS)]:
    assert set(d[k])==set(vs)
idx=['method','units','seed','repeat','arm']
g=d.groupby(idx)
assert not d.duplicated(idx+['step']).any() and g.size().eq(16).all() and d.step.between(1,16).all()
assert d.threshold.eq(22).all() and (d.probe.eq(d.peak>=22)).all()
assert (d.state_available.eq((d.probe==1)|(d.step==16)|d.arm.isin(['Local','Eager']))).all()
assert d.ok.eq(1).all() and d.self_return.eq(1).all()
assert ((d.arm=='Auto1G')==(d.wait_ns>0)).all()
assert d.wait_ns.eq(np.where(d.arm=='Auto1G',1e6+8*(d.upload+d.download),0)).all()
assert d.elapsed_ns.ge(d.wall_wait_ns).all()
assert d['mode'].eq(d.arm.replace({'Auto1G':'Auto'})).all()
assert (d.client_sha.notna()==(d.step==16)).all()
assert (d.setup_ns[d.step>1]==0).all()
assert g.position.nunique().eq(1).all()
assert d.groupby(idx[:-1]).position.nunique().eq(4).all()
v4=pd.read_csv(V/'results'/'calls.csv')
truth=v4[(v4['mode']=='Local')&(v4.repeat==-1)&(v4.threshold==22)]
check=d.merge(truth,on=['method','seed','step'],validate='many_to_one',suffixes=['','_ref'])
assert len(check)==len(d)
for col in ['prediction_sha','peak','probe']:
    assert check[col].eq(check[col+'_ref']).all()
assert check.query('step==16').eval('client_sha==client_sha_ref').all()
t=v4[(v4.repeat==0)&(v4.threshold==22)]
w=d.merge(t,on=['method','seed','step','mode'],suffixes=['','_ref'],validate='many_to_one')
assert len(w)==len(d)
for col in ['upload','download','first_estimator','state_available']:
    assert w[col].eq(w[col+'_ref']).all(),col
for k,a in [('session_ms',d.elapsed_ns+d.setup_ns),('training_ms',d.kernel_ns),('scheduled_ms',d.wait_ns),
            ('actual_wait_ms',d.wall_wait_ns),('first_ms',np.where(d.step==1,d.elapsed_ns+d.setup_ns,0)),
            ('setup_ms',d.setup_ns),('whole_trial_cpu_ms',d.whole_trial_cpu_ns)]:
    d[k]=a/1e6
d['duplex_MB']=(d.upload+d.download)/1e6
d['upload_MB']=d.upload/1e6
d['download_MB']=d.download/1e6
cols=['session_ms','training_ms','scheduled_ms','actual_wait_ms','duplex_MB','upload_MB','download_MB','first_ms','setup_ms','whole_trial_cpu_ms','probe']
sessions=d.groupby(idx)[cols].sum()
sessions['residual_ms']=sessions.session_ms-sessions.training_ms-sessions.actual_wait_ms
assert sessions.residual_ms.min()>=0
s=sessions.groupby(level=['method','units','seed','arm']).mean()
s_median=sessions.groupby(level=['method','units','seed','arm']).median()
paired=s.session_ms.unstack().reset_index()
for a,b in [('Auto','Local'),('Auto1G','Local'),('Auto','Eager'),('Eager','Local')]:
    paired[a+'_vs_'+b+'_pct']=100*(1-paired[a]/paired[b])
paired.to_csv(folder/'seed_pairs.csv',index=False,float_format='%.9f')
pd.DataFrame(metas).to_csv(folder/'calibration.csv',index=False,float_format='%.9f')
results=[]
for meth in METHODS:
    for u in UNITS:
        xx=s.loc[meth,u];z=xx.session_ms.unstack();zmed=s_median.loc[meth,u].session_ms.unstack()
        row={'method':meth,'units':u}
        for a in ARM:
            row[a+'_ms']=z[a].mean();row[a+'_scaling']=z[a].mean()/s.loc[meth,0].session_ms.unstack()[a].mean()
            row[a+'_whole_trial_cpu_ms']=xx.whole_trial_cpu_ms.unstack()[a].mean()
            row[a+'_MB']=xx.duplex_MB.unstack()[a].mean()
            row[a+'_residual_ms']=xx.residual_ms.unstack()[a].mean()
            row[a+'_training_ms']=xx.training_ms.unstack()[a].mean()
        row['scheduled_ms']=xx.scheduled_ms.unstack().Auto1G.mean()
        row['wait_ms']=xx.actual_wait_ms.unstack().Auto1G.mean()
        for test,baseline in [('Auto','Local'),('Auto1G','Local'),('Auto','Eager'),('Eager','Local')]:
            delta=100*(1-z[test]/z[baseline])
            name=test+'_vs_'+baseline
            row[name+'_wins']=int((delta>0).sum())
            row[name+'_ratio_means_pct']=100*(1-z[test].mean()/z[baseline].mean())
            row[name+'_min_pct']=delta.min();row[name+'_max_pct']=delta.max()
            row[name+'_med_wins']=int((zmed[test]<zmed[baseline]).sum())
            row[name+'_med_pct']=100*(1-zmed[test]/zmed[baseline]).median()
        results.append(row)
q=pd.DataFrame(results)
sessions.to_csv(folder/'sessions.csv',float_format='%.9f');s.to_csv(folder/'seeds.csv',float_format='%.9f')
q.to_csv(folder/'summary.csv',index=False,float_format='%.9f')
print(q[['method','units','Local_ms','Auto_ms','Auto1G_ms','Eager_ms','Local_scaling','Auto_vs_Local_wins','Auto1G_vs_Local_wins','Auto_vs_Local_ratio_means_pct','Auto1G_vs_Local_ratio_means_pct','Auto_vs_Local_med_wins','Auto1G_vs_Local_med_wins']].round(3).to_string(index=False))
print('Checked',len(d),'updates',len(sessions),'sessions including all V4-matched prediction and closing state hashes.')
