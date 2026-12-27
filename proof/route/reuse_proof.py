"""Bind a direct self call by MRO and a zero-argument super call after its defining class.
Cache only syntax summaries, and rebind all edges at the next endpoint."""
import inspect,ast,textwrap,hashlib
def parse(src):
    tree=ast.parse(src).body[0];names=set();base=set();escape=False
    for x in ast.walk(tree):
        if isinstance(x,ast.Attribute):
            if isinstance(x.value,ast.Name) and x.value.id=='self':names.add(x.attr)
            if isinstance(x.value,ast.Call) and ast.unparse(x.value)=='super()':base.add(x.attr)
        if isinstance(x,ast.Call) and any(isinstance(a,ast.Name) and a.id=='self' for a in x.args):
            if ast.unparse(x.func) in ('list','tuple','iter','sorted'):names.update(['__iter__','__len__'])
            elif ast.unparse(x.func) not in ('type','isinstance','id'):escape=True
        if isinstance(x,(ast.comprehension,ast.For)) and ast.unparse(x.iter)=='self':names.add('__iter__')
        if isinstance(x,ast.Subscript) and ast.unparse(x.value)=='self':names.add('__getitem__')
        if isinstance(x,ast.Attribute) and x.attr=='__dict__':escape=True
    return dict(names=sorted(names),base=sorted(base),escape=escape)
def summarize(cls,name,cache=None):
    cache=cache or {};q=[(0,name)];out={};fields=set();wide=False;hits=0
    # Only reuse position-independent syntax. Every class edge is looked up again.
    # The cache is internal to this session and contains no bound dispatch objects.
    syntax={v['sha']:v for v in cache.values()}
    while q:
        i,n=q.pop()
        for k,c in enumerate(cls.__mro__[i:],i):
            if n in vars(c):break
        else:fields.add(n);continue
        desc=vars(c)[n]
        if isinstance(desc,property):desc=desc.fget
        if not inspect.isfunction(desc):fields.add(n);continue
        key=c.__module__+'.'+c.__qualname__+'.'+n
        if key in out:continue
        src=textwrap.dedent(inspect.getsource(desc))
        sha=hashlib.sha256(src.encode()).hexdigest()
        if sha in syntax:
            a=syntax[sha];hits+=1
        else:a=dict(sha=sha,**parse(src))
        out[key]=a
        q.extend((0,n) for n in a['names'])
        q.extend((k+1,n) for n in a['base'])
        wide|=a['escape']
    return sorted(fields),out,wide,hits

