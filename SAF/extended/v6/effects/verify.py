"""Independent standard-library replay of all recorded client patches and controls.

Run from any directory inside the complete extracted replication archive.
This script reads the first-party records, requires no third-party packages,
does not import a study module and never evaluates library or plan source.
"""
import ast
import copy
import csv
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
SCOPE=HERE.parents[1]/'v4'/'scope'
SEEDS=[11,23,37,53,71]
EXTRA=[101,103,107,109,113]


def rows(f):
    with f.open(encoding='utf8',newline='') as h:
        return list(csv.DictReader(h))


def read(name):
    return json.loads((HERE/name).read_text(encoding='utf8'))


def save(name,items):
    with (HERE/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(items[0]))
        w.writeheader()
        w.writerows(items)


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def digest(x):
    return hashlib.sha256(encode(x)).hexdigest()


def path(key,sub=None):
    return (('a',key),) if sub is None else (('a',key),('s',sub))


def paths(events):
    result=set()
    for p,m in events:
        if m in ('w','rw'):
            result.add(tuple(tuple(v) for v in p))
    return result


def flatten(fields,state):
    result={}
    assert set(fields)==set(state)
    for k,t in fields.items():
        if t=='map':
            assert len(dict(state[k]))==len(state[k])
            result.update({path(k,i):v for i,v in state[k]})
        elif t=='vector':
            result.update({path(k,i):v for i,v in enumerate(state[k])})
        else:
            result[path(k)]=state[k]
    return result


def apply(fields,o,writes,cells):
    assert len(cells)==len(writes)
    assert {path(k,i) for k,i,_ in cells}==writes
    for k,i,v in cells:
        if i is None:
            o[k]=copy.deepcopy(v)
        elif fields[k]=='map':
            z=dict(o[k])
            z[i]=v
            o[k]=[list(x) for x in z.items()]
        elif fields[k]=='vector':
            o[k][i]=v
        else:
            raise AssertionError('Unexpected path type')


def misses(delta,w):
    return {d for d in delta if not any(d[:len(p)]==p for p in w)}


def extra(delta,w):
    return {p for p in w if not any(d[:len(p)]==p for d in delta)}


def check_calls():
    v4=rows(SCOPE/'effects.csv')
    old={(r['method'],int(r['seed']),int(r['call'])):r for r in v4}
    sessions=read('sessions.json')
    plans=read('plans.json')
    assert len(old)==640 and len(sessions)==25 and len(plans)==5
    assert sorted((s['method'],s['seed']) for s in sessions)==sorted((m,k) for m in plans for k in SEEDS)
    counts=[]
    for s in sessions:
        m,seed=s['method'],s['seed']
        fields=plans[m]['fields']
        assert len(s['steps'])==(64 if m=='MutableProbDist.update' else 32)
        client=copy.deepcopy(s['initial'])
        # The baseline comparison uses the true prestate at EVERY step.
        # Only the repaired path runs as an uninterrupted replica session.
        c=dict(method=m,seed=seed,calls=0,changed=0,base_misses=0,missed_paths=0,guarded_misses=0,
               guarded_extra=0,omit_push=0,omit_next=0,full_checks=0)
        for i,t in enumerate(s['steps']):
            c['calls']+=1
            after=t['after']
            before=flatten(fields,client)
            post=flatten(fields,after)
            absent=object()
            delta={k for k in post.keys()|before.keys() if before.get(k,absent)!=post.get(k,absent)}
            base=paths(t['base'])
            updated=paths(t['guarded'])
            assert updated>=base
            omitted=misses(delta,base)
            c['changed']+=bool(delta)
            c['base_misses']+=bool(omitted)
            c['missed_paths']+=len(omitted)
            c['guarded_misses']+=bool(misses(delta,updated))
            c['guarded_extra']+=bool(extra(delta,updated))
            for lab,ty in [('omit_push','heap'),('omit_next','count')]:
                ablated=base|{u for u in updated if fields[u[0][1]]!=ty}
                c[lab]+=bool(misses(delta,ablated))
            assert not misses(delta,updated)
            apply(fields,client,updated,t['cells'])
            assert encode(client)==encode(after)
            assert digest(after)==t['client_digest']==t['worker_digest']
            assert encode(t['expected'])==encode(t['returned'])
            c['full_checks']+=1
            record=old.pop((m,seed,i),None)
            if record:
                assert record['source_row_zero_based']==str(t['row'])
                assert record['result']==repr(t['expected'])
                assert encode(ast.literal_eval(record['record']))==encode(t['base'])
                assert encode(ast.literal_eval(record['arguments']))==encode(t['args'])
                assert delta==set(ast.literal_eval(record['changed']))
                assert omitted==set(ast.literal_eval(record['missed']))
            else:
                assert m in ('PathBuffer.push','_AxesStack.add')
        assert encode(client)==encode(s['closing'])
        counts.append(c)
    assert not old
    save('by_seed.csv',counts)
    total=[dict(method=m,**{k:sum(row[k] for row in counts if row['method']==m)
                          for k in counts[0] if k not in ('method','seed')}) for m in sorted(plans)]
    save('summary.csv',total)
    assert sum(t['calls'] for t in total)==sum(t['full_checks'] for t in total)==960
    assert sum(t['guarded_misses'] for t in total)==0
    assert sum(t['base_misses'] for t in total)==321
    return total


