"""Automatic syntax screen over archived candidate pairs, followed by primitive fixture replay."""
from pathlib import Path
import json,ast,sys,csv,hashlib,random,copy
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'learn'))
import edits as e
base=dict(len=len,str=str,bool=bool,int=int,float=float,tuple=tuple,list=list,min=min,max=max,abs=abs)
def prepare(x,j):
    parts=x['sources'][j]
    if x['fn'] in ('__init__','__new__','__del__','__setattr__','__getattr__','__getattribute__','__delattr__','__setstate__','__reduce__'):raise ValueError('life cycle')
    if len(parts)>6:raise ValueError('depth')
    funcs={};deps={};fields=set()
    for n,src in parts.items():
        t=ast.parse(src).body[0]
        if t.decorator_list and not (len(t.decorator_list)==1 and ast.unparse(t.decorator_list[0])=='property'):raise ValueError('decorator')
        t.decorator_list=[];t.returns=None
        if t.args.kwonlyargs or t.args.vararg or t.args.kwarg or t.args.posonlyargs:raise ValueError('signature')
        names={a.arg for a in t.args.args}
        for a in t.args.args:a.annotation=None
        t.args.defaults=[]
        if any(isinstance(v,ast.Name) and isinstance(v.ctx,ast.Store) and v.id in set(base)|{'self'} for v in ast.walk(t)):raise ValueError('overwrite')
        deps[n]=set()
        allow=(ast.FunctionDef,ast.arguments,ast.arg,ast.If,ast.IfExp,ast.Expr,ast.Return,ast.Assign,ast.AugAssign,ast.Delete,ast.Pass,ast.Name,ast.Attribute,ast.Subscript,ast.Slice,ast.Call,ast.Constant,ast.Load,ast.Store,ast.Del,ast.List,ast.Tuple,ast.Dict,ast.Set,ast.UnaryOp,ast.Not,ast.USub,ast.BinOp,ast.Add,ast.Sub,ast.BoolOp,ast.And,ast.Or,ast.Compare,ast.cmpop,ast.JoinedStr,ast.FormattedValue)
        for v in ast.walk(t):
            if not isinstance(v,allow) or isinstance(v,ast.FunctionDef) and v is not t:raise ValueError('syntax')
            if isinstance(v,ast.Name) and v.id.startswith('__'):raise ValueError('special')
            if isinstance(v,ast.Attribute):
                if type(v.value)!=ast.Name or v.value.id!='self' or v.attr.startswith('__'):raise ValueError('indirect')
                if v.attr in parts:deps[n].add(v.attr)
                else:fields.add(v.attr)
            if isinstance(v,ast.Call) and not (type(v.func)==ast.Name and v.func.id in base or type(v.func)==ast.Attribute and v.func.attr in parts):raise ValueError('call')
            if isinstance(v,ast.FormattedValue) and v.format_spec:raise ValueError('format')
            if isinstance(v,ast.Constant) and isinstance(v.value,str) and len(v.value)>2048:raise ValueError('size')
        env={'__builtins__':base}
        exec(compile(ast.Module(body=[t],type_ignores=[]),'<primitive>','exec'),env)
        funcs[n]=env[n]
    def walk(n,active):
        if n in active:raise ValueError('cycle')
        for y in deps[n]:walk(y,active|{n})
    walk(x['fn'],set())
    return type('Scoped',(),funcs),fields,len(funcs[x['fn']].__code__.co_varnames[:funcs[x['fn']].__code__.co_argcount])-1
def main(path,out):
    data=json.load(open(path));assert len(data)==1572
    seen={x['rev'] for x in csv.DictReader((D/'revisions.csv').open())}
    with (out/'census.csv').open('w',newline='') as f,(out/'isolated.csv').open('w',newline='') as g:
        w=csv.writer(f);v=csv.writer(g)
        w.writerow('id project rev cls fn indirect selected reason ok changes'.split())
        v.writerow('id seed same stale fresh'.split())
        for i,x in enumerate(data):
            ok=diff=0;reason='complete';n=x['fn']
            try:
                if x['rev'] in seen:raise ValueError('prior')
                a,old,k=prepare(x,0);b,new,m=prepare(x,1)
                if k!=m:raise ValueError('arity')
            except Exception as ex:reason=str(ex) if isinstance(ex,ValueError) else 'unsupported'
            else:
                for seed in range(14301,14321):
                    rng=random.Random(seed);z=rng.randrange(101,990)
                    def value(j):return [z+j,str(z+j),[z+j],{'a':z+j},(z+j,)][(seed-14301)%5]
                    raw={q:value(j) for j,q in enumerate(sorted(old|new))}
                    args=tuple(value(j+20) for j in range(k))
                    try:
                        truth=e.local(b,n,copy.deepcopy(raw),copy.deepcopy(args))[0]
                        original=e.local(a,n,copy.deepcopy(raw),copy.deepcopy(args))[0]
                    except Exception:reason='fixture';continue
                    def check(fields):
                        try:return 'ok' if e.projected(b,n,copy.deepcopy(raw),copy.deepcopy(args),fields)[0]==truth else 'wrong'
                        except Exception:return 'except'
                    stale=check(old);fresh=check(new)
                    v.writerow([i,seed,int(truth==original),stale,fresh])
                    ok+=1;diff+=truth!=original
            w.writerow([i,x['project'],x['rev'],x['cls'],n,x['indirect'],int(x['rev'] not in seen),reason,ok,diff])
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else D)

