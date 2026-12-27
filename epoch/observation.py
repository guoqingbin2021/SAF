"""Exact callback bytecode contracts. Ordinary CPython 3.12 functions only."""
import dis,sys,types
from typing import NamedTuple
def require(v):
    if not v: raise ValueError('unverified observation')
def stamp(f):
    require(type(f) is types.FunctionType and f.__defaults__ is None and f.__kwdefaults__ is None and f.__closure__ is None)
    c=f.__code__
    require(not (c.co_flags & 0x2ac or c.co_cellvars or c.co_freevars or c.co_exceptiontable or c.co_kwonlyargcount))
    return f,id(c),c
def probe(obj,is_cache,x):
    return obj.get(x) if is_cache else obj.predict_proba_one(x)
def service_stamp(f):
    return stamp(f),stamp(f.__globals__.get('probe'))
class Demand(NamedTuple):
    period:int
    target:object    # None is the current key. Other targets are exact str or int.
    def key(self,k):
        return k if self.target is None else self.target
def exact(c,t):
    require(c.co_argcount==t.co_argcount and c.co_code==t.co_code and c.co_names==t.co_names)
    require(len(c.co_consts)==len(t.co_consts) and all(type(v) is type(w) and v==w for v,w in zip(c.co_consts,t.co_consts)))
def parse(f,service=False):
    require(sys.implementation.name=='cpython' and sys.version_info[:2]==(3,12))
    c=stamp(f)[2]
    ops=list(dis.get_instructions(c))
    require(len(ops)>10 and ops[4].opname=='LOAD_CONST')
    p=ops[4].argval
    require(type(p) is int and 0<p<2**31)
    target=None
    if service:
        other=service_stamp(f)[1][2]
        exact(other,probe.__code__)
        args='o,a,x,i';expr='probe(o,a,x)'
    else:
        args='o,k,i';expr='o[k]'
        if ops[10].opname=='LOAD_CONST':
            target=ops[10].argval
            require(type(target) in (str,int) and len(str(target))<=256)
            expr='o['+repr(target)+']'
    # Only built-in bounded literals reach the compiler. No application code runs here.
    text=f'def _({args}):\n if (i+1)%{p}==0:return {expr}\n return None\n'
    t=compile(text,'<checked observer>','exec',dont_inherit=True).co_consts[0]
    exact(c,t)
    return Demand(p,target)
def period(f,service=False):
    d=parse(f,service)
    require(d.target is None)
    return d.period
