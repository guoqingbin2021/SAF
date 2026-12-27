"""Analysis of closed, total, ordered callers. No library-supplied cuts.
Compilation takes one ordinary Python function and an immutable block count."""
import inspect,ast,textwrap
class Reject(Exception):pass
def check(x):
    if not x:raise Reject()
def short(batches,rows,step,emit):
    step(batches[0])
    step(batches[1])
    emit(rows[batches[1][-1][0]]['count'])
    step(batches[2])
    emit(rows[batches[2][-1][0]]['count'])
    step(batches[3])
    emit(rows[batches[3][-1][0]]['count'])
    step(batches[4])
    step(batches[5])
    emit(rows[batches[5][-1][0]]['count'])
def periodic(batches,rows,step,emit):
    for i in range(len(batches)):
        step(batches[i])
        if (i+1)%8==0 or i+1==len(batches):
            emit(rows[batches[i][-1][0]]['count'])
def normalized(t):return ast.dump(t,include_attributes=False)
def tree(fn):
    f=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    check(type(f)==ast.FunctionDef and not f.decorator_list and not f.args.vararg and not f.args.kwarg)
    return f
def compile_reads(fn,n):
    """Interpret control depending only on known loop counters and lengths.
    The only observable expression is an actual subscript of a row counter.
    Return the producer block of each local observation. Unknown control rejects."""
    f=tree(fn)
    check([x.arg for x in f.args.args]==['batches','rows','step','emit'] and not (f.args.posonlyargs or f.args.kwonlyargs or f.args.defaults))
    pos=0;ends={}
    def val(x,i):
        if type(x)==ast.Constant and type(x.value)==int:return x.value
        if type(x)==ast.Name and x.id=='i' and i is not None:return i
        if isinstance(x,ast.Call) and ast.unparse(x)=='len(batches)':return n
        if type(x)==ast.BinOp:
            a,b=val(x.left,i),val(x.right,i)
            if type(x.op)==ast.Add:return a+b
            if type(x.op)==ast.Mod and b>0:return a%b
        if type(x)==ast.Compare and len(x.ops)==1 and type(x.ops[0])==ast.Eq:return val(x.left,i)==val(x.comparators[0],i)
        if type(x)==ast.BoolOp and type(x.op)==ast.Or:return any([val(y,i) for y in x.values])
        raise Reject()
    def visit(stmts,i=None):
        nonlocal pos
        for s in stmts:
            if type(s)==ast.For:
                check(i is None and ast.unparse(s.target)=='i' and not s.orelse and ast.unparse(s.iter)=='range(len(batches))')
                for j in range(n):visit(s.body,j)
            elif type(s)==ast.If:visit(s.body if val(s.test,i) else s.orelse,i)
            else:
                check(type(s)==ast.Expr and type(s.value)==ast.Call)
                call=s.value
                check(type(call.func)==ast.Name and not call.keywords and len(call.args)==1)
                a=call.args[0]
                if call.func.id=='step':
                    check(isinstance(a,ast.Subscript) and ast.unparse(a.value)=='batches' and val(a.slice,i)==pos and pos<n)
                    pos+=1
                else:
                    check(call.func.id=='emit' and pos and pos-1 not in ends)
                    try:idx=a.value.slice.value.value.slice
                    except AttributeError:raise Reject()
                    expected=ast.parse("rows[batches["+ast.unparse(idx)+"][-1][0]]['count']",mode='eval').body
                    check(normalized(a)==normalized(expected))
                    q=val(idx,i);check(0<=q<pos)
                    ends[pos-1]=q
    visit(f.body);check(pos==n)
    return tuple(ends.items())
def materialize(work,ends):
    at=dict(ends)
    return [(v,b,p,work[at[i]][1][-1][0] if i in at else None,h) for i,(v,b,p,_,h) in enumerate(work)]
def lower(fn,n):
    """Compile a trusted caller with result dependencies and ordinary Python
    branches. Only direct calls with certified literal indices may be grouped.
    The packet executor must commit before returning. Unknown calls stay local."""
    f=tree(fn)
    check([t.arg for t in f.args.args]==['step','batches','rows','emit'] and not (f.args.defaults or f.args.kwonlyargs or f.args.posonlyargs))
    protected={'step','rows','emit','batches','packet'}
    for x in ast.walk(f):
        if x is f:continue
        check(not isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda,ast.With,ast.TryStar,ast.Yield,ast.Global,ast.Nonlocal,ast.Import,ast.ImportFrom,ast.NamedExpr,ast.Delete,ast.Match,ast.comprehension,ast.For,ast.While)))
        if type(x)==ast.Name:
            check(x.id!='packet' and not (isinstance(x.ctx,ast.Store) and x.id in protected))
        if type(x)==ast.ExceptHandler:check(x.name not in protected)
    def rewrite(ss):
        out=[];pending=[]
        def flush():
            if not pending:return
            names=[v.targets[0] for v in pending]
            expr=ast.Call(ast.Name('packet',ast.Load()),[ast.Tuple([s.value.args[0] for s in pending],ast.Load())],[])
            out.append(ast.Assign([ast.Tuple(names,ast.Store())],expr));pending.clear()
        for s in ss:
            if type(s)==ast.Assign and len(s.targets)==1 and type(s.targets[0])==ast.Name and type(s.value)==ast.Call and ast.unparse(s.value.func)=='step' and len(s.value.args)==1 and not s.value.keywords:
                v=s.value.args[0]
                if type(v)==ast.Subscript and ast.unparse(v.value)=='batches' and type(v.slice)==ast.Constant and type(v.slice.value)==int and 0<=v.slice.value<n:
                    pending.append(s);continue
            flush()
            if type(s)==ast.If:s.body=rewrite(s.body);s.orelse=rewrite(s.orelse)
            # Exception regions stay sequential, as does the original step.
            out.append(s)
        flush();return out
    f.body=rewrite(f.body);f.args.args.append(ast.arg('packet'));f.returns=None
    for a in f.args.args:a.annotation=None
    env=dict(fn.__globals__)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[f],type_ignores=[])),'<closed driver>','exec'),env)
    return env[f.name]
