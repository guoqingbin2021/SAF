"""Restricted, call-independent return summaries. Never use this pass to drop caller reads."""
from pathlib import Path
import ast,sys,csv,json,typing,inspect,hashlib,random,collections
import pandas as pd
D=Path(__file__).resolve().parent
def extract(node):
    assert type(node) is ast.FunctionDef
    if node.decorator_list or node.args.vararg or node.args.kwarg:raise ValueError()
    params=[a.arg for a in node.args.posonlyargs+node.args.args+node.args.kwonlyargs]
    b=node.body
    if b and isinstance(b[0],ast.Expr) and isinstance(b[0].value,ast.Constant) and isinstance(b[0].value.value,str):b=b[1:]
    if len(b)!=1 or not isinstance(b[0],ast.Return):raise ValueError()
    def walk(e):
        if isinstance(e,ast.Name) and e.id in params:return ['arg',params.index(e.id)]
        if isinstance(e,ast.Constant) and type(e.value) in (int,bool,str,type(None)):return ['const',e.value]
        if isinstance(e,ast.Tuple):return ['tuple',list(map(walk,e.elts))]
        raise ValueError()
    return walk(b[0].value)
def apply(expr,args):
    k,v=expr
    if k=='const':return v
    if k=='arg':return args[v]
    return tuple(apply(e,args) for e in v)
def main(root,dest):
    pairs=pd.read_csv(D/'summary/paired.csv')
    audit=[];jobs={}
    for panel,files in [('third','releases'),('holdout','holdout')]:
        plans=json.loads((D/panel/'plans.json').read_text())
        entries={r[0]:r[2] for r in (s.split() for s in (D/(files+'.txt')).read_text().splitlines() if s.strip())}
        for row in pairs.query('panel==@panel and eligible==1').itertuples():
            proj=row.project;version=entries[proj];d=plans[proj][1][row.method]
            for k in d['external']:
                h=d['deps']['$'+k];outcome='unresolved';schema=''
                if (k,h) not in jobs:
                    mod,_,n=k.rpartition('.')
                    folder=root/(proj+'_'+version)
                    if mod=='typing':paths=[Path(typing.__file__)]
                    else:paths=list(folder.rglob(mod.split('.')[-1]+'.py'))
                    nodes=[u for p in paths for u in ast.parse(p.read_text('utf8')).body if isinstance(u,ast.FunctionDef) and u.name==n and hashlib.sha256(repr(ast.unparse(u)).encode()).hexdigest()==h]
                    if len(nodes)==1:
                        outcome='rejected'
                        try:
                            u=nodes[0];t=extract(u)
                            # Evaluate only checked return expressions with varied, shared mutable parameters.
                            expr=compile(ast.Expression(u.body[-1].value),'<verified expression>','eval')
                            params=[v.arg for v in u.args.posonlyargs+u.args.args+u.args.kwonlyargs]
                            for seed in range(17801,17821):
                                rng=random.Random(seed);a=[{rng.getrandbits(40)} for _ in params]
                                if seed%2 and a:a[-1]=a[0]
                                truth=eval(expr,{'__builtins__':{}},dict(zip(params,a)));got=apply(t,a)
                                assert got==truth
                                for arg in a:arg.add(-seed);assert got==truth
                            for s in ('x.attr=3\n return x','return x[0]','return fn(x)','return x.attr','x.pop()\n return x'):
                                try:extract(ast.parse('def changed(x):\n '+s).body[0])
                                except ValueError:pass
                                else:raise AssertionError()
                            outcome='return';schema=json.dumps(t)
                        except ValueError:pass
                    jobs[(k,h)]=(outcome,schema)
                audit.append([panel,proj,row.method,k,h,*jobs[k,h]])
    out=pd.DataFrame(audit,columns='panel project method helper fingerprint decision schema'.split())
    out.to_csv(dest,index=False);print(out.groupby(['panel','decision']).size(),out.drop_duplicates('fingerprint').groupby('decision').size())
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else D/'returns.csv')

