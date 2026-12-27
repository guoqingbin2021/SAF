"""Finite field closure. A candidate still needs a value-only, deterministic call
contract, plain direct attributes and independent data. Never run arbitrary inputs."""
import ast,inspect,textwrap
from functools import lru_cache
def field(e):
    return isinstance(e,ast.Attribute) and isinstance(e.value,ast.Name) and e.value.id=='self'
def rooted(e):
    while isinstance(e,(ast.Attribute,ast.Subscript)):
        if field(e):return e.attr
        e=e.value
def arg(e,params):
    return any(isinstance(z,ast.Name) and z.id in params for z in ast.walk(e))
class Stop(ValueError):pass
def demand(f,resolve,stack=()):
    if f.name in stack or len(stack)>7:raise Stop('cycle/depth')
    params={a.arg for a in (f.args.posonlyargs+f.args.args)[1:]}
    nodes=[n for s in f.body for n in ast.walk(s)]
    parents={v:u for u in nodes for v in ast.iter_child_nodes(u)}
    fields=set();keys=set();effects=set();edges=set()
    for x in nodes:
        parent=parents.get(x)
        if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.Lambda,ast.ClassDef,ast.Yield,ast.YieldFrom,ast.Await,ast.Global,ast.Nonlocal)):
            raise Stop('scope')
        if isinstance(x,ast.Name):
            if x.id in ('super','locals','eval','exec','vars','globals'):raise Stop('implicit')
            if x.id=='self' and (not field(parent) or type(x.ctx)!=ast.Load):raise Stop('receiver')
        if field(x):
            a=x.attr
            if a.startswith('__'):raise Stop('special')
            if isinstance(parent,ast.Call) and parent.func is x:
                target=resolve(a)
                if target is None:raise Stop('unresolved')
                child=demand(target,resolve,stack+(f.name,))
                fields.update(child[0]);effects.update(child[2]);edges.add(a);edges.update(child[3])
                if child[1] and any(arg(y,params) for y in [*parent.args,*(k.value for k in parent.keywords)]):keys.add('helper')
            else:fields.add(a)
        if isinstance(x,ast.Subscript) and rooted(x.value) and arg(x.slice,params):keys.add('index')
        if isinstance(x,ast.Compare):
            for l,op,r in zip([x.left]+x.comparators,x.ops,x.comparators):
                if isinstance(op,(ast.In,ast.NotIn)) and rooted(r) and arg(l,params):keys.add('member')
        if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and rooted(x.func.value) and x.args:
            if x.func.attr in ('get','pop','setdefault','index','count','discard','remove','add','__getitem__') and arg(x.args[0],params):
                keys.add(x.func.attr)
            if x.func.attr in ('pop','setdefault','discard','remove','add','clear','update','append','extend','insert','sort'):
                effects.add(rooted(x.func.value))
        if isinstance(x,(ast.Attribute,ast.Subscript)) and isinstance(x.ctx,(ast.Store,ast.Del)) and rooted(x):effects.add(rooted(x))
    if not fields:raise Stop('no_fields')
    return tuple(sorted(fields)),tuple(sorted(keys)),tuple(sorted(effects)),tuple(sorted(edges))
@lru_cache(None)
def source(fn):
    if not inspect.isfunction(fn) or hasattr(fn,'__wrapped__'):raise Stop('decorated')
    tree=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    if not isinstance(tree,ast.FunctionDef) or tree.decorator_list:raise Stop('binding')
    return tree
def runtime(cls,name):
    if cls.__getattribute__ is not object.__getattribute__ or getattr(cls,'__getattr__',None):raise Stop('dynamic')
    def find(n):
        fn=inspect.getattr_static(cls,n,None)
        return source(fn)
    out=demand(find(name),find)
    if out[2]:raise Stop('updates')
    for n in out[0]:
        if inspect.getattr_static(cls,n,None) is not None:raise Stop('descriptor')
    return out
def project(obj,fields):
    if any(n not in vars(obj) for n in fields):raise Stop('missing')
    return {k:v for k,v in vars(obj).items() if k in fields}

