"""Independent history census. Only execute on reviewed mirrors in a disposable environment."""
from pathlib import Path
import json,sys,ast,csv,hashlib,random,copy,warnings
from concurrent.futures import ProcessPoolExecutor
from witness import safe,arg,attempt,search,run,Wide,Index
from mine import output,masks
D=Path(__file__).resolve().parent
def extract(inp):
    x,d=inp
    i=int(x['id']);k=d['fn'];a,b=d['sources'];old,new=x['old'].split(),x['new'].split()
    keys=sorted(set(old+new))
    row=dict(id=i,project=x['project'],rev=d['rev'],parent=d['parent'],path=d['path'],cls=d['cls'],fn=k,old=d['old'],new=d['new'],same=int(a[k]==b[k]),ctor=int(k in ('__init__','__new__')),status='restricted',distinct=0,trial='',modes='')
    results=[]
    try:
        # Require syntactic containment before compiling reduced definitions.
        for src in [a,b]:
            for n,s in src.items():
                if len(s)>18000:raise Wide()
                t=ast.parse(s)
                for v in ast.walk(t):
                    if isinstance(v,(ast.While,ast.For,ast.AsyncFor,ast.Import,ast.ImportFrom,ast.With,ast.Global,ast.Nonlocal,ast.Yield,ast.Pow,ast.LShift,ast.RShift,ast.Try,ast.TryStar,ast.GeneratorExp,ast.DictComp,ast.SetComp,ast.ListComp)):raise Wide()
                    if isinstance(v,ast.Attribute) and (v.attr.startswith('__') or v.attr in ('open','read','exec','unlink','remove','write','connect','system','send','start','run','exit','spawn','loads','sleep')):raise Wide()
                    if isinstance(v,ast.Name) and v.id.startswith('__'):raise Wide()
                    if isinstance(v,ast.Call) and isinstance(v.func,ast.Attribute) and v.func.attr==n:raise Wide()
                    if isinstance(v,ast.Constant) and type(v.value)==int and abs(v.value)>10000:raise Wide()
        pair=[safe(t,k,False) for t in (a,b)]
        pick=search(pair,keys,[old,new],False);row['status']='no_fixture'
        if pick is not None:
            fm,am=pick;row['modes']=str(fm)+'/'+str(am)
            seen=set()
            for seed in range(23201,23221):
                try:
                    vals=[arg(q,seed,fm) for q in range(len(keys))]
                    args=[arg(q+20,seed,am) for q in range(sum(map(len,pair[1][2])))]
                    signature=hashlib.sha256(repr((vals,args)).encode()).hexdigest()[:16];seen.add(signature)
                    r=attempt(pair,seed,fm,am,keys,[old,new])
                except Exception:r='predicate'
                results.append(dict(id=i,seed=seed,input=signature,result=r))
            rr=[r['result'] for r in results]
            row['distinct']=len(seen)
            row['status']='discordant' if 'error' in rr else ('incomplete' if 'predicate' in rr else 'ran' if 'match' in rr else 'witness')
            row['trial']=','.join(sorted(set(rr)))
    except Exception as e:row['trial']=type(e).__name__
    return row,results
def main(root,out):
    data=json.loads(Path(root).read_text('utf8'))
    picked=[(x,data[int(x['id'])]) for x in csv.DictReader((out/'mined.csv').open()) if x['partial']=='1']
    print(len(picked),'explicit changes',flush=True)
    with ProcessPoolExecutor(6) as executor:
        allrows=list(executor.map(extract,picked,chunksize=12))
    output(out/'fixtures.csv',[r for r,a in allrows])
    output(out/'history.csv',[z for _,a in allrows for z in a])
if __name__=='__main__':main(sys.argv[1],Path(sys.argv[2]) if len(sys.argv)>2 else D)
