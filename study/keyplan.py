"""Compile one-level dictionary demand without per-method key declarations.
The driver supplies audited read-only methods and plain dictionary data. The
compiler does not establish purity or validate native effects by itself."""
from demand import source,demand,field,Stop
import ast,inspect
def operand(n,args):
    if isinstance(n,ast.Name) and n.id in args:return args.index(n.id),False
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='lower' and not n.args and not n.keywords and isinstance(n.func.value,ast.Name) and n.func.value.id in args:
        return args.index(n.func.value.id),True
    raise Stop('key expression')
def read_plan(cls,name):
    if cls.__getattribute__ is not object.__getattribute__ or getattr(cls,'__getattr__',None):raise Stop('dynamic')
    f=source(inspect.getattr_static(cls,name))
    if f.args.vararg or f.args.kwarg:raise Stop('signature')
    args=[a.arg for a in (f.args.posonlyargs+f.args.args)[1:]]
    fields,_,updates,helpers=demand(f,lambda n:None)
    if updates or helpers:raise Stop('effects')
    nodes=[x for s in f.body for x in ast.walk(s)]
    par={v:n for n in nodes for v in ast.iter_child_nodes(n)}
    plan=set();whole=set()
    for n in nodes:
        if isinstance(n,(ast.Assign,ast.AugAssign,ast.NamedExpr,ast.Delete,ast.For,ast.While)):raise Stop('not a query')
        if isinstance(n,ast.Call) and not (isinstance(n.func,ast.Attribute) and n.func.attr in ('get','lower')):raise Stop('unknown call')
        if not field(n):continue
        if hasattr(inspect.getattr_static(cls,n.attr,None),'__get__'):raise Stop('descriptor')
        e=par[n]
        if isinstance(e,ast.Subscript) and e.value is n:key=e.slice
        elif isinstance(e,ast.Compare) and len(e.ops)==1 and isinstance(e.ops[0],(ast.In,ast.NotIn)) and e.comparators[0] is n:key=e.left
        elif isinstance(e,ast.Attribute) and e.attr=='get' and isinstance(par[e],ast.Call) and par[e].args:key=par[e].args[0]
        else:whole.add(n.attr);continue
        plan.add((n.attr,*operand(key,args)))
    if not plan or whole & {p[0] for p in plan}:raise Stop('mixed field')
    return tuple(sorted(plan)),tuple(sorted(whole)),fields
def patch(o,plan,args,seen,first):
    keys,whole,_=plan;initial={};entries=[]
    if first:
        for f in whole:
            v=vars(o)[f]
            if type(v) not in (int,float,bool,str):raise Stop('scalar')
            initial[f]=v
        for f,_,_ in keys:initial[f]={}
    for f,i,lower in keys:
        k=args[i]
        if type(k) not in (int,str):raise Stop('key')
        if lower:
            if type(k)!=str:raise Stop('not string')
            k=k.lower()
        if (f,k) in seen:continue
        d=vars(o)[f]
        if type(d)!=dict:raise Stop('plain dictionary required')
        if k in d:entries.append((f,k,d[k]))
        seen.add((f,k))
    return initial,entries

