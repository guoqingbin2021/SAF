"""Linear instruction-to-access translation for supported CPython 3.12 blocks.
The compiler accepts only ordinary trusted functions and immutable primitive inputs.
Control flow other than a single guarded preview is outside this fast path.
"""
import sys,dis,builtins,types
def check(v):
    if not v:raise ValueError('outside instruction grammar')
def code(fn,n):
    c=fn.__code__
    check(sys.version_info[:2]==(3,12) and c.co_argcount==n and not (c.co_kwonlyargcount or c.co_flags&172 or c.co_exceptiontable or c.co_cellvars or c.co_freevars or fn.__defaults__ or fn.__kwdefaults__))
    ops=list(dis.get_instructions(fn,show_caches=False,adaptive=False))
    check(ops[0].opname=='RESUME')
    return ops[1:]
def arg(i):return ('arg',i)
def const(x):return ('const',x)
def symbolic(fn,n):
    stack=[];env={i:arg(i) for i in range(n)}
    stores=[];guards=[];returns=[];take=stack.pop
    ops=code(fn,n)
    for i in ops:
        t=i.opname;a=i.arg
        if t=='LOAD_FAST':stack.append(env[a])
        elif t=='LOAD_CONST':
            check(i.argval is None or type(i.argval)==int)
            stack.append(const(i.argval))
        elif t=='STORE_FAST':
            check(a>=n and a not in env);env[a]=take()
        elif t=='LOAD_GLOBAL':
            name=i.argval
            check(a%2==1)
            if name in ('max','min','int'):
                check(fn.__globals__.get(name,fn.__builtins__.get(name)) is getattr(builtins,name))
            stack.append(('global',name))
        elif t=='LOAD_ATTR':
            check(not a%2);stack.append(('attr',take(),i.argval))
        elif t=='CALL':
            args=tuple(reversed([take() for _ in range(a)]));stack.append(('call',take(),args))
        elif t in ('COMPARE_OP','BINARY_OP','BINARY_SUBSCR'):
            r,b=take(),take();stack.append(('index' if t=='BINARY_SUBSCR' else i.argrepr,b,r))
        elif t=='STORE_SUBSCR':
            k,b,v=take(),take(),take();stores.append((b,k,v))
        elif t=='POP_JUMP_IF_FALSE':
            check(not stores and not guards and not returns and ops[-1].offset==i.argval)
            guards.append(take())
        elif t=='RETURN_VALUE':returns.append(take())
        elif t=='RETURN_CONST':returns.append(const(i.argval))
        else:raise ValueError(t)
    check(not stack)
    # Only pure recognized expressions may be stored into locals.
    return stores,guards,returns,env
def operation(fn):
    stores,guards,returns,env=symbolic(fn,3)
    check(len(stores)==len(returns)==1 and len(env)==4 and not guards)
    a,k,v=stores[0]
    check(a==arg(0) and k in (arg(1),arg(2)))
    old=('index',a,k);check(returns[0]==env[3]==old)
    d=arg(3-k[1])
    variants=[('+',old,d),('-',old,d),('call',('global','max'),(old,d)),('call',('global','min'),(old,d))]
    check(v in variants)
    return variants.index(v),k[1]-1
def demand(fn,b):
    ops=code(fn,1);q=tuple(range(b))
    if len(ops)==1 and ops[0].opname=='RETURN_CONST' and ops[0].argval is None:return ()
    check(ops[0].opname=='LOAD_FAST' and ops[0].arg==0 and ops[-1].opname=='RETURN_VALUE')
    ops=ops[1:-1]
    if not ops:return q
    bounds=[]
    while ops and ops[0].opname=='LOAD_CONST':
        v=ops.pop(0).argval
        check(type(v)==int or v is None);bounds.append(v)
    syms=[i.opname for i in ops]
    if syms==['BINARY_SUBSCR']:
        check(len(bounds)==1 and type(bounds[0])==int and -b<=bounds[0]<b)
        return (q[bounds[0]],)
    check((syms==['BINARY_SLICE'] and len(bounds)==2) or (syms==['BUILD_SLICE','BINARY_SUBSCR'] and ops[0].arg==len(bounds)==3))
    return q[slice(*bounds)]
def rows(obj):
    import numpy as np
    field=('attr',arg(0),'images')
    a=obj.images
    check(a.dtype==np.float32 and a.ndim==2 and a.flags.c_contiguous and a.strides[0]%4096==0)
    fn=type(obj).update;observer=type(obj).preview
    check(fn.__globals__['np'] is observer.__globals__['np'] is np)
    exp=code(fn,4)
    # The result reduction on a local row is trusted. Require all receiver uses
    # to be direct subscripts and the only write to have the same row as the read.
    uses=[j for j,i in enumerate(exp) if i.opname=='LOAD_FAST' and i.arg==0]
    check(len(uses)==2 and sum(x.opname=='STORE_SUBSCR' for x in exp)==1)
    for j,act in zip(uses,['BINARY_SUBSCR','STORE_SUBSCR']):
        f,k,access=exp[j+1:j+4]
        check(f.opname=='LOAD_ATTR' and f.argval=='images' and k.opname=='LOAD_FAST' and k.arg==1 and access.opname==act)
    check(all(x.opname in {'LOAD_FAST','LOAD_GLOBAL','LOAD_ATTR','BINARY_SUBSCR','CALL','STORE_FAST','STORE_SUBSCR','LOAD_CONST','COMPARE_OP','BUILD_SLICE','RETURN_VALUE'} for x in exp))
    check(all(x.arg>=4 for x in exp if x.opname=='STORE_FAST'))
    check(set(fn.__code__.co_names)=={'solve','images','int','np','count_nonzero'})
    check(fn.__globals__['solve'].__module__==fn.__module__)
    stores,guards,returns,e=symbolic(observer,4)
    check(not stores and len(guards)==1 and len(returns)==2 and returns[1]==const(None) and len(e)==4)
    pred=guards[0]
    check(pred[0]=='==' and pred[2]==const(0) and pred[1][0]=='%' and pred[1][2]==arg(3))
    shift=pred[1][1]
    if shift==arg(2):phase=0
    else:
        check(shift[0]=='+' and shift[1]==arg(2) and shift[2][0]=='const' and type(shift[2][1]) is int)
        phase=shift[2][1]
    index=('index',field,arg(1))
    cond=('>',index,const(127))
    count=('call',('attr',('global','np'),'count_nonzero'),(cond,))
    check(returns[0]==('call',('global','int'),(count,)))
    return phase

