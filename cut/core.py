"""Receiver effects for a closed, non-reflective registry with ordinary data arguments.
No inference of remote eligibility for arbitrary Python objects."""
import ast,inspect,textwrap,hashlib
from collections import defaultdict
class Wide(Exception):pass
def require(v):
    if not v:raise Wide()
def syntax(src):
    t=ast.parse(textwrap.dedent(src)).body[0]
    require(isinstance(t,ast.FunctionDef) and not t.args.vararg and not t.args.kwarg)
    require(not t.decorator_list or [ast.unparse(v) for v in t.decorator_list]==['property'])
    ns=[u for x in t.body for u in ast.walk(x)]
    require(not any(isinstance(x,(ast.Global,ast.Nonlocal,ast.FunctionDef,ast.ClassDef,ast.Lambda,ast.NamedExpr,ast.Match,ast.Yield,ast.YieldFrom,ast.AsyncFunctionDef,ast.Import,ast.ImportFrom,ast.Delete,ast.With)) for x in ns))
    require(not any(type(x)==ast.Name and x.id in ('getattr','setattr','delattr','globals','locals','vars','eval','exec','super','dir','object') for x in ns))
    args=[a.arg for a in t.args.posonlyargs+t.args.args]
    kw=[a.arg for a in t.args.kwonlyargs]
    return t,ns,args,kw
def refs(x,env):
    if type(x)==ast.Name:return x.id in env
    if type(x)==ast.IfExp:return refs(x.body,env) or refs(x.orelse,env)
    if type(x)==ast.BoolOp:return any(refs(v,env) for v in x.values)
    return False
def local(parsed,positions,source,extern):
    """Summarize one receiver-alias context. Join by union, never strong-kill a may alias."""
    t,ns,args,kw=parsed
    env=set(positions);allow=set();fields=set();write=set();deps=set();called=set()
    # Only caller-provided, closed global identities may use the external table.
    # A local binding anywhere in this scope shadows the global symbol.
    bound=set(args+kw)|{x.id for x in ns if isinstance(x,ast.Name) and isinstance(x.ctx,ast.Store)}
    bound.update(x.name for x in ns if isinstance(x,ast.ExceptHandler) and x.name)
    require(not (bound & extern))
    assignments=[]
    for x in ns:
        if type(x) in (ast.Assign,ast.AnnAssign) and x.value is not None:
            assignments.append((x.targets if type(x)==ast.Assign else [x.target],x.value))
    def permit(x):
        if type(x)==ast.Name:allow.add(x)
        if type(x)==ast.IfExp:permit(x.body);permit(x.orelse)
        if type(x)==ast.BoolOp:
            for v in x.values:permit(v)
    while True:
        size=len(env)
        for targets,v in assignments:
            if refs(v,env):
                require(all(type(x)==ast.Name for x in targets))
                permit(v);env.update(x.id for x in targets)
        if size==len(env):break
    for x in ns:
        if type(x)!=ast.Call:continue
        f=x.func
        internal=type(f)==ast.Attribute and refs(f.value,env)
        external=type(f)==ast.Name and f.id in extern
        if internal or external:
            k=f.attr if internal else f.id
            require(k in source and source[k] is not None)
            node,_,formal,kwonly=source[k]
            require(not node.decorator_list)
            vs=([f.value] if internal else [])+list(x.args)
            require(len(vs)<=len(formal) and not any(type(v)==ast.Starred for v in vs))
            pairs=list(zip(formal,vs))+[(u.arg,u.value) for u in x.keywords]
            require(all(n in formal+kwonly for n,v in pairs))
            require(len({n for n,v in pairs})==len(pairs))
            require(not internal or k not in extern)
            active=set()
            for n,v in pairs:
                if refs(v,env):active.add(n);permit(v)
            deps.add((k,tuple(sorted(active))));called.add(f)
        # A spelling does not prove builtin identity. A possible receiver
        # passed to an unregistered callable must fail the final use check.
    for x in ns:
        if type(x)==ast.Attribute and refs(x.value,env):
            require(not x.attr.startswith('__'))
            permit(x.value)
            if x in called:continue
            if x.attr in source and x.attr not in extern:
                u=source[x.attr]
                require(u and u[0].decorator_list and u[2] and isinstance(x.ctx,ast.Load))
                deps.add((x.attr,(u[2][0],)))
            else:
                fields.add(x.attr)
                if type(x.ctx)!=ast.Load:write.add(x.attr)
        if type(x)==ast.Compare and all(isinstance(u,(ast.Is,ast.IsNot)) for u in x.ops):
            for a in [x.left]+x.comparators:
                if type(a)==ast.Name:permit(a)
    require(all(v in allow for v in ns if type(v)==ast.Name and v.id in env and type(v.ctx)==ast.Load))
    return fields,write,deps
