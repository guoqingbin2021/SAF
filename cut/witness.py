"""Bounded reduced execution. No external functions called. Opaque symbolic
objects deliberately do not claim to implement library semantics."""
from mine import *
import builtins,types,warnings,itertools
warnings.simplefilter('ignore',SyntaxWarning)
class Stub:
    def __init__(self,v):self.v=v
    def __getattr__(self,k):
        if k.startswith('__'):raise AttributeError(k)
        return self
    def __repr__(self):return 'opaque'+str(self.v)
    def __bool__(self):return bool(self.v)
    def __str__(self):return str(self.v)
    def __int__(self):return self.v
    def __float__(self):return float(self.v)
    def __iter__(self):return iter(())
    def __len__(self):return int(bool(self.v))
    def __hash__(self):return hash(self.v)
    def __eq__(self,o):return isinstance(o,Stub) and self.v==o.v
    def __lt__(self,o):return not self.v
    def __gt__(self,o):return bool(self.v)
    __le__=__lt__;__ge__=__gt__
    def __call__(self,*a,**kw):return self
    def __getitem__(self,k):return self
    def __contains__(self,k):return False
    __add__=__sub__=__radd__=__rsub__=__truediv__=__mul__=__rmul__=__or__=__and__=__mod__=__getitem__
def freeze(x):
    t=type(x)
    if t in (str,int,bool,float,bytes,type(None)):return t.__name__,repr(x)
    if t==Stub:return 'opaque',x.v
    if t==dict:return 'dict',tuple((freeze(k),freeze(v)) for k,v in x.items())
    if t in (tuple,list,set,frozenset):
        z=tuple(map(freeze,x))
        return t.__name__,tuple(sorted(z)) if t in (set,frozenset) else z
    raise ValueError('domain')
def safe(src,entry,stub):
    env={'__builtins__':{}}
    for n in 'str bytes int float len repr tuple set list dict frozenset zip enumerate hash bool min max abs sorted sum any all isinstance round ValueError TypeError KeyError IndexError Exception AssertionError'.split():env[n]=getattr(builtins,n)
    names={};h={}
    for k,s in src.items():
        t,n,args,kw=syntax(s)
        require(k==t.name and k not in ('__del__','__getattr__','__getattribute__','__setattr__','__new__','__delattr__'))
        require(not any(type(x) in (ast.While,ast.Try,ast.For,ast.Pow,ast.LShift,ast.GeneratorExp,ast.Raise,ast.AsyncFor) or type(x)==ast.Attribute and x.attr.startswith('__') or type(x)==ast.Constant and type(x.value)==int and abs(x.value)>10000 for x in n))
        for x in n:
            if type(x)==ast.Name and x.id not in env and not x.id.startswith('__') and stub:env[x.id]=Stub(1)
        prop=bool(t.decorator_list)
        t.decorator_list=[];t.returns=None;t.args.defaults=[];t.args.kw_defaults=[None]*len(kw)
        for x in t.args.posonlyargs+t.args.args+t.args.kwonlyargs:x.annotation=None
        code=compile(ast.fix_missing_locations(ast.Module(body=[t],type_ignores=[])),'<method>','exec')
        exec(code,env,h)
        names[k]=property(h[k]) if prop else h[k]
        if k==entry:meta=args[1:],kw
    return type('Fixture',(),names),h[entry],meta
def arg(i,seed,kind):
    n=1+(seed*5+i)%11
    return (n,True,False,None,'2','a',(),(1,2),{},[],set(),0,Stub(n),Stub(0))[kind]
def run(pair,seed,mode,raw,mask):
    cls,f,(a,b)=pair
    obj=object.__new__(cls);d=copy.deepcopy(raw)
    vals=[arg(i+20,seed,mode) for i in range(len(a)+len(b))]
    if mask is not None:keep=set(mask)
    obj.__dict__.update({k:v for k,v in d.items() if mask is None or k in keep})
    val=f(obj,*vals[:len(a)],**dict(zip(b,vals[len(a):])))
    if mask is not None:
        d.update({k:v for k,v in obj.__dict__.items() if k in keep})
    else:d=obj.__dict__
    return freeze(val),freeze(d)
def attempt(pair,seed,fm,am,keys,masks):
    raw={k:arg(i,seed,fm) for i,k in enumerate(keys)}
    raw['sentinel']=seed
    truths=[]
    for i in range(2):
        v=run(pair[i],seed,am,raw,None)
        if run(pair[i],seed,am,raw,masks[i])!=v:return 'error'
        truths.append(v)
    try:
        z=run(pair[1],seed,am,raw,masks[0])
        return 'different' if z!=truths[-1] else 'match'
    except Exception as e:return type(e).__name__
def search(pair,keys,masks,stub):
    best=None
    for fm,am in ([(12,12),(13,13),(12,13),(13,12),(0,12),(1,12),(2,13),(3,12),(4,12)] if stub else [(j,j) for j in range(12)]+[(3,0),(0,3),(0,4),(1,0),(2,0),(4,0),(8,4),(9,0)]):
        try:r=attempt(pair,20000,fm,am,keys,masks)
        except Exception:continue
        if r!='match':return (fm,am)
        if best is None:best=(fm,am)
    return best
