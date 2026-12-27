"""Binder for an existing, exclusively owned trusted object and scalar input domain."""
import abc,ast,inspect,sys,textwrap,types
from pathlib import Path
D=Path(__file__).resolve().parent;E=D.parent
sys.path[:0]=[str(E/'adapt'),str(E/'epoch'),str(E/'flow')]
from observation import parse,stamp,require
from plans import setter
from packed import decode
def shape(f,write):
    args=f.args.posonlyargs+f.args.args
    require(type(f)==ast.FunctionDef and len(args)==(3 if write else 2) and not (f.decorator_list or f.args.defaults or f.args.vararg or f.args.kwarg or f.args.kwonlyargs))
    b=f.body[int(ast.get_docstring(f) is not None):]
    require(len(b)==1)
    if write:
        require(type(b[0])==ast.Assign and len(b[0].targets)==1 and ast.unparse(b[0].value)==args[2].arg)
        expr=b[0].targets[0]
    else:
        require(type(b[0])==ast.Return)
        expr=b[0].value
    require(type(expr)==ast.Subscript and type(expr.value)==ast.Attribute and type(expr.value.value)==ast.Name)
    require(expr.value.value.id==args[0].arg and ast.unparse(expr.slice)==args[1].arg)
    return expr.value.attr
def candidate(c):
    f=[a for a in c.body if isinstance(a,(ast.FunctionDef,ast.AsyncFunctionDef)) and a.name in ('__setitem__','__getitem__')]
    require(len(f)==2 and len(set(a.name for a in f))==2)
    field=shape(f[0],f[0].name=='__setitem__')
    require(field==shape(f[1],f[1].name=='__setitem__'))
    return field
def scalar(a):return type(a) in (int,str,bytes) or (type(a)==tuple and all(type(v) in (int,str,bytes) for v in a))
def inspect_table(o,field):
    cls=type(o)
    require(type(cls) in (type,abc.ABCMeta) and cls.__getattribute__ is object.__getattribute__)
    require(not any('__slots__' in vars(c) and vars(c)['__slots__'] for c in cls.__mro__))
    require(not any(field in vars(c) or '__del__' in vars(c) for c in cls.__mro__))
    require(type(inspect.getattr_static(cls,'__dict__'))==types.GetSetDescriptorType)
    state=vars(o)
    require(field in state and not any(k in state for k in ('__getitem__','__setitem__')))
    t=state[field];require(type(t) is dict)
    # Other attributes remain at the client. Both exact scalar opcodes use only this field.
    # Indirect aliases and outside observers remain excluded by the ownership contract.
    require(not any(v is t for k,v in state.items() if k!=field))
    require(all(scalar(k) and scalar(v) for k,v in t.items()))
    return t
def direct(cls):
    field=setter(cls)
    p=decode(cls.__getitem__,2)
    # Permit an initial hit branch only for checked existing keys on an ordinary dict.
    if len(p)>10:
        require(p[2].argval==field and not p[2].arg%2)
        require([(x.opname,x.arg) for x in p[:4]]==[('LOAD_FAST',1),('LOAD_FAST',0),('LOAD_ATTR',p[2].arg),('CONTAINS_OP',0)])
        require(p[4].opname=='POP_JUMP_IF_FALSE' and p[4].argval==p[10].offset)
        p=p[5:10]
    require(len(p)==5 and not p[1].arg%2 and p[1].argval==field)
    require([(v.opname,v.arg) for v in p]==[('LOAD_FAST',0),('LOAD_ATTR',p[1].arg),('LOAD_FAST',1),('BINARY_SUBSCR',0),('RETURN_VALUE',0)])
    return field
class Auto:
    def __init__(self):self.clear()
    def clear(self):
        self.key=self.field=self.token=self.d=None
    def __call__(self,o,cb,batch,start=False):
        try:
            c=type(o);require(type(c) in (type,abc.ABCMeta))
            key=c,stamp(inspect.getattr_static(c,'__setitem__')),stamp(inspect.getattr_static(c,'__getitem__'))
            if key!=self.key:
                self.clear();self.field=direct(c);self.key=key;start=True
            if start:tab=inspect_table(o,self.field)
            else:
                # One exclusive session. No external changes between batches.
                tab=vars(o)[self.field];require(type(tab) is dict)
            token=stamp(cb)
            if self.token!=token:self.d=parse(cb);self.token=token
            if self.d.target is not None:require(self.d.target in tab)
            for lk,k,v,reset in batch:
                require(scalar(lk) and scalar(k) and scalar(v) and lk in tab and k in tab)
                if reset is not None:require(scalar(reset[0]) and scalar(reset[1]) and reset[0] in tab)
            return self.field,self.d
        except Exception:
            self.clear();raise
def build(cls,data):
    # Only after a separately trusted class with a trivial constructor has been admitted.
    f=direct(cls)
    ctor=inspect.getattr_static(cls,'__init__')
    node=ast.parse(textwrap.dedent(inspect.getsource(ctor))).body[0]
    args=node.args.posonlyargs+node.args.args
    b=node.body[int(ast.get_docstring(node) is not None):]
    require(len(b)==1 and type(b[0]) in (ast.Assign,ast.AnnAssign) and not node.decorator_list and not (node.args.vararg or node.args.kwarg or node.args.kwonlyargs))
    target=b[0].targets[0] if type(b[0])==ast.Assign else b[0].target
    require(ast.unparse(target)==args[0].arg+'.'+f)
    value=ast.unparse(b[0].value)
    if len(args)==1 and value in ('{}','dict()'):o=cls()
    elif len(args)==2 and value in (args[1].arg,'dict('+args[1].arg+')'):o=cls({})
    else:raise ValueError('constructor')
    t=inspect_table(o,f);require(not t);t.update(data)
    return o
