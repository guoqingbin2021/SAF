"""Postmortem only. A trusted process allows scalar reads of Matplotlib rcParams.
This library-specific permission is not inferred. The method and its literal
setting dependencies are resolved from source. No implicit environment copy.
"""
from wire import *
from owner import bind
import ast,inspect,types,textwrap,tempfile,shutil,csv
def dependencies(cls,start,mpl):
    keys=set();seen=set();todo=[start]
    while todo:
        f=todo.pop()
        if f in seen:continue
        seen.add(f)
        if len(seen)>80:raise ValueError('closure')
        tree=ast.parse(textwrap.dedent(inspect.getsource(f)))
        for n in ast.walk(tree):
            if isinstance(n,ast.Subscript) and isinstance(n.value,ast.Attribute) and isinstance(n.value.value,ast.Name) and n.value.attr=='rcParams' and f.__globals__.get(n.value.value.id) is mpl:
                key=ast.literal_eval(n.slice)
                if type(key)!=str or not ob.atom(mpl.rcParams[key]):raise ValueError('non-scalar')
                keys.add(key)
        for name in f.__code__.co_names:
            v=inspect.getattr_static(cls,name,None)
            if type(v)==staticmethod:v=v.__func__
            if type(v)==types.FunctionType and v.__module__==f.__module__:todo.append(v)
    return {k:mpl.rcParams[k] for k in sorted(keys)}
def serve(s):
    import matplotlib as mpl
    while True:
        m,_=recv(s)
        if m is None:break
        cls,name,sig,q,args,slots,env=m
        with mpl.rc_context(env):
            v=ob.create(cls,q,slots);r=bind(cls,name,sig)(v,*args)
            send(s,(r,ob.state(v,slots)))
def run():
    import matplotlib as mpl
    with (D/'owner.csv').open() as f:
        targets={r['method'] for r in csv.DictReader(f) if r['package']=='matplotlib' and r['full']=='wrong'}
    assert len(targets)==1
    states={}
    def emit(sig,pre,cls,desc,value,after):
        if sig[1] not in targets:return
        fn,co,closure,slots=desc
        ctx=dependencies(cls,fn,mpl)
        h=hashlib.sha256(pre).hexdigest();states[h]=ctx
    src=D/'observer.py'
    b=Path(mpl.__file__).parent
    with tempfile.TemporaryDirectory(dir=D.parent.parent) as folder:
        cwd=Path.cwd()
        try:
            os.chdir(folder)
            code=src.read_text().replace("                logs.append([*sig,","                emit(sig,pre,type(obj),desc,value,after)\n                logs.append([*sig,")
            gl=dict(__file__=str(src),__name__='context_capture',emit=emit)
            exec(compile(code,str(src),'exec'),gl)
            path=Path(shutil.copy2(b/'tests/test_ticker.py',folder))
            gl['monitor']('matplotlib',b,[path],Path(folder))
        finally:os.chdir(cwd)
    with (T/'matplotlib.local').open('rb') as f,channel(serve,cores=(16,26)) as s,(D/'contexts.csv').open('w',newline='') as dst:
        w=csv.writer(dst);w.writerow('pre seed original keys context default_match context_match'.split())
        while True:
            try:sig,test,h,cls,name,co,closure,slots,pre,y,after,tag=pickle.load(f)
            except EOFError:break
            if sig[1] not in targets:continue
            ctx=states[h];d,args=pickle.loads(pre);q=project(d,args,tag,co,closure)
            for seed in range(6900,6921):
                if seed==6900:a=args;ref=y;post=after
                else:
                    rng=random.Random(str((h,seed)));a=(rng.uniform(-9.9,9.9)*10.**rng.randint(-8,8),)
                    o=ob.create(cls,d.copy(),slots)
                    with mpl.rc_context(ctx):ref=bind(cls,name,sig)(o,*a);post=ob.state(o,slots)
                out=[]
                for env in [{},ctx]:
                    send(s,(cls,name,sig,q,a,slots,env));(val,status),_=recv(s)
                    merged=d.copy();merged.update(status)
                    out.append(int(ob.same(val,ref) and ob.same(merged,post)))
                w.writerow([h,seed,int(seed==6900),','.join(ctx),json.dumps(ctx),*out])
if __name__=='__main__':run()

