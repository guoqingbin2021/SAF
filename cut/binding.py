"""Python class front-end for Index. Whitelist only native member slots as data.
Unknown descriptor protocols and instance dispatch hooks go to whole receiver."""
import inspect,types,textwrap,ast,hashlib
from core import Index,Wide,require
def collect(cls,entry):
    if any(n in vars(c) for n in ('__getattribute__','__getattr__','__setattr__','__delattr__') for c in cls.__mro__ if c is not object):raise Wide()
    out={};stack=[entry]
    while stack:
        n=stack.pop()
        if n in out:continue
        d=inspect.getattr_static(cls,n,None)
        if type(d) is types.MemberDescriptorType:continue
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
        graph=Index()
        if cache:
            past={n:v['source'] for n,v in cache.items() if 'source' in v}
            if past:graph.install(past,name)
        f=graph.install(src,name)
        memo={n:dict(sha=hashlib.sha256(s.encode()).hexdigest(),source=s) for n,s in src.items()}
        return f or [],memo,f is None,graph.hits
    except (Wide,ValueError,TypeError,SyntaxError,OSError,AttributeError):return [],{},True,0

