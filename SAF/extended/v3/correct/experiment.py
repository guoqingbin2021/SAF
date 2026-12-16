"""Run deterministic serial mirror and reference comparisons on five seeds."""
import argparse
import collections
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import sys

for name in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

import region
import apps
import array_oracle as oracle
import guard_bench
import runtime as rt
import numpy as np
import robust

HERE = Path(__file__).resolve().parent
COMMON = ("original","v2_eager","v3")
ALL = COMMON + ("v2_guard","no_merge","no_local","no_guard","field_local","no_order","object_guard")
COUNTS = ("partial_merges","mixed_blocks","kill_units","partial_pulls","pulled_bytes")

def subjects(part):
    if part == "primary":
        return {cls.__name__: cls for cls in apps.APPS}
    if part == "stress":
        import stress
        return {cls.__name__: cls for cls in stress.CASES}
    if part == "other":
        return {m: robust.make(m) for m in robust.METHODS if m not in oracle.ORIGINAL}
    return {**{m: robust.make(m) for m in oracle.ORIGINAL},"toggle_branch":oracle.ToggleProbe}

def resolve(part,name):
    if part in ("diagnostic","other"):
        return oracle.ToggleProbe if name=="toggle_branch" else robust.make(name)
    return subjects(part)[name]

def session(case):
    part,name,seed,n,variants = case
    cls = resolve(part,name)
    method = cls.OFFLOAD
    states = {v:region.create(cls,v) for v in variants}
    clients = {v:cls(np.random.default_rng(seed)) for v in variants}
    reference = cls(np.random.default_rng(seed))
    rows = []
    for i in range(n):
        args = guard_bench.get_args(reference,method,seed,i)
        if part == "diagnostic":
            check, observed_digest, _ = oracle.observe(reference,method,args)
        expected = getattr(reference,method)(*args)
        digest = rt.digest(reference)
        if part == "diagnostic":
            assert rt.deep_equal(check,expected) and observed_digest == digest
        for variant,(sysobj,guard) in states.items():
            obj = clients[variant]
            arg = guard_bench.get_args(obj,method,seed,i)
            equal = rt.deep_equal(arg,args)
            r = sysobj.call(obj,arg)
            logical = sysobj.logical_digest(obj) if hasattr(sysobj,"logical_digest") else rt.digest(obj)
            last = i+1 == n
            owned = len(getattr(sysobj,"owned",{}))
            close = sysobj.finish(obj) if last and hasattr(sysobj,"finish") else 0
            ret_ok,state_ok = rt.deep_equal(r.ret,expected),logical==digest
            row = dict(suite=part,subject=name,seed=seed,call=i,variant=variant,
                       args_ok=int(equal),return_ok=int(ret_ok),logical_ok=int(state_ok),
                       both_ok=int(ret_ok and state_ok),final_ok=int(rt.digest(obj)==digest) if last else "",
                       up=int(r.up),reply=int(r.down),finish=int(close),down=int(r.down+close),
                       total=int(r.up+r.down+close),guard="|".join(guard),
                       routed=int(bool(guard) or getattr(sysobj,"route","plan")!="plan"),
                       whole_object=int(isinstance(sysobj,rt.Full) or getattr(sysobj,"route","")=="full"),
                       fallback=int(r.fallback or bool(guard)),
                       faults=int(r.faults),deferred=int(owned>0),
                       **{k:int(getattr(sysobj,k,0)) for k in COUNTS})
            rows.append(row)
    return rows

def save(path,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def aggregate(rows):
    keys = ["args_ok","return_ok","logical_ok","both_ok","final_ok","up","reply","finish",
            "down","total","routed","whole_object","fallback","faults","deferred",*COUNTS]
    return dict(calls=len(rows),sessions=sum(r["final_ok"]!="" for r in rows),
                **{k:sum(int(r[k] or 0) for r in rows) for k in keys})

def groups(rows):
    grouped = collections.defaultdict(list)
    for row in rows:
        name = row['subject']
        for label in [name, "ALL"] + (["ORIGINAL12"] if name in oracle.ORIGINAL else []):
            grouped[(label,row["variant"])].append(row)
    return [dict(subject=k[0],variant=k[1],**aggregate(rr)) for k,rr in grouped.items()]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite",choices=["primary","diagnostic","other","stress"])
    parser.add_argument("--workers",type=int,default=7)
    parser.add_argument("--tag",default="")
    parser.add_argument("--pilot",action="store_true")
    cfg = parser.parse_args()
    p = cfg.suite
    variants = COMMON if p=="primary" else ALL
    seeds = list(range(1 if cfg.pilot else 5))
    n = dict(primary=30,diagnostic=20,other=20,stress=40)[p]
    tasks = [(p,name,s,n,variants) for name in subjects(p) for s in seeds]
    with ProcessPoolExecutor(max_workers=cfg.workers) as pool:
        data = list(pool.map(session,tasks))
    rows = [x for chunk in data for x in chunk]
    output = ("pilot_" if cfg.pilot else "") + cfg.tag + p
    save(HERE / (output+"_calls.csv"),rows)
    totals = groups(rows)
    save(HERE / (output+"_summary.csv"),totals)
    sources = [Path(k.__file__) for k in [region,rt,region.footprint,apps,oracle,guard_bench,robust,sys.modules['direct_guard']]]
    sources.append(Path(__file__))
    if p=="stress":
        sources.append(Path(sys.modules["stress"].__file__))
    meta = dict(suite=p,seeds=seeds,steps=n,workers=cfg.workers,labels=variants,
                python=sys.version,numpy=np.__version__,
                sha256={str(k.relative_to(region.BASE)):hashlib.sha256(k.read_bytes()).hexdigest() for k in sources})
    (HERE/(output+"_meta.json")).write_text(json.dumps(meta,indent=2)+"\n",encoding="utf-8")
    for group in totals:
        if group['subject']=="ALL" or (group['variant']=="v3" and group['both_ok']!=group['calls']):
            print(group,flush=True)

if __name__=="__main__":
    main()