class Index:
    """Private persistent graph, keyed by definition and receiver-argument context."""
    def __init__(self):
        self.height={};self.src={};self.parsed={};self.memo={};self.reverse=defaultdict(set);self.ext=frozenset()
    def install(self,src,entry,extern=()):
        src=dict(src);ext=frozenset(extern)
        diff={k for k in self.src.keys()|src.keys() if self.src.get(k)!=src.get(k)}
        dirty={v for v in self.memo if v[0] in diff}
        if self.src.keys()!=src.keys() or ext!=self.ext:dirty=set(self.memo)
        stack=list(dirty)
        while stack:
            for v in self.reverse[stack.pop()]:
                if v not in dirty:dirty.add(v);stack.append(v)
        for v in dirty:
            self.height.pop(v,None)
            for child in self.memo.pop(v)[2]:self.reverse[child].discard(v)
        for k in diff:
            self.parsed.pop(k,None)
            if k in src:
                try:self.parsed[k]=syntax(src[k])
                except (Wide,SyntaxError,ValueError,IndexError):self.parsed[k]=None
        self.src=src;self.ext=ext;self.parses=len(diff & src.keys());self.visits=self.hits=0
        visiting=set()
        def visit(key):
            if key in self.memo:
                require(len(visiting)+self.height[key]<=32)
                self.hits+=1;return self.memo[key]
            require(key not in visiting and len(visiting)<32)
            visiting.add(key);self.visits+=1
            node=self.parsed.get(key[0]);require(node)
            f,w,deps=local(node,key[1],self.parsed,ext)
            for v in sorted(deps):
                a,b,_=visit(v);f.update(a);w.update(b)
            visiting.remove(key)
            for v in deps:self.reverse[v].add(key)
            self.height[key]=1+max((self.height[v] for v in deps),default=0)
            self.memo[key]=(frozenset(f),frozenset(w),deps)
            return self.memo[key]
        try:
            node=self.parsed.get(entry);require(node and node[2] and node[2][0]=='self')
            f,w,_=visit((entry,('self',)))
            self.writes=w;return sorted(f)
        except Wide:
            self.writes=None;return None
def collect(cls,entry):
    """Closed hierarchy of normal functions and properties, source installed atomically."""
    if any(n in vars(c) for n in ('__getattribute__','__getattr__','__setattr__','__delattr__') for c in cls.__mro__ if c is not object):raise Wide()
    out={};stack=[entry]
    while stack:
        n=stack.pop()
        if n in out:continue
        d=inspect.getattr_static(cls,n,None)
        if isinstance(d,property):d=d.fget
        if not inspect.isfunction(d):
            if d is not None and hasattr(type(d),'__get__'):raise Wide()
            continue
        require(not d.__closure__)
        raw=textwrap.dedent(inspect.getsource(d));out[n]=raw
        stack.extend(x.attr for x in ast.walk(ast.parse(raw)) if isinstance(x,ast.Attribute) and not x.attr.startswith('__'))
    return out
def summarize(cls,name,cache=None):
    try:
        src=collect(cls,name)
        x=Index();f=x.install(src,name)
        memo={n:dict(sha=hashlib.sha256(s.encode()).hexdigest(),source=s) for n,s in src.items()}
        return f or [],memo,f is None,sum(v==(cache or {}).get(n) for n,v in memo.items())
    except (Wide,ValueError,TypeError,SyntaxError,OSError,AttributeError):return [],{},True,0

