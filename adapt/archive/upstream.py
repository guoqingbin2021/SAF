"""Infer function-level access rules on a trusted subset of upstream library releases."""
import ast,inspect,textwrap,hashlib,types,collections,sys
from pathlib import Path
def require(q):
    if not q:raise ValueError('outside contract')
def syntax(fn):
    return ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
def digest(fn):
    # The on-disk cache covers the pinned, reviewed code roots. Source, defaults
    # and the calling convention are part of the contract, not arbitrary globals.
    return hashlib.sha256(inspect.getsource(fn).encode()).hexdigest()
def field(n):
    return n.attr if type(n)==ast.Attribute and type(n.value)==ast.Name and n.value.id=='self' else None
def expr(n):
    return ast.unparse(n)
def inspect_counter(fn):
    t=syntax(fn)
    require(len(t.args.args)==3)
    x=t.args.args[1].arg
    fields=[]
    for loop in ast.walk(t):
        if not isinstance(loop,ast.For):continue
        require(expr(loop.iter)==x+'.items()' and isinstance(loop.target,ast.Tuple))
        arg=loop.target.elts[0].id
        for s in loop.body:
            require(isinstance(s,ast.Expr) and isinstance(s.value,ast.Call))
            c=s.value
            require(c.func.attr=='update' and len(c.args)==1)
            obj=c.func.value
            if isinstance(obj,ast.Subscript):
                require(field(obj.value) and expr(obj.slice)==arg)
                fields.append(field(obj.value))
            else:
                require(field(obj))
                if isinstance(c.args[0],ast.Dict) and expr(c.args[0].keys[0])==arg:fields.append(field(obj))
    require(fields and len(fields)==len(set(fields)))
    returns=[expr(n.value) for n in ast.walk(t) if isinstance(n,ast.Return)]
    require(returns in ([],['self']))
    return fields,bool(returns)
def inspect_mapping(fn):
    t=syntax(fn);key=t.args.args[1].arg
    writes=[s for s in ast.walk(t) if type(s)==ast.Subscript and type(s.ctx)==ast.Store and expr(s.slice)==key and field(s.value)]
    name=fn.__qualname__.split('.')[-2].lstrip('_')
    return ['_'+name+field(s.value) if field(s.value).startswith('__') else field(s.value) for s in writes]
def phase(fn):
    x=syntax(fn)
    n=x.body[0]
    require(isinstance(n,ast.If))
    t=n.test
    require(isinstance(t,ast.Compare) and isinstance(t.ops[0],ast.Eq) and ast.literal_eval(t.comparators[0])==0)
    p=t.left
    require(isinstance(p,ast.BinOp) and isinstance(p.op,ast.Mod) and expr(p.left)=='i + 1')
    v=ast.literal_eval(p.right);require(type(v)==int and v>0)
    return v
def deps(cls,fn):
    t=syntax(fn);names=[]
    for node in ast.walk(t):
        name=field(node)
        if not name:continue
        called=inspect.getattr_static(cls,name,None)
        if type(called) in (property,types.FunctionType):names.append(name)
    return sorted(set(names))
def local_reads(fn):
    # Track the feature role in a comprehension and calls forwarding that variable.
    t=syntax(fn)
    loops=[n for n in ast.walk(t) if isinstance(n,ast.comprehension)]
    roles=[i.target.elts[0].id for i in loops if expr(i.iter)=='x.items()' and type(i.target)==ast.Tuple]
    calls=[n for n in ast.walk(t) if isinstance(n,ast.Call) and field(n.func) and n.args and expr(n.args[0]) in roles]
    direct=set()
    for n in ast.walk(t):
        if isinstance(n,ast.Call) and type(n.func)==ast.Attribute and n.func.attr=='get' and field(n.func.value) and n.args and len(t.args.args)>1 and expr(n.args[0])==t.args.args[1].arg:
            direct.add(field(n.func.value))
    read=[field(n) for n in ast.walk(t) if field(n)]
    return sorted(set(field(n.func) for n in calls)),sorted(direct),sorted(set(read)-direct)
def compile_plan(model,callback,is_cache,prior=None):
    cls=type(model);old={} if prior is None else prior['graph']
    graph={};rebuilt=[]
    def piece(name):
        if name in graph:return
        fn=callback if name=='@' else inspect.getattr_static(cls,name)
        if type(fn)==property:fn=fn.fget
        h=digest(fn);cached=old.get(name)
        if cached and h==cached['hash']:
            info=cached
        else:
            info={'hash':h,'deps':[]};rebuilt.append(name)
            if name=='@':info['interval']=phase(fn)
            elif name=='learn_one':info['spec']=inspect_counter(fn)
            elif name=='__setitem__':info['writes']=inspect_mapping(fn)
            else:
                info['deps']=deps(cls,fn)
                info['reads']=local_reads(fn)
        graph[name]=info
        for dep in info['deps']:piece(dep)
    if is_cache:
        for n in ('__setitem__','__getitem__','get','__contains__','getsizeof'):piece(n)
        fields=[s for s in graph['__setitem__']['writes'] if type(vars(model).get(s))==dict]
        require(len(fields)==1 and model.getsizeof is cls.getsizeof)
        kind=False;dense=False
    else:
        piece('learn_one');piece('predict_proba_one')
        fields,kind=graph['learn_one']['spec']
        require(all(type(vars(model).get(s)) in (collections.Counter,collections.defaultdict) for s in fields))
        reached=set();opaque=set()
        for name,node in graph.items():
            if name=='learn_one':continue
            forward,direct,others=node['reads']
            for callee in forward:reached.update(graph[callee]['reads'][1])
            # Cardinality reads use the ordered client key set, including new keys.
            if name!='n_terms':opaque.update(others)
        dense=bool(set(fields)-reached or set(fields)&opaque)
    piece('@')
    return {'fields':fields,'returns':kind,'dense':dense,'period':graph['@']['interval'],'graph':graph},len(rebuilt)

