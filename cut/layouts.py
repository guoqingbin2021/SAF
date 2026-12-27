"""A transferability check on unchanged-parameter, straight-line constructors.
A synthetic primitive binding is explicit. We do not infer real input epochs."""
import ast,csv,sys,json,copy,random
from pathlib import Path
import regions as R
from observer import check
import warnings
warnings.filterwarnings('ignore',category=SyntaxWarning)
def extract(s):
    t=ast.parse(s).body[0];check(type(t)==ast.FunctionDef and not t.decorator_list)
    args=t.args;check(not (args.kwarg or args.vararg or args.kwonlyargs or args.posonlyargs))
    names=[x.arg for x in args.args];check(names and names[0]=='self')
    lines=[]
    for x in t.body:
        if type(x)==ast.Expr and type(x.value)==ast.Constant and type(x.value.value)==str:continue
        check(type(x)==ast.Assign and len(x.targets)==1)
        target=x.targets[0];check(type(target)==ast.Attribute and ast.unparse(target.value)=='self' and not target.attr.startswith('__'))
        check(all(not isinstance(v,ast.Constant) or (type(v.value)==int and abs(v.value)<1000) or (type(v.value)==str and len(v.value)<100) or type(v.value)==bool for v in ast.walk(x.value)))
        check(not any(isinstance(v,ast.BinOp) for v in ast.walk(x.value)))
        lines.append('slot_'+target.attr+'='+ast.unparse(x.value))
    check(lines and len(set(names))==len(names))
    a='\n'.join(lines);R.origins(a,{k:('int',0) for k in names[1:]})
    return names[1:],a
def run(db,path):
    rows=[]
    for i,d in enumerate(db):
        if d['fn']!='__init__':continue
        out=dict(id=i,project=d['project'],rev=d['rev'],status='restricted',old=0,new=0,retained=0,renames=0,trials=0,ok=0)
        rows.append(out)
        try:
            (a,x),(b,y)=[extract(z['__init__']) for z in d['sources']]
            out['status']='signature'
            check(a==b and a and x!=y)
            out['status']='unsupported'
            inputs={k:('int',0) for k in a}
            for j in range(23601,23621):
                r=random.Random(j);args={k:r.randrange(1,10000000) for k in a}
                old={};new={}
                exec(x,dict(args),old);exec(y,dict(args),new)
                sig=lambda u:{k:type(v).__name__ for k,v in u.items()}
                links=R.migrate(x,y,inputs,inputs,sig(old),sig(new))
                assert all(old[k]==new[m] for k,m in links.items())
                out.update(old=len(old),new=len(new),retained=len(links),renames=sum(k!=m for k,m in links.items()))
                out['trials']+=1
            out.update(status='checked',ok=1)
        except AssertionError:raise
        except Exception:pass
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
if __name__=='__main__':
    run(json.loads(Path(sys.argv[1]).read_text('utf8')),(Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).resolve().parent)/'layouts.csv')
