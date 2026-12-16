"""Local diagnostic for effects absent from a V3 plan. No remote timing."""
import argparse
import array
import collections
import csv
import hashlib
import io
import itertools
import json
import math
import os
import random
import sys
import warnings
import zipfile
from pathlib import Path
from audit import HERE, V3, loadcsv, savecsv, nroot

opts = argparse.ArgumentParser()
opts.add_argument("--cpus", help="comma-separated CPU IDs, requires psutil")
args = opts.parse_args()
if args.cpus:
    import psutil
    psutil.Process().cpu_affinity([int(x) for x in args.cpus.split(",")])
for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[name]="1"
sys.path.insert(0, str(HERE.parents[2]))
from footprint import Analyzer
from scipy.cluster.hierarchy import DisjointSet
from networkx.utils.heaps import BinaryHeap
from nltk.probability import MutableProbDist, DictionaryProbDist

env = json.loads((V3/"environment.json").read_text(encoding="utf8"))
archive = HERE.parents[1]/"realworld"/"workloads"/"data"/"bikeshare.zip"
assert hashlib.sha256(archive.read_bytes()).hexdigest()==env["sha256"]["bike"]
with zipfile.ZipFile(archive) as z:
    data=[(int(r["hr"]),int(r["cnt"])) for r in csv.DictReader(io.StringIO(z.read("hour.csv").decode()))]
mass=collections.Counter()
for h,n in data:
    mass[h]+=n
prob = {h:n/sum(mass.values()) for h,n in mass.items()}
assert len(prob)==len(set(prob.values()))==24


def snapshot(o):
    # Explicit value abstraction of every instance field on these three objects.
    state={}
    for name,value in vars(o).items():
        path=(("a",name),)
        if type(value) in (dict,array.array):
            entries=value.items() if type(value) is dict else enumerate(value)
            for k,v in entries:
                assert type(v) in (int,float)
                state[path+(("s",k),)]=v
        elif type(value) is list:
            assert all(type(v) in (int,tuple) for v in value)
            state[path]=tuple(value)
        elif type(value) is itertools.count:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore",DeprecationWarning)
                state[path]=value.__reduce__()[1]
        else:
            assert type(value) in (bool,int)
            state[path]=value
    return state


def covered(path, writes):
    return any(path[:len(pred)]==pred for pred in writes)


def diagnostic(seed, obj, func, inputs):
    name=func.__qualname__
    plan=Analyzer(func)
    assert not plan.fallback
    plan_text[name]=plan.plan_src
    for t,(i,a) in enumerate(inputs):
        before=snapshot(obj)
        records=plan.plan(obj,a)
        assert before==snapshot(obj)
        result=func(obj,*a)
        after=snapshot(obj)
        missing=object()
        changed={k for k in before.keys()|after.keys() if before.get(k,missing)!=after.get(k,missing)}
        writes={k for k,mode in records if mode in ("rw","w")}
        missed={k for k in changed if not covered(k,writes)}
        extra={k for k in writes if not any(covered(c,[k]) for c in changed)}
        # Fresh pre-state on every call; failures never feed subsequent calls.
        patched={k:v for k,v in before.items() if not covered(k,writes)}
        patched.update({k:v for k,v in after.items() if covered(k,writes)})
        assert (patched==after)==(not missed)
        rows.append(dict(method=name,seed=seed,call=t,source_row_zero_based=i,arguments=repr(a),
                         result=repr(result),record=repr(records),changed=repr(sorted(changed)),
                         missed=repr(sorted(missed)),extra=repr(sorted(extra)),
                         changed_any=int(bool(changed)),covered=int(not missed),extra_any=int(bool(extra)),
                         covered_fields=",".join(sorted({p[0][1] for p in changed-missed})),
                         missing_fields=",".join(sorted({p[0][1] for p in missed}))))
        if isinstance(obj,MutableProbDist) and t%2==1:
            assert math.isclose(sum(obj._data),1.,abs_tol=1e-12)


def swaps(indices,obj):
    for i in indices:
        h,_=data[i]
        other=(h+1)%24
        p,q=obj.prob(h),obj.prob(other)
        assert p!=q
        yield i,(h,q,False)
        yield i,(other,p,False)


rows,plan_text=[],{}
for seed in env["seeds"]:
    indices=random.Random(seed).sample(range(len(data)),32)
    dist=MutableProbDist(DictionaryProbDist(prob),list(range(24)),store_logs=False)
    diagnostic(seed,dist,MutableProbDist.update,swaps(indices,dist))
    diagnostic(seed,DisjointSet(),DisjointSet.add,((i,(data[i][0],)) for i in indices))
    diagnostic(seed,BinaryHeap(),BinaryHeap.insert,((i,(*data[i],bool(j%2))) for j,i in enumerate(indices)))

definitions=loadcsv(HERE/"definitions.csv")
stats={}
for name in plan_text:
    matched=[r for r in definitions if r["class_name"]+"."+r["method"]==name and nroot(r)]
    assert len(matched)==1
    rr=[r for r in rows if r["method"]==name]
    stats[name]=dict(screen=matched[0]["screen"],calls=len(rr),changed=sum(r["changed_any"] for r in rr),
                     covered=sum(r["covered"] for r in rr),missed=sum(1-r["covered"] for r in rr),
                     overpredicted=sum(r["extra_any"] for r in rr),
                     by_seed_missing=[sum(1-r["covered"] for r in rr if r["seed"]==s) for s in env["seeds"]])
print(json.dumps(stats,indent=1))
savecsv("effects.csv",rows)
for filename,values in [("effects.json",stats),("effects_plans.json",plan_text)]:
    (HERE/filename).write_text(json.dumps(values,indent=2)+"\n",encoding="utf8")
