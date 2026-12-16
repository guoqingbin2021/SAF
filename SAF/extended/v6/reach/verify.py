"""Offline reconstruction and validation of test reach, using only the standard library."""
from collections import Counter,defaultdict
import csv,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
SCOPE=HERE.parents[1]/'v4'/'scope'
SEEDS=[11,23,37,53,71]


def table(file):
    with file.open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def save(name,rows):
    with (HERE/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def identity(r):
    return tuple(r[k] for k in ['project','path','class_name','method','line'])


def main():
    defs=table(SCOPE/'definitions.csv')
    assert len(defs)==len(set(map(identity,defs)))==10627
    all_ids=set(range(len(defs)))
    expanded={i for i,r in enumerate(defs) if r['compile']=='compiled' and r['root_read']=='False'}
    direct={i for i in expanded if defs[i]['screen']=='direct'}
    assert {identity(defs[i]) for i in expanded}==set(map(identity,table(SCOPE/'guard.csv')))
    assert len(expanded)==332 and len(direct)==282
    supported={i:r['class_name']+'.'+r['method'] for i,r in enumerate(defs)
               if r['class_name']+'.'+r['method'] in ('BinaryHeap.insert','DisjointSet.add','MutableProbDist.update')}
    assert len(supported)==3 and set(supported)<=expanded
    matrices={}
    method_tests=defaultdict(set)
    starts={}
    counts=[]
    effects=[]
    manifest=None
    collections=None
    for seed in SEEDS:
        d=json.loads((HERE/f'trace_{seed}.json').read_text(encoding='utf8'))
        assert d['seed']==seed and d['exit']==[0,0]
        if manifest is None:
            manifest=d['test_files']
        assert manifest==d['test_files'] and len(manifest)==28
        for k,v in d['methods'].items():
            i=int(k)
            assert i in all_ids and v<=int(defs[i]['line'])
            assert starts.setdefault(i,v)==v
        records=d['tests']
        tested={r['name'] for r in records}
        if collections is None:
            collections=tested
        assert len(tested)==len(records)==1615 and tested==collections
        assert all(r['outcome']=='passed' and r['name'].split('::')[0] in manifest for r in records)
        assert Counter(r['group'] for r in records)==dict(nx_classes=1368,nx_shortest_paths=135,
                                                       nx_utils=91,scipy_disjoint=21)
        targeted=Counter()
        groups=defaultdict(list)
        for t in records:
            c=Counter({int(i):n for i,n in t['events'].items()})
            assert set(c)<=starts.keys() and all(type(n) is int and n>0 for n in c.values())
            groups['all'].append(c)
            groups[t['group']].append(c)
            if t['group'].startswith('nx_'):
                groups['networkx'].append(c)
            for i in c:
                method_tests[i].add(t['name'])
                if i in supported:
                    targeted[t['name'],i]=c[i]
        for g in ['all','networkx','nx_utils','nx_classes','nx_shortest_paths','scipy_disjoint']:
            tests=groups[g]
            x=Counter()
            for c in tests:
                x.update(c)
            if g=='all':
                matrices[seed]=x
            da=set(x)&direct
            ex=set(x)&expanded
            top,major=x.most_common(1)[0]
            counts.append(dict(seed=seed,suite=g,items=len(tests),items_hit=sum(bool(c) for c in tests),
                               items_direct=sum(bool(set(c)&direct) for c in tests),
                               items_expanded=sum(bool(set(c)&expanded) for c in tests),
                               methods=len(x),direct_methods=len(da),expanded_methods=len(ex),
                               calls=sum(x.values()),direct_calls=sum(x[i] for i in da),
                               expanded_calls=sum(x[i] for i in ex),max_method=top,max_calls=major))
        assert Counter((r['test'],r['method']) for r in d['effects'])==targeted
        for i,n in sorted(supported.items()):
            rr=[r for r in d['effects'] if r['method']==i]
            checked=[r for r in rr if r['result']=='checked']
            refused=[r for r in rr if r['result']=='declined']
            assert len(rr)==len(checked)+len(refused)
            assert all(r['reason'] for r in refused)
            assert all(r['repaired'] is True for r in checked)
            effects.append(dict(seed=seed,method=n,calls=len(rr),accepted=len(checked),declined=len(refused),
                changed=sum(r['changed'] for r in checked),old_misses=sum(not r['base'] for r in checked),
                new_misses=sum(not r['repaired'] for r in checked),
                declined_types=json.dumps(dict(Counter(','.join(x['types']) for x in refused)),sort_keys=True)))
    methods=[]
    for i,r in enumerate(defs):
        row={k:r[k] for k in ('project','path','class_name','method','line')}
        values={f'seed_{s}':matrices[s][i] for s in SEEDS}
        methods.append(dict(method_id=i,**row,first_line=starts.get(i,'') if any(values.values()) else '',
                            direct=int(i in direct),expanded=int(i in expanded),
                            distinct_test_items=len(method_tests[i]),**values))
    save('methods.csv',methods)
    save('counts.csv',counts)
    save('shadow.csv',effects)
    tests=[dict(path=k,sha256=v) for k,v in sorted(manifest.items())]
    save('test_files.csv',tests)
    union={i for i in all_ids if method_tests[i]}
    print('Reached',len(union),'direct',len(union & direct),'expanded',len(union & expanded))
    print('Per project',Counter(defs[i]['project'] for i in union))
    for t in counts:
        if t['suite']=='all':
            print(t)
    print(effects[:3])


if __name__=='__main__':
    main()
