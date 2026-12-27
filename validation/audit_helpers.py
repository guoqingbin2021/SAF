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

HERE=Path(__file__).resolve().parent/'helpers'

SEEDS=list(range(8501,8521))
EXTRA=[101,103,107,109,113]


def rows(f):
    with f.open(encoding='utf8',newline='') as h:
        return list(csv.DictReader(h))


def read(name):
    return json.loads((HERE/name).read_text(encoding='utf8'))


def save(name,items):
    if (HERE/name).exists():
        assert list(csv.DictReader((HERE/name).open(encoding='utf8')))==[{k:str(v) for k,v in r.items()} for r in items]
        return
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
    sessions=read('sessions.json')
    plans=read('plans.json')
    assert len(sessions)==100 and len(plans)==5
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
        assert encode(client)==encode(s['closing'])
        counts.append(c)

    save('by_seed.csv',counts)
    total=[dict(method=m,**{k:sum(row[k] for row in counts if row['method']==m)
                          for k in counts[0] if k not in ('method','seed')}) for m in sorted(plans)]
    save('summary.csv',total)
    assert sum(t['calls'] for t in total)==sum(t['full_checks'] for t in total)==3840
    assert sum(t['guarded_misses'] for t in total)==0
    print('Verified 3,840 helper checks across 20 fresh seeds.')
    return total


