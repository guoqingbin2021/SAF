"""Bounded stencil and field-origin recognition. Single writer and immutable inputs."""
import ast,inspect,textwrap
from observer import check,Reject,tree
def repair(a):
    for _ in range(32):
        a[6:15,8:17]=.25*(a[5:14,8:17]+a[7:16,8:17]+a[6:15,7:16]+a[6:15,9:18])
    return float(a[10,10])
def box(fn,shape):
    f=tree(fn)
    check(len(f.body)==2 and len(f.args.args)==1 and f.args.args[0].arg=='a')
    loop,ret=f.body
    check(type(loop)==ast.For and ast.unparse(loop.target)=='_' and type(loop.iter)==ast.Call and ast.unparse(loop.iter.func)=='range' and not loop.iter.keywords and len(loop.iter.args)==1 and not loop.orelse)
    def const(n):
        check(type(n)==ast.Constant and type(n.value)==int and n.value>=0)
        return n.value
    check(1<=const(loop.iter.args[0])<=1024 and len(loop.body)==1)
    body=loop.body[0];check(type(body)==ast.Assign and len(body.targets)==1)
    def region(n):
        check(type(n)==ast.Subscript and ast.unparse(n.value)=='a' and type(n.slice)==ast.Tuple and len(n.slice.elts)==2)
        out=[]
        for v,b in zip(n.slice.elts,shape):
            if type(v)==ast.Slice:
                check(v.step is None);i,j=const(v.lower),const(v.upper)
            else:i=const(v);j=i+1
            check(i<j<=b);out.extend((i,j))
        return tuple(out)
    w=region(body.targets[0]);regions=[w]
    def read(n):
        if type(n)==ast.Constant and type(n.value) in (int,float):return
        if type(n)==ast.Subscript:
            r=region(n)
            check(r[1]-r[0]==w[1]-w[0] and r[3]-r[2]==w[3]-w[2]);regions.append(r);return
        check(type(n)==ast.BinOp and type(n.op) in (ast.Add,ast.Mult))
        read(n.left);read(n.right)
    read(body.value)
    check(type(ret)==ast.Return and type(ret.value)==ast.Call and ast.unparse(ret.value.func)=='float' and len(ret.value.args)==1 and not ret.value.keywords)
    regions.append(region(ret.value.args[0]))
    outer=tuple((min if i%2==0 else max)(r[i] for r in regions) for i in range(4))
    return outer,w
def rect(b):return (slice(*b[:2]),slice(*b[2:]))
def origins(source,inputs):
    """A closed assignment graph over exact primitive input tokens. Decline
    ambiguity and unknown effects. Ordered tuples are structural fingerprints."""
    res={};f=ast.parse(textwrap.dedent(source)).body
    def expr(x):
        if type(x)==ast.Name:
            if x.id in res:return res[x.id]
            check(x.id in inputs);return ('input',x.id,*inputs[x.id])
        if type(x)==ast.Constant and type(x.value) in (int,float,str,bool):return ('constant',type(x.value).__name__,repr(x.value))
        if type(x)==ast.BinOp and type(x.op) in (ast.Add,ast.Sub,ast.Mult):return (type(x.op).__name__,expr(x.left),expr(x.right))
        if type(x)==ast.Subscript and type(x.slice)==ast.Constant:return ('index',expr(x.value),expr(x.slice))
        raise Reject()
    for a in f:
        check(type(a)==ast.Assign and len(a.targets)==1 and type(a.targets[0])==ast.Name)
        k=a.targets[0].id;check(k not in res and k not in inputs)
        res[k]=expr(a.value)
    return res
def migrate(old,new,ins,outs,oldtypes,newtypes):
    try:
        a=origins(old,ins);b=origins(new,outs)
        check(a.keys()==oldtypes.keys() and b.keys()==newtypes.keys())
    except (Reject,SyntaxError):return {}
    match={}
    for k,v in a.items():
        hits=[n for n,q in b.items() if q==v and newtypes[n]==oldtypes[k]]
        if len(hits)==1 and list(a.values()).count(v)==1:match[k]=hits[0]
    return match

