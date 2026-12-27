"""Post hoc linked-index contracts. Use only for these pinned SciPy bodies.
Input is a plain forest or circular list keyed by integers. Offline replay only."""
import inspect,textwrap,ast,hashlib,sys
import numpy as np
from scipy.cluster.hierarchy import DisjointSet as DS
def verify():
    for name,digest in [('__getitem__','976a21e9592cc4f6765edbcd57f424b5d4cee2e8528787195590967e3c8b170e'),
        ('subset','068cc9d73fd26d494f8e003ef86baf5d0a15b224141b9912b1f72f20204cbe68')]:
        got=ast.dump(ast.parse(textwrap.dedent(inspect.getsource(getattr(DS,name)))))
        assert hashlib.sha256(got.encode()).hexdigest()==digest
def integer(x):
    return type(x) is int or isinstance(x,np.integer) and x.dtype.kind in 'iu' and type(x) is x.dtype.type
def probe(code,values):
    obj=values['self'];x=values['x']
    field='_parents' if code is DS.__getitem__.__code__ else '_nbrs'
    if type(obj)!=DS or not integer(x) or x not in obj._indices:raise ValueError()
    src=vars(obj)[field]
    if type(src)!=dict or type(obj._indices)!=dict:raise ValueError()
    links={};seen={};a=x
    while a not in links:
        if len(links)>=4096 or not integer(a):raise ValueError()
        links[a]=src[a];seen[a]=obj._indices[a]
        a=src[a]
    if not integer(a):raise ValueError()
    if field=='_parents' and a!=src[a] or field=='_nbrs' and a!=x:raise ValueError()
    copy=object.__new__(DS);vars(copy).update({field:links,'_indices':seen})
    before=links.copy()
    result=getattr(copy,code.co_name)(x)
    if field=='_parents':
        expected=src.copy();expected.update(links)
        changed=sum(v!=before[k] for k,v in links.items())
    else:expected=None;changed=0
    return result,expected,changed,len(links)
def check(item,live,value):
    result,expected,changes,size=item
    agree=type(result)==type(value) and result==value
    if expected is not None:agree=agree and live._parents==expected
    return bool(agree),changes,size

