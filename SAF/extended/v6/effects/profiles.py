"""Closed type and source contracts for the five library experiments."""
import array
import hashlib
import inspect
import itertools
import math
import os
import sys
import textwrap
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ['MPLBACKEND'] = 'Agg'
os.environ['MPLCONFIGDIR'] = str(HERE / '.cache')
for k in ('OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k] = '1'
from networkx.utils.heaps import BinaryHeap
from networkx.algorithms.simple_paths import PathBuffer
from scipy.cluster.hierarchy import DisjointSet
from nltk.probability import MutableProbDist, DictionaryProbDist
from matplotlib.figure import _AxesStack


def source_sha(fn):
    return hashlib.sha256(textwrap.dedent(inspect.getsource(fn)).encode()).hexdigest()


def count_state(c):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        try:
            return c.__reduce__()[1]
        except (SystemError, OverflowError, TypeError, ValueError):
            # In CPython 3.12 the sentinel at sys.maxsize can raise SystemError.
            return ()


def integer(x):
    # Leave headroom under JSON integer conversion limits, including one increment.
    return type(x) is int and x.bit_length() <= 2048


def pair(x):
    return type(x) is tuple and len(x) == 2 and all(map(integer,x))


def in_type(tag,x):
    if tag == 'map':
        return type(x) is dict and all(integer(k) and integer(v) for k,v in x.items())
    if tag == 'count':
        if type(x) is not itertools.count:
            return False
        a = count_state(x)
        # Each admitted library method advances at most once. Both the
        # current and resulting counters must have a readable integer state.
        return len(a)==1 and integer(a[0]) and 0 <= a[0] < sys.maxsize-1
    if tag == 'list':
        return type(x) is list and all(map(integer,x))
    if tag == 'vector':
        return type(x) is array.array and x.typecode == 'd' and all(map(math.isfinite,x))
    if tag == 'set':
        return type(x) is set and all(map(pair,x))
    if tag == 'flag':
        return type(x) is bool
    if tag == 'int':
        return integer(x)
    if tag == 'heap':
        return type(x) is list and all(type(t) is tuple and len(t)==3 and integer(t[0]) and
            integer(t[1]) and (pair(t[2]) or integer(t[2])) for t in x)
    raise ValueError(tag)


class Contract:
    def __init__(self,cls,fn,fields,argcheck,digest):
        self.cls, self.fn, self.fields, self.argcheck, self.digest = cls,fn,fields,argcheck,digest
        self.code = fn.__code__

    def pinned(self):
        return self.digest == source_sha(self.fn)

    def valid(self, obj, args):
        if type(obj) is not self.cls or self.code is not self.fn.__code__:
            return False
        if inspect.getattr_static(self.cls, self.fn.__name__) is not self.fn:
            return False
        own = vars(obj)
        if type(own) is not dict or any(type(k) is not str for k in own):
            return False
        if set(own) != set(self.fields) or type(args) is not tuple:
            return False
        if any(inspect.getattr_static(self.cls, k, None) is not None for k in self.fields):
            return False
        owned = set()
        for k,kind in self.fields.items():
            x = vars(obj)[k]
            if not in_type(kind,x):
                return False
            if kind not in ('flag','int'):
                if id(x) in owned:
                    return False
                owned.add(id(x))
        return self.argcheck(obj,args)


def single(o,a):
    return len(a)==1 and integer(a[0])


def disjoint_args(o,a):
    # Overprediction on the early-return branch is safe only if each
    # predicted entry is present for every key already in _indices.
    return (single(o,a) and o._indices.keys()==o._sizes.keys()==o._parents.keys()==o._nbrs.keys())


def heap_args(o,a):
    return len(a)==3 and integer(a[0]) and integer(a[1]) and type(a[2]) is bool and all(
        integer(q[2]) for q in o._heap)


def prob_args(o,a):
    return (len(a)==3 and integer(a[0]) and type(a[1]) is float and math.isfinite(a[1])
            and 0.<a[1]<=1. and a[2] is False and o._logs is False and a[0] in o._sample_dict
            and 0 <= o._sample_dict[a[0]] < len(o._data))


def path_args(o,a):
    return len(a)==2 and integer(a[0]) and pair(a[1]) and all(pair(q[2]) for q in o.sortedpaths)


CONTRACTS = [
    Contract(MutableProbDist, MutableProbDist.update,
             dict(_samples='list',_sample_dict='map',_data='vector',_logs='flag'),prob_args,
             '2548c094bb271f2c3a02175f8f6339bc27d1855d9c4a663a614bc545b85e4c17'),
    Contract(DisjointSet, DisjointSet.add,
             dict(n_subsets='int',_sizes='map',_parents='map',_nbrs='map',_indices='map'),disjoint_args,
             '26a38bceb3be486ff76744561121eb72e45b5f2e5fe2f43625ab28b7df059f2d'),
    Contract(BinaryHeap, BinaryHeap.insert, dict(_dict='map',_heap='heap',_count='count'),heap_args,
             '061a4894e215e7e186a9aa93cd867871d9f307d5a05017b582ea68af33078a45'),
    Contract(PathBuffer, PathBuffer.push, dict(paths='set',sortedpaths='heap',counter='count'),path_args,
             '263c7499d5f5efd461824fba19b437c855a87c8f207f5333c83b73d69c0b0c2d'),
    Contract(_AxesStack, _AxesStack.add, dict(_axes='map',_counter='count'),single,
             '1ece0399c3e789ff1c41afae77e09f0fbcc181f76e4cdc955047daea8b8a6e89')
]
PROFILES = {p.fn.__qualname__: p for p in CONTRACTS}


def field_image(tag,x):
    # JSON-compatible value model. Preserve dict insertion and heap order exactly.
    if tag == 'count':
        return count_state(x)[0]
    if tag == 'map':
        return [[k,v] for k,v in x.items()]
    if tag in ('list','vector'):
        return list(x)
    if tag == 'set':
        return [list(t) for t in sorted(x)]
    if tag == 'heap':
        return [[k,n,list(q) if type(q) is tuple else q] for k,n,q in x]
    return x


def restore(tag,value):
    if tag == 'count':
        return itertools.count(value)
    if tag == 'map':
        return dict(value)
    if tag == 'vector':
        return array.array('d',value)
    if tag == 'set':
        return set(map(tuple,value))
    if tag == 'heap':
        return [(k,n,tuple(q) if type(q) is list else q) for k,n,q in value]
    if tag == 'list':
        return list(value)
    return value


def image(p,obj):
    return {k:field_image(tag,vars(obj)[k]) for k,tag in p.fields.items()}


def clone(p,state):
    result = p.cls.__new__(p.cls)
    vars(result).update({k:restore(tag,state[k]) for k,tag in p.fields.items()})
    return result


def patch(p,obj,writes):
    cells=[]
    for path in sorted(writes):
        k = path[0][1]
        if len(path)==1:
            cells.append([k,None,field_image(p.fields[k],vars(obj)[k])])
        else:
            assert len(path)==2 and path[1][0]=='s' and integer(path[1][1])
            i = path[1][1]
            cells.append([k,i,vars(obj)[k][i]])
    return cells


def apply(p,obj,cells):
    for k,i,v in cells:
        if i is None:
            vars(obj)[k]=restore(p.fields[k],v)
        else:
            vars(obj)[k][i]=v
