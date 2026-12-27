"""Closed basic blocks with explicit observation barriers. Five held map APIs.
Every execution runs the original installed lookup and assignment operations."""
from channel import *
import inspect,textwrap,ast,hashlib,importlib,csv,random,os,collections
from functools import lru_cache
SPECS=['bidict.bidict','munch.Munch','addict.Dict','dotmap.DotMap','box.Box']
@lru_cache(None)
def lookup(spec):
    module,name=spec.split('.')
    return getattr(importlib.import_module(module),name)
def step(state,key,delta):
    value=state[key]
    state[key]=value+delta
    return value
class Observe(dict):
    def __getitem__(self,k):
        self.log.append(('read',k));return super().__getitem__(k)
    def __setitem__(self,k,v):
        self.log.append(('write',k));super().__setitem__(k,v)
def compiler(fn):
    # Restricted three-statement, one-key, integer effect recognizer.
    f=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    params=[a.arg for a in f.args.args]
    assert len(params)==3 and len(f.body)==3 and not f.decorator_list and not f.args.defaults
    read,store,ret=f.body
    assert isinstance(read,ast.Assign) and len(read.targets)==1 and isinstance(read.targets[0],ast.Name)
    var=read.targets[0].id
    assert var not in params and isinstance(read.value,ast.Subscript)
    state=params[0];key=ast.unparse(read.value.slice)
    assert key in params[1:] and ast.unparse(read.value.value)==state
    idx=params.index(key)-1
    update=params[2-idx]
    assert ast.unparse(store)==f'{state}[{key}] = {var} + {update}' and ast.unparse(ret)=='return '+var
    o=Observe(a=41);o.log=[];args=('a',2)[::1 if idx==0 else -1]
    assert fn(o,*args)==41 and o.log==[('read','a'),('write','a')]
    return idx
@lru_cache(None)
def cached(fn):return compiler(fn)
def partition(n,obs,edits):
    # Observations after i and local edits before j are separate barriers.
    return {n-1}|set(obs)|{j-1 for j in edits if j>0}
def blockify(ops,boundaries,cap):
    groups=[];batch=[]
    for i,v in enumerate(ops):
        batch.append(v)
        if i in boundaries or len(batch)==cap or i+1==len(ops):
            groups.append(tuple(batch));batch=[]
    return groups
def make(cls,items):
    o=cls()
    for k,v in items.items():o[k]=v
    return o
def task(data,seed):
    g=random.Random(seed)
    vals={'r'+str(i):i*100000+int(sum(map(int,row))) for i,row in enumerate(data)}
    keys=g.sample(list(vals),38)
    ops=[(g.choice(keys[:4 if i%3 else 32]),g.randrange(1,27)) for i in range(64)]
    barriers={7,15,23,31,39,47,55,63}
    obs={i:(ops[i][0],keys[(i//8)%4]) for i in barriers}
    resets={16:ops[13][0],32:ops[31][0],48:ops[43][0]}
    return vals,ops,barriers,obs,resets