def check_screen():
    scan=rows(HERE/'screen.csv')
    old=rows(SCOPE/'guard.csv')
    assert len(scan)==len(old)==332
    for a,b in zip(scan,old):
        assert all(a[k]==b[k] for k in a.keys() & b.keys())
        direct=json.loads(a['call_sites'])
        unknown=json.loads(a['unknown_calls'])
        allcalls=json.loads(a['all_calls'])
        assert bool(direct)==bool(int(a['pass_field']))
        assert all(c in allcalls for c in direct+unknown)
        assert bool(unknown)==bool(int(a['other_unknown']))
        assert bool(int(a['direct_unknown']))==any(c in unknown for c in direct)
    table=[]
    for label,group in [('all',scan),('direct',[r for r in scan if r['screen']=='direct']),
                         ('extended',[r for r in scan if r['screen']!='direct']),
                         ('old_rejections',[r for r in scan if int(r['pass_field'])])]:
        table.append(dict(group=label,n=len(group),old_pass=sum(not int(r['pass_field']) for r in group),
                     direct_shape_pass=sum(not int(r['direct_unknown']) for r in group),
                     all_shape_pass=sum(not int(r['other_unknown']) for r in group),
                     no_explicit_call=sum(not json.loads(r['all_calls']) for r in group)))
    save('screen_summary.csv',table)
    assert [table[0][k] for k in ['old_pass','direct_shape_pass','all_shape_pass']]==[281,297,104]
    assert table[-1]['all_shape_pass']==5
    return table


def check_guards():
    g=read('guards.json')
    assert len(g['denied'])==len({r['case'] for r in g['denied']})==15
    assert all(r['reason'] for r in g['denied'])
    assert len(g['regressions'])==len({r['case'] for r in g['regressions']})==15
    assert all(r['reason'] for r in g['regressions'])
    t=g['wrappers']['calls']
    assert [(x['seed'],x['step']) for x in t]==[(i,j) for i in EXTRA for j in range(32)]
    for x in t:
        assert x['actual']==x['client']
        assert encode(x['fields'])==encode([path('buffer'),path('serial')])
    assert g['wrappers']['inlined']==['outer','inner']
    resume=g['fallback_runs']
    assert [r['seed'] for r in resume]==EXTRA
    for r in resume:
        assert [s['arm'] for s in r['steps']]==['open']+['remote']*14+['local','resume']+['remote']*15
        assert len(r['steps'])==32
        for i,s in enumerate(r['steps']):
            assert s['step']==i and s['client']==s['oracle']
            assert encode(s['result'])==encode(s['reference'])
            assert (i==15)==bool(s['reason'])==(type(s['args'][2]) is int)
        assert r['steps'][-1]['client']==r['closing']
    return dict(rejections=15,regression_rejections=15,wrapper_calls=len(t),local_steps=5,accepted_steps=155,resumed=5)


if __name__=='__main__':
    print(json.dumps(check_calls(),indent=2))
    print(check_screen())
    print(check_guards())
