"""Reproduce the older seven probes and test a narrow default-argument specialization.

The original analyzer remains untouched. The specialization runs only on an exact
generated optional-alias pattern with a concrete None argument. It is not used
in the measured benchmark.
"""
from __future__ import annotations
import ast,inspect,json,hashlib,pickle
from queries import HERE,SEEDS,analyze,records
from benchmark import dump,project,reconstruct,check_equal
from field_checks import cases,check
from footprint import Recorder,ALL
import numpy as np

def specialize(a,o,args):
    binding=a.signature.bind(o,*args)
    binding.apply_defaults()
    fn=ast.parse(a.plan_src).body[0]
    patched=[]
    for i,node in enumerate(fn.body):
        if not (isinstance(node,ast.If) and not node.orelse and len(node.body)==1 and isinstance(node.body[0],ast.Assign)):continue
        stmt=node.body[0]
        if len(stmt.targets)!=1 or not isinstance(stmt.targets[0],ast.Name):continue
        key=stmt.targets[0].id
        if key not in binding.arguments or binding.arguments[key] is not None:continue
        if ast.unparse(node.test)!=f'_R.rd({key}) is None':continue
        if ast.unparse(stmt.value)!=f"_R.pa(_ROOT, '{key}')":continue
        if any(isinstance(j,ast.Name) and j.id==key and isinstance(j.ctx,ast.Store) for st in fn.body[:i] for j in ast.walk(st)):continue
        node.test=ast.parse(f'{key} is None',mode='eval').body
        patched.append(key)
    if not patched:raise RuntimeError("no matching optional alias")
    source=ast.unparse(fn)
    ns=dict(a.func.__globals__);ns.update(_ROOT=(),_ALL=ALL,np=np)
    exec(compile(source,'<specialized-optional-alias>','exec'),ns)
    r=Recorder(o)
    ns['__plan__'](r,*tuple(binding.arguments.values())[1:])
    return r.recs,source,patched

def replay(seed,o,name,args):
    baseline=check(o,name,args)
    a=analyze(o,name);before=dump(o)
    changed=[];source=a.plan_src
    try:rs=records(a,o,args)
    except TypeError:
        rs,source,changed=specialize(a,o,args)
    root=any(not p for p,m in rs)
    fields=sorted(set(p[0][1] for p,m in rs if p))
    pkt=('full',None,o) if root else project(o,rs,set())
    clone=reconstruct(pickle.loads(dump(pkt)),None)
    expected=getattr(o,name)(*args)
    result=getattr(clone,name)(*args)
    equal=check_equal(expected,result)
    assert equal and before==dump(o)
    assert root or set(baseline['observed'])<=set(fields)
    return dict(seed=seed,original=baseline,changed=changed,plan=source,root=root,fields=fields,returned_equal=equal,source_unchanged=before==dump(o),
                full_packet_B=len(dump(('full',None,o))),projected_packet_B=len(dump(pkt)))
if __name__=='__main__':
    rows=[replay(s,o,n,args) for s in range(5) for o,n,args in cases(s)]
    (HERE/'legacy.json').write_text(json.dumps(rows,indent=1),encoding='utf8')
    for r in rows[:7]:print(r['original']['receiver'],r['changed'],r['root'],r['full_packet_B'],r['projected_packet_B'])

