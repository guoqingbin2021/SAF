"""Restricted compositional effects. The enclosing fixture supplies normal value domains."""
from pathlib import Path
import ast,inspect,sys,textwrap,hashlib,json,csv,random,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'learn'))
import edits as e
class Decline(Exception):pass
def need(x):
    if not x:raise Decline()
def path(x,env):
    if type(x)==ast.Name:return env.get(x.id,x.id)
    if type(x)==ast.Attribute:return path(x.value,env)+'.'+x.attr
    if type(x)==ast.Subscript:return path(x.value,env)+'['+path(x.slice,env)+']'
    if type(x)==ast.Constant and type(x.value) in (int,str,bool,type(None)):return repr(x.value)
    raise Decline()
def direct(f):
    need(inspect.isfunction(f) and not f.__closure__)
    src=textwrap.dedent(inspect.getsource(f))
    t=ast.parse(src).body[0];need(type(t)==ast.FunctionDef and not t.decorator_list)
    return ast.unparse(t)
def detailed(source,objects,helpers=None,previous=None):
    """source contains the entry and its reachable in-class operations. Return field closure,
    exact parameter paths where available and per-definition fingerprints."""
    prior=previous or {};cache={};r=set();w=set();built=set();extra=set();hits=0
    known=helpers or {}
    def visit(n,s,subst,depth):
        nonlocal hits
        need(depth<5)
        sha=hashlib.sha256(s.encode()).hexdigest()
        if n in prior and prior[n][0]==sha:t=prior[n][1];hits+=1
        else:t=ast.parse(s).body[0]
        cache[n]=(sha,t)
        need(isinstance(t,ast.FunctionDef) and (not t.decorator_list or [ast.unparse(x) for x in t.decorator_list]==['property']))
        local=dict(subst)
        # Only single-definition local aliases with a dominating assignment.
        # Reject unresolved RHS on a later path, shadowed receiver or conditional
        # alias instead of constructing effects rooted at an unknown local.
        pars={a.arg for a in t.args.args+t.args.posonlyargs+t.args.kwonlyargs}
        for var in (t.args.vararg,t.args.kwarg):
            if var:need(not any(type(node)==ast.Name and node.id==var.arg for node in ast.walk(t)))
        # A local that is never a path root or a call argument cannot hide a
        # receiver mutation within the accepted ordinary-value subset.
        routed={a.id for node in ast.walk(t) if isinstance(node,(ast.Call,ast.Attribute,ast.Subscript)) for a in ast.walk(node) if isinstance(a,ast.Name)}
        routed.update(a.id for node in ast.walk(t) if isinstance(node,(ast.Assign,ast.AnnAssign)) and isinstance(node.value,(ast.Name,ast.Attribute,ast.Subscript)) for a in ast.walk(node.value) if type(a)==ast.Name)
        for node in ast.walk(t):
            if type(node)==ast.Name and type(node.ctx)==ast.Store:need(node.id not in pars|set(known)|{'self'})

        seen=set()
        for stmt in t.body:
            targets=[y.id for y in ast.walk(stmt) if type(y)==ast.Name and type(y.ctx)==ast.Store]
            if not set(targets)&routed:continue
            need(type(stmt) in (ast.Assign,ast.AnnAssign) and len(targets)==1)
            lhs=stmt.target if type(stmt)==ast.AnnAssign else stmt.targets[0]
            need(type(lhs)==ast.Name and (not hasattr(stmt,'targets') or len(stmt.targets)==1))
            k=lhs.id
            need(k not in pars|seen|set(known)|{'self'} and stmt.value is not None)
            need(not any(isinstance(z,ast.Name) and z.id==k and z.lineno<=stmt.lineno and z is not lhs for z in ast.walk(t)))
            seen.add(k)
            try:root=path(stmt.value,local)
            except Decline:root='?'
            local[k]=root
        for x in ast.walk(t):
            need(not isinstance(x,(ast.With,ast.Try,ast.TryStar,ast.Raise,ast.For,ast.While,ast.Import,ast.ImportFrom,ast.Yield,ast.YieldFrom,ast.Await,ast.Global,ast.Nonlocal,ast.Lambda,ast.comprehension,ast.NamedExpr,ast.Match,ast.ClassDef,ast.AsyncFunctionDef)))
            if x is not t:need(type(x)!=ast.FunctionDef)
            if type(x)==ast.Name and type(x.ctx)==ast.Del:raise Decline()
            if type(x) in (ast.Attribute,ast.Subscript):
                z=path(x,local);need(not z.startswith("?"))
                if z.startswith('self.') and z[5:] in source:continue
                if z.startswith('self.__class__'):continue
                need('.__' not in z)
                (r if type(x.ctx)==ast.Load else w).add(z)
            if type(x)==ast.AugAssign and type(x.target)!=ast.Name:
                for y in x.targets if hasattr(x,'targets') else [x.target]:r.add(path(y,local))
            if type(x)!=ast.Call:continue
            f=x.func
            if type(f)==ast.Name:
                need(f.id not in seen|pars)
                if f.id in known:
                    fn=known[f.id]
                    if fn in (str,int,bool):built.add(fn.__name__);continue
                    src=direct(fn);formal=tuple(inspect.signature(fn).parameters)
                    need(not x.keywords and len(formal)==len(x.args))
                    visit(f.id,src,dict(zip(formal,[path(y,local) for y in x.args])),depth+1);extra.add(f.id)
                    continue
                need(f.id in ('len','str','bool','int','type','isinstance','min','max','tuple','list','set'))
                need(not any(isinstance(y,ast.Name) and local.get(y.id,y.id)=='self' for y in x.args) or f.id=='type')
                built.add(f.id);continue
            need(type(f)==ast.Attribute)
            root=path(f.value,local)
            if root=='self' and f.attr in source:
                # Internal calls have a separately traversed body. Do not let the
                # receiver escape as an ordinary argument of such a call.
                need(not any(type(a)==ast.Name and local.get(a.id,a.id)=='self' for a in x.args+[y.value for y in x.keywords]))
                continue
            need(root.startswith('self.'))
            a=root.split('.')[1:]
            need(a[0] in objects)
            receiver=objects[a[0]]
            for name in a[1:]:
                need(name in vars(receiver));receiver=vars(receiver)[name]
            if (type(receiver),f.attr) in ((dict,'get'),(list,'append'),(dict,'items')):
                built.add(type(receiver).__name__+'.'+f.attr)
                if f.attr=='append':w.add(root)
                continue
            fn=inspect.getattr_static(type(receiver),f.attr)
            need(not x.keywords and f.attr not in vars(receiver))
            src=direct(fn);params=tuple(inspect.signature(fn).parameters)
            need(len(params)==len(x.args)+1)
            name=type(receiver).__qualname__+'.'+f.attr
            visit(name,src,dict(zip(params,[root]+[path(y,local) for y in x.args])),depth+1)
            extra.add(name)
    for name,s in source.items():visit(name,s,{},0)
    for z in r|w:
        need(not z.startswith('?') and not z.startswith('self['))
    fields={a.split('.')[1].split('[')[0] for a in r|w if a.startswith('self.')}
    return sorted(fields),sorted(r),sorted(w),sorted(extra),sorted(built),cache,hits
