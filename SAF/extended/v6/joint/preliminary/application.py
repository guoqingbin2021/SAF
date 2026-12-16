"""Online digit triage, using an unmodified scikit-learn nearest-neighbor search."""
import os
for name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='1'
import sys, ast, inspect, textwrap
from pathlib import Path
from time import perf_counter_ns as ns
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'v3'/'live'))
if (HERE.parents[1]/'v4'/'library'/'localdeps').is_dir():
    sys.path.insert(0,str(HERE.parents[1]/'v4'/'library'/'localdeps'))
import measure as t
import numpy as np
import sklearn
from sklearn.neighbors import NearestNeighbors
from workloads import data

class Triage:
    def query(self, pixels, target, group, start, stop):
        nearest = int(NearestNeighbors(n_neighbors=1, algorithm='brute', n_jobs=1).fit(
            self.templates[start:stop]).kneighbors(pixels[None, :], return_distance=False)[0, 0])
        prediction = int(self.labels[start + nearest])
        self.errors[group] += int(prediction != target)
        self.seen[group] += 1
        return prediction

    def notify(self, prediction, target, group):
        if prediction != target:
            return self.errors[group], self.seen[group]

    def reset(self, previous):
        self.errors[previous] = 0
        self.seen[previous] = 0

def triage(raw):
    obj=Triage()
    for f in ('templates','labels','errors','seen'):
        setattr(obj,f,getattr(raw,f))
    return obj

def session(seed):
    obj,events=t.make_session('optdigits',seed,96)
    _,_,edges,breaks=data('optdigits')
    changes=[]
    cursor=breaks[:-1].copy()
    for i,(source,_,args) in enumerate(events):
        edits=[]
        if i:
            pixels,target,g,lo,hi=events[i-1][2]
            pos=int(cursor[g])
            edits=[('templates',pos,pixels.astype(np.uint8)),('labels',pos,target)]
            cursor[g]=lo+(pos-lo+1)%(hi-lo)
        # Rotating reset in the benchmark application. No look-ahead.
        reset=events[i-2][2][2] if i and i%13==0 else None
        changes.append((source,edits,args,reset))
    return triage(obj),changes

def parse(fn):
    return ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]

def require(val):
    if not val: raise ValueError('callback outside supported subset, run locally')

def slots(node,args,fields):
    require(isinstance(node,ast.Subscript) and isinstance(node.value,ast.Attribute)
            and isinstance(node.value.value,ast.Name) and node.value.value.id==args[0]
            and node.value.attr in fields and isinstance(node.slice,ast.Name)
            and node.slice.id in args[1:])
    return node.value.attr,args.index(node.slice.id)-1

def callback(fn,fields):
    # Exact tuple of counters under one ==, !=, <, >= on two scalar arguments.
    f=parse(fn)
    args=[a.arg for a in f.args.args]
    require(len(args)==4 and len(f.body)==1 and isinstance(f.body[0],ast.If))
    cond=f.body[0]; cmp=cond.test
    require(not cond.orelse and isinstance(cmp,ast.Compare) and len(cmp.ops)==1 and
            isinstance(cmp.ops[0],(ast.Eq,ast.NotEq,ast.Lt,ast.GtE)))
    sides=(cmp.left,cmp.comparators[0])
    require(all(isinstance(x,ast.Name) and x.id in args[1:] for x in sides))
    require(len(cond.body)==1 and isinstance(cond.body[0],ast.Return)
            and isinstance(cond.body[0].value,ast.Tuple))
    locations=tuple(slots(n,args,fields) for n in cond.body[0].value.elts)
    require(locations and all(pos==2 for _,pos in locations))
    return type(cmp.ops[0]).__name__,tuple(args.index(x.id)-1 for x in sides),locations

def resets(fn,fields):
    f=parse(fn)
    args=[a.arg for a in f.args.args]
    require(len(args)==2 and len(f.body)>0)
    overwrite=[]
    for st in f.body:
        require(isinstance(st,ast.Assign) and len(st.targets)==1
                and isinstance(st.value,ast.Constant) and type(st.value.value) is int
                and st.value.value==0)
        overwrite.append(slots(st.targets[0],args,fields)[0])
    return tuple(overwrite)

if __name__=='__main__':
    t.pin(12)
    o,events=session(0)
    a=t.Analyzer(Triage.query); print(a.plan_src)
    guard=t.DirectGuard(Triage.query,a)
    layout=t.Layout(t.schema(o))
    selector=t.PageSelector(o,guard,layout)
    print('elided',selector.elided, 'ops',selector.ops)
    print('callback',callback(Triage.notify,a.write_fields),resets(Triage.reset,a.write_fields))
    args=events[0][2]
    print(selector(o,args,layout))
    print(t.ordered_plan(o,guard,args,layout))
    print(o.query(*args))

