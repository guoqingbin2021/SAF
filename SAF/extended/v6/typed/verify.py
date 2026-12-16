"""Independent byte-level replay of the typed add traces, standard library only."""
import csv,hashlib,json,math,struct
from collections import Counter
from pathlib import Path
H=Path(__file__).resolve().parent
LIMIT=2**53-1
HEAD=struct.Struct('!HH')
ROW=struct.Struct('!HHHH')
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(x,i=0,pairs=True):
    t=x[i:i+1];i+=1
    if t==b'N':return None,i
    if t==b'S':
        n=int.from_bytes(x[i:i+2],'big');i+=2
        assert 0<=n<=1024 and i+n<=len(x)
        return x[i:i+n].decode('utf-8'),i+n
    if t==b'T':
        assert pairs
        a,i=parse(x,i,False)
        b,i=parse(x,i,False)
        return (a,b),i
    fmt={b'I':'!q',b'J':'!i',b'F':'!d',b'D':'!d'}[t]
    y,=struct.unpack_from(fmt,x,i)
    assert math.isfinite(y) and -LIMIT<=y<=LIMIT
    return y,i+struct.calcsize(fmt)
def recover(b):
    assert len(b)<=1048576
    count,n=HEAD.unpack_from(b)
    assert count<=n<=4096
    i=4
    rows={}
    for k in range(n):
        j=i
        a,i=parse(b,i)
        s,p,q,order=ROW.unpack_from(b,i);i+=8
        assert order==k and p<n and q<n and 1<=s<=n and a not in rows
        rows[a]=b[j:i]
    assert i==len(b)
    return count,rows
def replay(d):
    before=None
    for e in d:
        if 'reset' in e:
            before=bytes.fromhex(e['reset'])
            cnt,rows=recover(before)
        assert sha(before)==e['pre']
        arg=bytes.fromhex(e['arg'])
        identity,end=parse(arg)
        assert end==len(arg)
        # Compare mathematical keys using Python equality. Preserve their exact tagged bytes separately.
        n=len(rows)
        fresh=identity not in rows
        assert fresh==e['changed'] and n<4096 and len(before)+len(arg)+8<=1048576
        if fresh:
            rows[identity]=arg+ROW.pack(1,n,n,n)
            cnt+=1
        # The payload carries one row, even for a no-op. Its key must be the exact first representative.
        patch=bytes.fromhex(e['patch'])
        assert patch==HEAD.pack(cnt,1)+rows[identity]
        reconstructed=HEAD.pack(cnt,len(rows))+b''.join(rows.values())
        assert sha(reconstructed)==e['post']==e['client']==e['worker']
        if 'order' in e:assert e['order']==[r[:-8].hex() for r in rows.values()]
        before=reconstructed
def load(p):return json.loads(p.read_text(encoding='utf8'))
def save(name,rows):
    with (H/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
p=load(H.parent/'effects'/'plans.json')['DisjointSet.add']
outputs=[];first=None
for seed in [11,23,37,53,71]:
    r=load(H/f'run_{seed}.json')
    base=load(H.parent/'reach'/f'trace_{seed}.json')
    assert r['seed']==base['seed']==seed
    assert r['source']==p['source_sha'] and r['plan']==p['extension']
    for src,h in r['files'].items():assert sha((H.parent/src).read_bytes())==h
    suite='scipy/cluster/tests/test_disjoint_set.py'
    assert r['test']==base['test_files'][suite]
    assert r['tests']=={e['name']:e['outcome'] for e in base['tests'] if e['group']=='scipy_disjoint'}
    assert len(r['tests'])==21 and set(r['tests'].values())=={'passed'}
    ref=[e for e in base['effects'] if e['method']==781]
    data=r['calls']
    assert len(data)==len(ref)==2187
    for prev,c in zip(ref,data):
        assert prev['result']=='declined' and c['admit'] and not c['base']
        assert prev['test']==suite+'::'+c['test'] and prev['types']==[c['kind']]
        assert {'54':'tuple','4e':'NoneType','44':'float64','53':'str','4a':'int32'}[c['arg'][:2]]==c['kind']
    replay(data)
    if first is None:first=data
    assert data==first
    outputs.append(dict(seed=seed,passed=len(r['tests']),calls=len(data),old_accepted=sum(e['base'] for e in data),
                   admitted=sum(e['admit'] for e in data),new_keys=sum(e['changed'] for e in data),
                   repeated_keys=sum(not e['changed'] for e in data),matching_steps=len(data),
                   distinct_arguments=len({e['arg'] for e in data}),distinct_inputs=len({(e['pre'],e['arg']) for e in data}),
                   fresh_snapshots=sum('reset' in e for e in data)))
assert all((o['new_keys'],o['repeated_keys'],o['distinct_arguments'],o['distinct_inputs'])==(2077,110,1025,1125) for o in outputs)
boundary=load(H/'boundary.json')
assert sha((H/'boundary.py').read_bytes())==boundary['source']
replay(boundary['cases'])
assert len(boundary['cases'])==39 and len(set(boundary['denials']))==25
assert len({e['name'] for e in boundary['cases']})==8
for name in ['negative zero first','positive zero first','int first','NumPy double first','tuple']:
    sub=[r for r in boundary['cases'] if r['name']==name]
    assert sum(r['changed'] for r in sub)==1 and all(r['order']==[sub[0]['arg']] for r in sub)
save('summary.csv',outputs)
kinds=Counter((r['kind'],r['changed']) for r in first)
save('kinds.csv',[dict(kind=k,entries=kinds[k,True]+kinds[k,False],fresh=kinds[k,True],repeated=kinds[k,False]) for k in sorted({k for k,_ in kinds})])
print(outputs[0])
print('Five identical sequences. Replayed 39 additional checks and counted 25 distinct denials.')