sys.path.insert(0,str(D.parent/'span'))
from core import Index
def infer(source,objects,helpers=None,previous=None):
    # Detailed key paths are optional. A field-only decision never authorizes key projection.
    ext={k:direct(v) for k,v in (helpers or {}).items() if v not in (int,str,bool)}
    need(not set(ext)&set(source))
    graph=Index()
    fields=graph.install({**source,**ext},next(iter(source)),ext)
    need(fields is not None)
    try:
        a=detailed(source,objects,helpers,previous)
        if set(fields)<=set(a[0]):return a
    except (Decline,ValueError,AttributeError,TypeError,KeyError):pass
    # No contract for nontrivial globals, external state or nested receiver types.
    need(not ext and not helpers)
    for body in source.values():
        for y in ast.walk(ast.parse(body)):
            if isinstance(y,ast.Call):
                need((type(y.func)==ast.Attribute and y.func.attr in source) or (type(y.func)==ast.Name and y.func.id in ('len','type','isinstance','bool','int','str')))
    paths=['self.'+k for k in fields]
    return fields,paths,paths,[],[],{},0
def replace_old(d,j):
    # Only names installed by the upstream fixture builder. No guesses for unavailable source.
    return {'_format_marker':str}
def main(path,out):
    docs=json.load(open(path));pins=json.load((D.parent/'learn/reviewed.json').open())
    with (out/'contracts.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('id seed status helper builtin read write fields ns repair_ns reuse'.split())
        for key,h in pins.items():
            i=int(key);d=docs[i];assert h==e.signature(d)
            a,b=[e.build(i,d,j) for j in range(2)]
            for seed in range(14601,14621):
                raw,args=e.fixture(i,seed,b);e.disjoint(raw,args)
                try:before=infer(d['sources'][0],raw,replace_old(d,0))[5]
                except Exception:before={}
                clear=[('fresh',None),('repair',before)];random.Random(seed).shuffle(clear)
                result={};times={}
                try:
                    for n,cache in clear:
                        start=time.perf_counter_ns()
                        result[n]=infer(d['sources'][1],raw,replace_old(d,1),cache)
                        times[n]=time.perf_counter_ns()-start
                except (Decline,AttributeError,TypeError,KeyError,ValueError):
                    w.writerow([i,seed,'refused']+['']*8);continue
                fields,r,wr,aux,builtin,_,hits=result['repair']
                assert result['repair'][:5]==result['fresh'][:5]
                truth=e.execute(b,i,d,seed)[0];val=e.execute(b,i,d,seed,fields)[0]
                w.writerow([i,seed,'ok' if val==truth else 'wrong',' '.join(aux),' '.join(builtin),' '.join(r),' '.join(wr),' '.join(fields),times['fresh'],times['repair'],hits])
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else D)


