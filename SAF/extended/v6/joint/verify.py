"""Offline verification of recorded calls. No sklearn, sockets or dataset reads required."""
from pathlib import Path
from ast import literal_eval
import hashlib,json
import pandas as pd
import numpy as np

H=Path(__file__).resolve().parent
TIMED=['Local','Joint','Repeat','FullCache','NoCache','Eager','WholeStats','Hand','Logged']
FAULTS=['Clobber','NoNotify','Stale']
def meta(stem):
    m=json.loads((H/(stem+'.json')).read_bytes())
    for key,h in m['sha256'].items():
        p=H.parents[2]/key
        if stem=='preliminary/meta' and p.parent==H:
            p=H/'preliminary'/p.name
        assert hashlib.sha256(p.read_bytes()).hexdigest()==h,(stem,key)
    return m
def read(stem):
    return pd.read_csv(H/(stem+'.csv'),keep_default_na=False)
def save(frame,stem):
    frame.to_csv(H/(stem+'.csv'),index=False,float_format='%.9f')
def main():
    meta('preliminary/meta')
    old=read('preliminary/calls')
    assert len(old)==12960
    y=old[old.rep<3].groupby(['mode','seed','rep']).upload.sum().unstack(0)
    assert (y.Joint-y.Hand==96).all()
    profiles=read('trace')
    assert len(profiles)==480 and not profiles.duplicated(['seed','i']).any()
    for col in ('old_fit','old_search','body_fit','body_search'):
        assert profiles[col].eq(1).all()
    for col in ('lower_fit','lower_search'):assert profiles[col].eq(0).all()
    base=read('calls')
    assert profiles.source.nunique()==480
    assert profiles.expected_obs.sum()==40
    it=base[(base['mode']=='Joint')&(base.rep==0)].reset_index(drop=True)
    assert (it.source==profiles.source).all() and (it.pred==profiles.prediction).all()
    assert (it.notice.ne('').astype(int)==profiles.expected_obs).all()
    assert profiles.first_pid.eq(3+it.start//64).all() and profiles.last_pid.eq(3+(it.stop-1)//64).all()
    assert profiles.expected_writes.eq(2).all()
    assert (it.examined+2*it.i.ne(0).astype(int)==profiles.expected_reads).all()
    sessions=[];pairs=[];totals=[];faults=[]
    for series,stem,record,arms,n in [('base','calls','meta',TIMED,14400),
            ('quota','limited','limited',['Joint','Local'],2880)]:
        m=meta(record)
        assert m['quota']==(0 if series=='base' else 39)
        assert m['callback']==['NotEq',[0,1],[['errors',2],['seen',2]]] and m['overwrite']==['errors','seen']
        d=read(stem)
        idx=['seed','rep','mode']
        assert len(d)==n and not d.duplicated(idx+['i']).any()
        assert set(d.seed)==set(range(5)) and set(d.i)==set(range(96))
        assert d.groupby(idx).size().eq(96).all() and d.groupby(idx).order.nunique().eq(1).all()
        assert d.groupby(['seed','rep','i']).order.nunique().equals(d.groupby(['seed','rep','i'])['mode'].nunique())
        for col in ['source','expected','expect_notice','expected_end','expect_stats']:
            assert d.groupby(['seed','i'])[col].nunique().eq(1).all()
        assert set(d[d.rep<3]['mode'])==set(arms)
        assert d.groupby(['seed','mode','i'])[['upload','download','sent','returned','pred','notice','worker_stats']].nunique().eq(1).all().all()
        d['wrong_pred']=d.pred.ne(d.expected)
        d['wrong_obs']=d.notice.ne(d.expect_notice)
        d['wrong_worker']=d['mode'].ne('Local')&d.worker_stats.ne(d.expect_stats)
        d['wrong_end']=d.end.ne(d.expected_end)
        assert d.end.ne('').eq(d.i.eq(95)).all()
        d['failure']=d[['wrong_pred','wrong_obs','wrong_worker','wrong_end']].any(axis=1)
        assert d.ok.eq(1-d.failure.astype(int)).all()
        if series=='base':
            faults=d[d.rep==3].groupby('mode')[['wrong_pred','wrong_obs','wrong_worker','wrong_end','failure']].sum()
            assert set(faults.index)==set(FAULTS)
            save(faults.reset_index(),'faults')
            print(faults.to_string())
        d=d[d.rep<3].copy()
        assert not d.failure.any()
        assert d[d.i==95].pending.eq(0).all() and d[d.i==95].client_stats.eq(d[d.i==95].expect_stats).all()
        assert d[d['mode']!='Local'].examined.eq((d.hit+d.sent)[d['mode']!='Local']).all()
        assert d[d.i>0].setup_ns.eq(0).all()
        # Reconstruct the defined counter semantics independently of object serialization.
        for seed,g in d[(d.rep==0)&(d['mode']=='Joint')].groupby('seed'):
            seen=np.zeros(32,dtype='<i8');errors=np.zeros(32,dtype='<f8')
            outstanding=set()
            recent=[]
            for r in g.itertuples():
                previous=recent[-2] if r.i and r.i%13==0 else -1
                assert r.reset==previous
                if r.reset>=0:
                    assert r.conflict==bool(outstanding-{previous}) and r.overwritten==2*int(previous in outstanding)
                    errors[previous]=0;seen[previous]=0;outstanding.discard(previous)
                recent.append(r.group)
                seen[r.group]+=1;errors[r.group]+=int(r.pred!=r.target)
                outstanding.add(r.group)
                raw=errors.tobytes()+seen.tobytes()
                assert hashlib.sha256(raw).hexdigest()==r.worker_stats
                ob=f'{int(errors[r.group])},{seen[r.group]}' if r.pred!=r.target else ''
                assert ob==r.notice
                released=(outstanding.copy() if r.i==95 else {r.group} if ob else set())
                outstanding-=released
                assert r.returned==2*len(released) and r.pending==2*len(outstanding)
        d['ms']=(d.elapsed_ns+d.setup_ns)/1e6
        d['bytes']=d.upload+d.download
        d['setup_ms']=d.setup_ns/1e6
        d['plan_ms']=d.plan_ns/1e6
        cols=['ms','setup_ms','plan_ms','bytes','upload','download','examined','sent','stale','hit','returned','conflict','overwritten']
        sess=d.groupby(idx)[cols].sum().reset_index();sess.insert(0,'series',series)
        sessions.append(sess)
        group=sess.groupby(['mode','seed'])[cols].median()
        j=group.loc['Joint']
        for mode in arms:
            a=group.loc[mode]
            if mode in ('Repeat','Hand'):assert a.bytes.equals(j.bytes)
            if mode=='Logged':assert a.bytes.equals(group.loc['FullCache'].bytes)
            per=100*(1-j.ms/a.ms)
            values=dict(series=series,mode=mode,median_ms=a.ms.median(),setup_ms=a.setup_ms.median(),
                plan_ms=a.plan_ms.median(),joint_wins=int((per>0).sum()),min_pct=per.min(),
                paired_pct=per.median(),max_pct=per.max(),
                bytes_pct=100*(1-j.bytes.sum()/a.bytes.sum()) if mode!='Local' else np.nan,
                **{k:int(a[k].sum()) for k in cols[3:]})
            totals.append(values)
            for i,row in a.iterrows():
                pairs.append(dict(series=series,mode=mode,seed=i,**row.to_dict(),
                    paired_pct=per.loc[i],floor300_ms=960+8*j.bytes[i]/300000))
    save(pd.concat(sessions,ignore_index=True),'sessions')
    save(pd.DataFrame(pairs),'seeds')
    tab=pd.DataFrame(totals);save(tab,'summary')
    print(tab.round(3).to_string(index=False))
    streams=[];summary=[]
    for stem,length in [('stream',96),('wide',320)]:
        m=meta(stem)
        t=read(stem)
        assert len(t)==60 and not t.duplicated(['competitors','seed','rep','mode']).any()
        assert t.calls.eq(length).all() and t.observed_ok.eq(length).all() and t.final_digest.eq(t.expected_digest).all()
        assert t.worker_steps_checked.eq(t['mode'].eq('Joint')*length).all()
        assert t.groupby('seed').expected_digest.nunique().eq(1).all()
        assert t.groupby(['seed','mode'])[['upload','download']].nunique().eq(1).all().all()
        t['ms']=t.total_ns/1e6
        for n in [0,2]:
            a=t[t.competitors==n]
            assert len(a)==30 and set(a.seed)==set(range(5)) and set(a.rep)==set(range(3))
            v=a.groupby(['seed','mode']).ms.median().unstack(1)
            u=a.groupby(['seed','rep','mode']).ms.first().unstack(-1)
            v['saving_pct']=100*(1-v.Joint/v.Local)
            v['speedup']=v.Local/v.Joint
            v['share']=[m['probes'][str((int(i),n))]['cpu_fraction'] for i in v.index]
            b=a[a['mode']=='Joint'].groupby('seed')[['upload','download']].first().sum(axis=1)
            v['floor300_ms']=10*length+8*b/300000
            v['bytes']=b
            if length==96:
                assert list(b)==[p['bytes'] for p in pairs if p['series']=='base' and p['mode']=='Joint']
                assert t.groupby('seed').final_digest.first().equals(it[it.i==95].set_index('seed').end)
            v['length']=length;v['competitors']=n
            streams.append(v.reset_index())
            summary.append(dict(length=length,competitors=n,share=v.share.median(),
                local_ms=v.Local.median(),joint_ms=v.Joint.median(),paired_pct=v.saving_pct.median(),
                wins=int((v.Joint<v.Local).sum()),wins_raw=int((u.Joint<u.Local).sum()),speedup=v.speedup.median(),
                floor_min=v.floor300_ms.min(),floor_max=v.floor300_ms.max(),max_local=v.Local.max(),
                floor_wins=int((v.floor300_ms<v.Local).sum())))
    save(pd.concat(streams,ignore_index=True),'continuous_seeds')
    st=pd.DataFrame(summary);save(st,'continuous_summary')
    print(st.round(4).to_string(index=False))
if __name__=='__main__':main()

