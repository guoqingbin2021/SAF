"""SAF source-level plans for same-class dependencies. They are review
descriptions. Execution additionally requires a checked concrete binding."""
import ast,hashlib,collections,sys,time
from time import perf_counter_ns as ns
def tag(x):return hashlib.sha256(x.encode()).hexdigest()
def dump(n):return ast.dump(n,include_attributes=False)
def parse(path,buf):
    # Fingerprints include body, signature, decorators, bases and class attributes.
    # Missing and ambiguous definitions are absent bindings.
    try:mod=ast.parse(buf)
    except (SyntaxError,ValueError,UnicodeError,RecursionError):return {},1,0
    classes=[c for c in mod.body if isinstance(c,ast.ClassDef)]
    n=collections.Counter(c.name for c in classes)
    out={};amb=0
    for c in classes:
        fs=[f for f in c.body if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef))]
        counts=collections.Counter(f.name for f in fs)
        prefix=(path,c.name)
        env=tag(str([dump(x) for x in c.bases+c.keywords+c.decorator_list+[b for b in c.body if b not in fs]]))
        for f in fs:
            args=f.args.posonlyargs+f.args.args
            if not args or args[0].arg!='self':continue
            if counts[f.name]!=1 or n[c.name]!=1:amb+=1;continue
            out[prefix+(f.name,)]=(tag(env+dump(f)),f)
    return out,0,amb
def field(x):
    return isinstance(x,ast.Attribute) and isinstance(x.value,ast.Name) and x.value.id=='self'
def root(x):
    while isinstance(x,(ast.Subscript,ast.Attribute)):
        if field(x):return x.attr
        x=x.value
    return ''
def fragment(f):
    if isinstance(f,ast.AsyncFunctionDef) or f.decorator_list:return ('binding',(),(),(),(),())
    nodes=[n for s in f.body for n in ast.walk(s)]
    parent={child:n for n in nodes for child in ast.iter_child_nodes(n)}
    fields=set();writes=set();deps=set();keys=set();features=set();marks=[]
    for n in nodes:
        p=parent.get(n)
        if isinstance(n,(ast.Global,ast.Nonlocal,ast.Yield,ast.YieldFrom,ast.Await,ast.FunctionDef,ast.Lambda,ast.AsyncFunctionDef,ast.ClassDef)):return ('scope',(),(),(),(),())
        if isinstance(n,ast.Name) and (n.id in ('exec','eval','super','vars','locals','globals') or n.id=='self' and not field(p)):return ('escape',(),(),(),(),())
        if field(n):
            if isinstance(p,ast.Call) and p.func is n:
                deps.add(n.attr);marks.append(('call',dump(p)));features.add('helper')
            else:
                fields.add(n.attr)
                if isinstance(n.ctx,(ast.Store,ast.Del)):writes.add(n.attr)
        if isinstance(n,ast.Subscript) and root(n):
            k=root(n);keys.add(k);marks.append(('index',dump(n)))
            if isinstance(n.ctx,(ast.Store,ast.Del)):writes.add(k)
            if not field(n.value):features.add('nested')
        if isinstance(n,ast.Compare):
            for op,t in zip(n.ops,n.comparators):
                if isinstance(op,(ast.In,ast.NotIn)) and root(t):keys.add(root(t));marks.append(('member',dump(n)))
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and root(n.func.value):
            name=n.func.attr;k=root(n.func.value)
            if name in ('get','pop','add','setdefault','remove','index','count','discard'):keys.add(k)
            if name in ('update','pop','setdefault','add','append','sort','insert','remove','discard','extend','clear'):writes.add(k)
            marks.append(('operation',dump(n)))
        if isinstance(n,(ast.If,ast.IfExp,ast.While,ast.For)):
            feat='loop' if isinstance(n,(ast.While,ast.For)) else 'branch'
            features.add(feat);marks.append((feat,dump(n.iter if isinstance(n,ast.For) else n.test)))
    # The signature is a change detector, not a proof of semantic equivalence.
    return ('ok',tuple(sorted(fields)),tuple(sorted(writes)),tuple(sorted(deps)),tuple(sorted(keys)),(tuple(sorted(features)),tag(str(marks))))
def resolve(k,fr,stack=()):
    if k in stack or len(stack)>=8:return ('cycle_depth',)
    if k not in fr:return ('unresolved',)
    s,fields,writes,calls,keys,extra=fr[k]
    if s!='ok':return (s,)
    fs=set(fields);ws=set(writes);ks=set(keys);parts=[extra]
    for dep in calls:
        r=resolve(k[:2]+(dep,),fr,stack+(k,))
        if r[0]!='emit':return r
        fs.update(r[1]);ws.update(r[2]);ks.update(r[3]);parts.append((dep,r[4]))
    if not fs:return ('empty',)
    return ('emit',tuple(sorted(fs)),tuple(sorted(ws)),tuple(sorted(ks)),tag(str(parts)))
def edges(fr):
    rev={}
    for k,x in fr.items():
        for n in x[3]:rev.setdefault(k[:2]+(n,),set()).add(k)
    return rev
def closure(starts,rev):
    v=set(starts);q=list(v)
    while q:
        for k in rev.get(q.pop(),()):
            if k not in v:v.add(k);q.append(k)
    return v
def cold(defs):
    fr={k:fragment(f) for k,(_,f) in defs.items()}
    return fr,edges(fr),{k:resolve(k,fr) for k in fr}
def update(mode,before,defs,changed,paths):
    if mode=='Full':
        fr,rev,plans=cold(defs)
        return (fr,rev,plans),len(fr),len(plans)
    old,graph,plans=before
    if mode=='File':
        todo={k for k in defs if k[0] in paths}|changed
    elif mode=='Dependency':todo=closure(changed,graph)
    else:todo=changed
    fr=old.copy();newgraph=graph.copy();out=plans.copy();delta=set()
    for k in sorted(todo):
        a=fr.get(k)
        b=fragment(defs[k][1]) if k in defs else None
        if b is None:
            fr.pop(k,None);out.pop(k,None)
        else:fr[k]=b
        if a==b:continue
        delta.add(k)
        for n in (() if a is None else a[3]):
            u=k[:2]+(n,);newgraph[u]=newgraph[u]-{k}
            if not newgraph[u]:del newgraph[u]
        for n in (() if b is None else b[3]):
            u=k[:2]+(n,);newgraph[u]=newgraph.get(u,set())|{k}
    if mode=='SAF':
        todo2=closure(delta,graph)|closure(delta,newgraph)
    else:todo2=todo
    for k in sorted(todo2):
        if k in fr:out[k]=resolve(k,fr)
    return (fr,newgraph,out),sum(k in defs for k in todo),sum(k in fr for k in todo2)
def storage(*args):
    seen=set()
    def size(v):
        if id(v) in seen:return 0
        seen.add(id(v));n=sys.getsizeof(v)
        if isinstance(v,dict):n+=sum(size(k)+size(a) for k,a in v.items())
        if isinstance(v,(tuple,list,set)):n+=sum(size(x) for x in v)
        return n
    return sum(size(x) for x in args)

