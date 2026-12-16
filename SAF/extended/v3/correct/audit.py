"""Compare the pinned pre-audit build with the corrected implementation."""
import argparse
import copy
import importlib
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import sys
from pathlib import Path

import experiment as ex
import region_before
import region
import numpy as np
import runtime as rt

HERE = Path(__file__).resolve().parent


def run(task):
    mod,version,subject,seed,n = task
    cls = getattr(importlib.import_module(mod),subject)
    lib = region_before if version=="before" else region
    session,guard = lib.create(cls,"v3")
    client = cls(np.random.default_rng(seed))
    ref = cls(np.random.default_rng(seed))
    rows = []
    error = ""
    for i in range(n):
        args = ref.client_step(i,np.random.default_rng([seed,i]))
        # Preserve pre-call argument contents when an argument aliases state.
        orig_args = copy.deepcopy(args)
        expected = getattr(ref,cls.OFFLOAD)(*args)
        digest = rt.digest(ref)
        row = dict(subject=subject,version=version,seed=seed,step=i,completed=0,
                   args_ok="",return_ok="",logical_ok="",both_ok="",final_ok="",up="",reply="",
                   finish="",total="",faults="",route="blocked",reason="",error="")
        if error:
            row["error"] = "skipped_after_error"
        else:
            try:
                arg = client.client_step(i,np.random.default_rng([seed,i]))
                eq = rt.deep_equal(arg,orig_args)
                r = session.call(client,arg)
                current = session.logical_digest(client) if hasattr(session,"logical_digest") else rt.digest(client)
                ret = rt.deep_equal(expected,r.ret)
                state = digest==current
                closing = i == n-1
                finish = session.finish(client) if closing and hasattr(session,"finish") else 0
                route = "full" if isinstance(session,rt.Full) else ("field" if guard else "plan")
                reason = "|".join(guard)
                row.update(completed=1,args_ok=int(eq),return_ok=int(ret),logical_ok=int(state),
                           both_ok=int(ret and state),final_ok=int(rt.digest(client)==digest) if closing else "",
                           up=int(r.up),reply=int(r.down),finish=int(finish),
                           total=int(r.up+r.down+finish),faults=int(r.faults),
                           route=getattr(session,"route",route),reason=getattr(session,"reason",reason))
            except Exception as exc:
                error = type(exc).__name__+" "+str(exc)
                row["error"] = error
        rows.append(row)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("version",choices=["before","after"])
    p.add_argument("--workers",default=7,type=int)
    p.add_argument("--module",default="reviewset")
    cfg = p.parse_args()
    mod = importlib.import_module(cfg.module)
    seeds,n = list(range(5)),20
    tasks = [(cfg.module,cfg.version,cls.__name__,s,n) for cls in mod.CASES for s in seeds]
    with ProcessPoolExecutor(max_workers=cfg.workers) as pool:
        chunks = list(pool.map(run,tasks))
    records = [r for group in chunks for r in group]
    name = cfg.module + "_" + cfg.version
    ex.save(HERE/(name+"_calls.csv"),records)
    totals = []
    for label in [cls.__name__ for cls in mod.CASES]+["ALL"]:
        rr = [r for r in records if r["subject"]==label or label=="ALL"]
        cols = ["completed","args_ok","return_ok","logical_ok","both_ok","final_ok",
                "up","reply","finish","total","faults"]
        sums = {k:sum(int(r[k] or 0) for r in rr) for k in cols}
        routes = {k:sum(r["route"]==k for r in rr) for k in ("plan","field","full","local","blocked")}
        errors = sorted({r["error"] for r in rr if r["error"]})
        reasons = sorted({r["reason"] for r in rr if r["reason"]})
        totals.append(dict(subject=label,version=cfg.version,scheduled=len(rr),**sums,
                           **routes,reasons=";".join(reasons),errors=";".join(errors)))
        print(label,sums["both_ok"],sums["final_ok"],routes,reasons,errors,flush=True)
    ex.save(HERE/(name+"_summary.csv"),totals)
    chosen = region_before if cfg.version=="before" else region
    modules = [chosen,mod,ex,rt,chosen.footprint,sys.modules["direct_guard"]]
    sources = [Path(m.__file__) for m in modules] + [Path(__file__)]
    meta = dict(suite=cfg.module,version=cfg.version,seeds=seeds,steps=n,workers=cfg.workers,
                python=sys.version,numpy=np.__version__,sha256={
                str(k.relative_to(region.BASE)):hashlib.sha256(k.read_bytes()).hexdigest() for k in sources})
    (HERE/(name+"_meta.json")).write_text(json.dumps(meta,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
