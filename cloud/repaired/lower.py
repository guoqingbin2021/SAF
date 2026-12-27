"""Closed grammar for store summaries and output demand. Trusted primitive mappings."""
import inspect,ast,textwrap,functools,builtins
def add(s,k,d):
    v=s[k]
    s[k]=v+d
    return v
def sub(s,k,d):
    v=s[k]
    s[k]=v-d
    return v
def high(s,k,d):
    v=s[k]
    s[k]=max(v,d)
    return v
def low(s,k,d):
    v=s[k]
    s[k]=min(v,d)
    return v
def reordered(s,d,k):
    z=s[k]
    s[k]=z+d
    return z
def all_values(x):return x
def each_eighth(x):return x[::8]
def last(x):return x[-1]
def gone(x):return None
def reject1(s,k,d):
    v=s[k]
    s[d]=v+d
    return v
def reject2(s,k,d):
    v=s[k]
    s[k]=v*d
    return v
def reject3(s,k,d):
    v=s[k]
    s[k]=v+d
    return s[k]
def reject4(x):return x[x[0]]
def check(x):
    if not x:raise ValueError('outside grammar')
def parse(fn,n):
    t=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    check(type(t)==ast.FunctionDef and not t.decorator_list and len(t.args.args)==n and not t.args.kwarg and not t.args.kwonlyargs and not t.args.vararg and not t.args.posonlyargs and not t.args.defaults and not fn.__closure__)
    return t.body,[a.arg for a in t.args.args]
def lower(fn):
    body,p=parse(fn,3);check(len(body)==3)
    a,b,c=body
    check(type(a)==ast.Assign and len(a.targets)==1 and type(a.targets[0])==ast.Name and type(a.value)==ast.Subscript)
    var=a.targets[0].id;key=ast.unparse(a.value.slice);check(var not in p and key in p[1:] and ast.unparse(a.value.value)==p[0])
    ix=p.index(key)-1;d=p[2-ix]
    check(type(b)==ast.Assign and type(c)==ast.Return and len(b.targets)==1 and ast.unparse(b.targets[0])==ast.unparse(a.value) and ast.unparse(c.value)==var)
    text=ast.unparse(b.value)
    for op,expr in enumerate([var+' + '+d,var+' - '+d,'max('+var+', '+d+')','min('+var+', '+d+')']):
        if expr!=text:continue
        if op>1:
            name=['max','min'][op-2]
            check(fn.__globals__.get(name,getattr(builtins,name)) is getattr(builtins,name))
        return op,ix
    raise ValueError('operator')
def demand(fn,b):
    body,p=parse(fn,1);check(len(body)==1 and type(body[0])==ast.Return)
    expr=body[0].value;seq=tuple(range(b))
    if type(expr)==ast.Name and expr.id==p[0]:return seq
    if type(expr)==ast.Constant and expr.value is None:return ()
    check(type(expr)==ast.Subscript and ast.unparse(expr.value)==p[0])
    x=expr.slice
    def literal(a):
        if a is None:return None
        v=ast.literal_eval(a);check(type(v) is int);return v
    if type(x)==ast.Slice:return seq[slice(literal(x.lower),literal(x.upper),literal(x.step))]
    try:return (seq[literal(x)],)
    except (IndexError,TypeError,OverflowError) as e:raise ValueError('invalid consumer index') from e
@functools.lru_cache(None)
def cached(fn,body,consumer,cb,width):
    return *lower(fn),demand(consumer,width)
def plan(fn,consumer,width):return cached(fn,fn.__code__,consumer,consumer.__code__,width)
def canonical(batch,ix):
    return batch if ix==0 else tuple((k,d) for d,k in batch)
def combine(op,b):
    buf={}
    if op<2:
        for k,d in b:buf[k]=buf.get(k,0)+d
    else:
        f=max if op==2 else min
        for k,d in b:buf[k]=f(buf[k],d) if k in buf else d
    return buf
def apply(op,v,d):
    if op==0:return v+d
    if op==1:return v-d
    if op==2:return max(v,d)
    return min(v,d)
def prefix(op,b,demanded):
    # Save the prefix at each demanded position. One old value per distinct
    # demanded key suffices. No need to replay other outputs at the client.
    keys={};offsets=[]
    if len(demanded)==1 and demanded[0]==len(b)-1:
        k=b[-1][0];keys[k]=0
        prev=None
        for j,d in b[:-1]:
            if j==k:prev=d if prev is None else (prev+d if op<2 else max(prev,d) if op==2 else min(prev,d))
        return (k,),[(0,prev)]
    wanted={b[i][0] for i in demanded};acc={};save={}
    for i,(k,d) in enumerate(b):
        if k not in wanted:continue
        save[i]=acc.get(k)
        acc[k]=d if k not in acc else acc[k]+d if op<2 else max(acc[k],d) if op==2 else min(acc[k],d)
    for i in demanded:
        k=b[i][0];offsets.append((keys.setdefault(k,len(keys)),save[i]))
    return tuple(keys),offsets
def expand(op,starts,offsets):
    return [starts[j] if off is None else apply(op,starts[j],off) for j,off in offsets]

