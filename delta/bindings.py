"""Optional snapshot compiler for stable, manually approved value methods.
This is an intentionally narrow extension for installed library examples."""
import ast,inspect,textwrap,collections,copy
class Decline(Exception):pass
def require(ok):
    if not ok:raise Decline('contract')
def mangle(name,c):
    return '_'+c.__name__.lstrip('_')+name if name.startswith('__') and not name.endswith('__') else name
def compile_plan(cls,name,version=5):
    if cls.__getattribute__ is not object.__getattribute__:raise Decline('lookup')
    entries=[];fields=set();used=set()
    def analyze(name,depth):
        if depth>3:raise Decline('depth')
        c=next(c for c in cls.__mro__ if name in vars(c))
        fn=vars(c)[name]
        if not inspect.isfunction(fn):raise Decline('native')
        t=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
        args=t.args.posonlyargs+t.args.args
        if len(args)!=2 or t.args.kwonlyargs or t.args.vararg or t.args.kwarg or t.decorator_list:raise Decline('signature')
        v=args[1].arg
        def key(e):
            if isinstance(e,ast.Name) and e.id==v:return 'arg'
            if version>=1 and isinstance(e,ast.Call) and isinstance(e.func,ast.Attribute) and not e.args and not e.keywords and e.func.attr=='lower' and isinstance(e.func.value,ast.Name) and e.func.value.id==v:
                used.add('lower');return 'lower'
            raise Decline('expression')
        def field(e):
            if not(isinstance(e,ast.Attribute) and isinstance(e.value,ast.Name) and e.value.id=='self'):raise Decline('path')
            a=mangle(e.attr,c)
            if a!=e.attr:
                if version<2:raise Decline('private')
                used.add('private')
            desc=inspect.getattr_static(cls,a,None)
            if version>=4 and isinstance(desc,property) and desc.fget:
                t=ast.parse(textwrap.dedent(inspect.getsource(desc.fget))).body[0]
                require(len(t.body)==1 and isinstance(t.body[0],ast.Return))
                nested=t.body[0].value;require(isinstance(nested,ast.Attribute) and isinstance(nested.value,ast.Name) and nested.value.id=='self')
                a=mangle(nested.attr,c);used.add('property');desc=inspect.getattr_static(cls,a,None)
            if hasattr(desc,'__get__'):raise Decline('descriptor')
            fields.add(a);return a
        def expr(e):
            if isinstance(e,ast.Constant):return
            if isinstance(e,ast.Compare) and len(e.ops)==1 and isinstance(e.ops[0],(ast.In,ast.NotIn)):
                entries.append((field(e.comparators[0]),key(e.left),'member'));return
            if isinstance(e,ast.Subscript):
                if version>=3 and isinstance(e.slice,ast.Constant) and type(e.slice.value)==int and isinstance(e.value,ast.Subscript):
                    used.add('nested');return expr(e.value)
                entries.append((field(e.value),key(e.slice),'read'));return
            if version>=4 and isinstance(e,ast.Call) and isinstance(e.func,ast.Attribute) and isinstance(e.func.value,ast.Name) and e.func.value.id=='self' and len(e.args)==1 and not e.keywords and key(e.args[0])=='arg':
                used.add('helper');return analyze(e.func.attr,depth+1)
            raise Decline('body')
        stmts=[x for x in t.body if not (isinstance(x,ast.Expr) and isinstance(x.value,ast.Constant) and isinstance(x.value.value,str))]
        if len(stmts)==1 and isinstance(stmts[0],ast.Return):return expr(stmts[0].value)
        if version>=5 and len(stmts)==1 and isinstance(stmts[0],ast.Try):
            a=stmts[0]
            require(len(a.body)==1 and isinstance(a.body[0],ast.Return) and len(a.handlers)==1 and not a.finalbody and not a.orelse)
            h=a.handlers[0];require(ast.unparse(h.type)=='KeyError' and len(h.body)==1)
            allowed=('return self.__missing__('+v+')','raise KeyError('+v+')','raise')
            require(ast.unparse(h.body[0]) in allowed)
            used.add('existing_only');return expr(a.body[0].value)
        raise Decline('control')
    analyze(name,0)
    require(entries)
    return tuple(entries),tuple(sorted(fields)),tuple(sorted(used))
def project(obj,plan,k,seen):
    require(type(k) in (str,int))
    items={}
    for a,op,mode in plan[0]:
        v=vars(obj)[a];u=k if op=='arg' else k.lower()
        if (a,u) in seen:continue
        if type(v) in (dict,collections.OrderedDict):
            target=items.setdefault(a,type(v)())
            if u in v:target[u]=v[u]
            elif mode=='read':raise Decline('missing')
        elif type(v) in (set,frozenset) and mode=='member':
            target=items.setdefault(a,set())
            if u in v:target.add(u)
        else:raise Decline('container')
        seen.add((a,u))
    return items

