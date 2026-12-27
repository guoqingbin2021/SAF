import ast,sys,csv,zipfile,hashlib,random,warnings
from pathlib import Path
from effects import infer
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'learn'))
import infer as old,edits
warnings.filterwarnings('ignore')
def top(t):
    if t.decorator_list or t.args.kwonlyargs or t.args.vararg or t.args.kwarg or t.args.posonlyargs:return False
    params=[x.arg for x in t.args.args]
    rows=t.body[int(ast.get_docstring(t)!=None):]
    if len(rows)!=1 or not 1<=len(params)<=3:return False
    v=rows[0];expr=None
    if isinstance(v,ast.Return):expr=v.value
    if type(v)==ast.Assign and len(v.targets)==1 and type(v.value)==ast.Name and v.value.id in params:expr=v.targets[0]
    if not isinstance(expr,ast.Subscript) or type(expr.value)!=ast.Name or expr.value.id not in params:return False
    if not (type(expr.slice)==ast.Name and expr.slice.id in params and expr.slice.id!=expr.value.id or type(expr.slice)==ast.Constant and type(expr.slice.value) in (str,int)):return False
    return expr
def main(L,O):
    with (O/'extra_cases.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('project file name kind line trials failures'.split())
        for r in csv.DictReader((D/'extra.csv').open()):
            if r['status']!='ok':continue
            p=L/r['wheel'];assert hashlib.sha256(p.read_bytes()).hexdigest()==r['hash']
            z=zipfile.ZipFile(p)
            for k in z.namelist():
                if not k.endswith('.py') or any(v in k.lower().split('/') for v in ['test','tests','examples','docs']) or Path(k).name.startswith('test_'):continue
                try:a=ast.parse(z.read(k))
                except Exception:continue
                for t in a.body:
                    if isinstance(t,ast.ClassDef) and any(getattr(h,'name',None)=='__setitem__' for h in t.body):
                        try:field=old.candidate(t)
                        except Exception:
                            w.writerow([r['project'],k,t.name,'reject',t.lineno,0,0]);continue
                        if field.startswith('__'):
                            w.writerow([r['project'],k,t.name,'special_storage',t.lineno,0,0]);continue
                        # Strict argument references only; no original bases, decorators, annotations or defaults.
                        src={h.name:ast.unparse(h) for h in t.body if getattr(h,'name',None) in ('__getitem__','__setitem__')}
                        if any(type(h)==ast.FunctionDef and h.name in src and (any(v.annotation for v in h.args.args) or h.returns) for h in t.body):
                            for n,v in src.items():
                                q=ast.parse(v).body[0];q.returns=None
                                for u in q.args.args:u.annotation=None
                                src[n]=ast.unparse(q)
                        funcs={}
                        for n,v in src.items():exec(compile(v,'<checked>','exec'),{'__builtins__':{}},funcs)
                        cls=type('Panel',(),funcs);bad=0
                        for seed in range(15001,15021):
                            x=random.Random(seed).randrange(99999);o=cls();vars(o)[field]={'k':x,'b':3}
                            o['k']=x+1;bad+=int((o['k'],o['b'])!=(x+1,3))
                        w.writerow([r['project'],k,t.name,'pair',t.lineno,20,bad])
                    elif type(t)==ast.FunctionDef and (expr:=top(t)):
                        names=[v.arg for v in t.args.args]
                        t.returns=None;t.args.defaults=[]
                        for v in t.args.args:v.annotation=None
                        env={};exec(compile(ast.Module(body=[t],type_ignores=[]),'<exact>','exec'),{'__builtins__':{}},env)
                        bad=0
                        for seed in range(15001,15021):
                            x=random.Random(seed).randrange(99999);args={v:x+j for j,v in enumerate(names)}
                            key=expr.slice.value if type(expr.slice)==ast.Constant else args[expr.slice.id]
                            d={key:x+20};args[expr.value.id]=d
                            out=env[t.name](*args.values())
                            bad+=int(out!=x+20 if type(expr.ctx)==ast.Load else d[key]!=args[t.body[-1].value.id])
                        w.writerow([r['project'],k,t.name,'helper',t.lineno,20,bad])
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else D)

