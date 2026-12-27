"""Exploratory class-only constructor recognition on reviewed, stable Python class definitions."""
import abc,inspect,types,dis,textwrap,ast
from infer import require,direct,scalar
def admit(cls):
    require(type(cls) in (type,abc.ABCMeta))
    require(cls.__new__ is object.__new__ and cls.__setattr__ is object.__setattr__)
    require(cls.__getattribute__ is object.__getattribute__)
    f=direct(cls)
    require(not any(f in vars(t) or '__del__' in vars(t) or vars(t).get('__slots__') for t in cls.__mro__))
    fn=inspect.getattr_static(cls,'__init__')
    require(type(fn)==types.FunctionType and not fn.__closure__ and not fn.__code__.co_exceptiontable)
    sig=inspect.signature(fn,follow_wrapped=False)
    params=list(sig.parameters.values())
    require(all(t.kind==t.POSITIONAL_OR_KEYWORD for t in params))
    # Single direct store covers ordinary functions and generated record initializers.
    p=list(dis.get_instructions(fn))
    if len(params)==2 and [a.opname for a in p]==['RESUME','LOAD_FAST','LOAD_FAST','STORE_ATTR','RETURN_CONST']:
        require((p[1].arg,p[2].arg,p[3].argval,p[4].argval)==(1,0,f,None))
        return f,'one'
    # Pinned source only. Accept a null check plus an empty dictionary or a copy.
    require(len(params)==2 and params[1].default is None)
    n=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    require(not n.decorator_list and isinstance(n,ast.FunctionDef))
    a,b=(x.name for x in params)
    x=n.body[int(ast.get_docstring(n) is not None):]
    require(ast.unparse(x[0])[:len('if '+b+' is None:')]=='if '+b+' is None:')
    def assignment(node):
        if isinstance(node,ast.AnnAssign):return ast.unparse(node.target),ast.unparse(node.value)
        require(type(node)==ast.Assign and len(node.targets)==1)
        return ast.unparse(node.targets[0]),ast.unparse(node.value)
    require(len(x[0].body)==1 and not fn.__code__.co_freevars)
    target=a+'.'+f
    if len(x)==1:
        require(len(x[0].orelse)==1 and assignment(x[0].body[0])==(target,'{}') and assignment(x[0].orelse[0])==(target,b+'.copy()'))
    else:
        require(len(x)==2 and not x[0].orelse and assignment(x[0].body[0])==(b,'{}') and assignment(x[1])==(target,b))
    return f,'empty'
def make(cls,data):
    field,kind=admit(cls)
    require(type(data) is dict and all(scalar(k) and scalar(v) for k,v in data.items()))
    o=cls({}) if kind=='one' else cls()
    require(type(o) is cls and type(vars(o)[field]) is dict and not vars(o)[field])
    vars(o)[field].update(data)
    return o

