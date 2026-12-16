"""Verify file integrity and V3 design totals. Run in a pristine extracted archive."""
import sys,hashlib,json
from pathlib import Path
import pandas as pd
H=Path(__file__).resolve().parent
ROOT=H.parents[2]
manifest=ROOT/'SHA256SUMS.txt'
if manifest.exists():
    items=manifest.read_text(encoding='utf8').splitlines()
    for row in items:
        hexd,name=row.split('  ',1)
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==hexd,name
    print(len(items),'file hashes verified')
def check_files(files,target,n_routes):
    total=0
    for path in files:
        data=json.loads(path.read_text(encoding='utf8'))
        assert len(data['sessions'])==30
        seen=set()
        for s in data['sessions']:
            key=s['dataset'],s['seed'],s['rep']
            assert key not in seen
            seen.add(key)
            assert len(s['rows'])==s['calls']*n_routes
            assert s['seed'] in range(5) and s['rep'] in range(3)
            assert all(r['ok'] for r in s['rows'])
            total+=len(s['rows'])
    assert total==target
    print(files[0].parent.name,files[0].stem,total)
for folder,prefix,k,count in [('live','tcp',5,62400),('live','retest',6,74880),('setup','runs',4,49920)]:
    check_files([H/folder/(prefix+str(n)+'.json') for n in [96,320]],count,k)
x=pd.concat(pd.read_csv(f) for f in sorted((H/'openapps').glob('traces-*.csv')))
assert len(x)==14400 and x['match'].eq(1).all() and x['read_only'].eq(1).all()
assert x.groupby(['receiver_method','seed','call']).variant.nunique().eq(6).all()
assert x.project.nunique()==11 and x.receiver_method.nunique()==15
census=pd.read_csv(H/'openapps/census.csv')
assert len(census)==603 and census['compile'].eq('compiled').sum()==484
print('external methods',len(x))
paths={'plan':0,'field':0,'full':0,'local':0}
for name in ['diagnostic','primary','stress','other','reviewset_after','fresh_after']:
    df=pd.read_csv(H/'correct'/(name+'_calls.csv'),low_memory=False)
    if 'variant' in df.columns:
        df=df[df.variant=='v3']
        paths['field']+=df.routed.sum()-df.whole_object.sum()
        paths['full']+=df.whole_object.sum()
        paths['plan']+=len(df)-df.routed.sum()
    else:
        for p,n in df.route.value_counts().items():paths[p]+=n
    assert df.both_ok.eq(1).all() and df.final_ok.dropna().eq(1).all()
assert list(paths.values())==[5600,800,400,500],paths
print('correctness paths',paths)
joint=pd.read_csv(H/'joint/calls.csv')
assert len(joint)==11520
assert joint[joint.protocol!='skip'].ok.sum()==8640
assert joint[joint.protocol=='skip'].ok.sum()==1220
assert joint.return_ok.sum()==11520
y=joint.groupby(['dataset','period','protocol'])[['ok','cells','up','down','skipped','observed','observed_ok','flushed']].sum()
pd.testing.assert_frame_equal(y.reset_index(),pd.read_csv(H/'joint/summary.csv'))
print('joint',len(joint),'including intentional skip faults',len(joint)-joint.ok.sum())
for mode,n,reps in [('paced',96,1),('loop',320,3)]:
    calls=0
    for back in ('original','lower'):
        files=list((H/'switch'/(mode+'_'+back)).glob('*.json'))
        assert len(files)==10
        for f in files:
            d=json.loads(f.read_text(encoding='utf8'))
            for s in d['sessions']:
                assert len(s['rows'])==4*n and s['rep']<reps
                assert all(r[s['fields'].index('ok')] for r in s['rows'])
                calls+=len(s['rows'])
    assert calls==(46080 if n==96 else 76800)
    print(mode,calls)
z=pd.read_csv(H/'grid/prefix.csv')
assert len(z)==44100 and z.select_pages.eq(z.stale_pages+z.missing_pages).all()
assert len(z.drop_duplicates(['pages','read_pct','edit_pct','overlap_real','cap_pct','seed','calls']))==35700
print('grid',len(z),'prefix records')
print('All design totals passed. Run the per-directory checks for detailed replay.')

