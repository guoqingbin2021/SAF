from pathlib import Path
import ast,sys,csv,zipfile,importlib.util,hashlib,collections,json,warnings,os,concurrent.futures
from demand import demand,Stop
D=Path(__file__).resolve().parent
BASE=D.parent/'SAF/extended/v4/scope'
sys.path.insert(0,str(BASE))
import audit
def save(name,data):
    with (D/(name+'.csv')).open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
def read(p):
    with p.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
def sha(b):return hashlib.sha256(b).hexdigest()
def scan(pkg,rel,raw):
    tree=ast.parse(raw)
    for c in tree.body:
        if not isinstance(c,ast.ClassDef) or c.name.startswith('_'):continue
        fs=[f for f in c.body if isinstance(f,ast.FunctionDef)]
        counts=collections.Counter(f.name for f in fs)
        methods={f.name:f for f in fs if counts[f.name]==1 and not f.decorator_list}
        for f in fs:
            a=f.args.posonlyargs+f.args.args
            if (f.name.startswith('_') and f.name not in audit.SPECIAL) or len(a)<2 or a[0].arg!='self' or any('abstractmethod' in ast.unparse(t) for t in f.decorator_list):continue
            body=[s for s in f.body if not (isinstance(s,ast.Expr) and isinstance(s.value,ast.Constant) and isinstance(s.value.value,str))]
            fp=sha(ast.dump(ast.Module(body=body,type_ignores=[])).encode())
            try:
                if f.name not in methods:raise Stop('binding')
                out=demand(f,methods.get)
                status='emit'
            except Stop as err:status=str(err);out=[()]*4
            yield dict(project=pkg,path=rel,class_name=c.name,method=f.name,line=f.lineno,body=fp,status=status,fields='|'.join(out[0]),key='|'.join(out[1]),writes='|'.join(out[2]),helpers='|'.join(out[3]))
def run(t):
    wheel,fdir=t
    pkg=wheel['project']
    warnings.filterwarnings('ignore')
    base=Path(importlib.util.find_spec(pkg).origin).parent
    out=[];prev=[]
    for meta in read(BASE/'manifest.csv'):
        if meta['project']!=pkg:continue
        buf=(base/meta['path']).read_bytes()
        assert sha(buf)==meta['sha256'],meta
        out.extend(scan(pkg,meta['path'],buf))
    wh=Path(fdir)/wheel['wheel']
    assert sha(wh.read_bytes())==wheel['sha256']
    with zipfile.ZipFile(wh) as z:
        for member in sorted(z.namelist()):
            if not member.startswith(pkg+'/') or not member.endswith('.py'):continue
            rel=Path(member[len(pkg)+1:])
            if audit.SKIP.intersection(rel.parts) or rel.name.startswith(('test_','conftest')):continue
            try:prev.extend(scan(pkg,rel.as_posix(),z.read(member)))
            except (SyntaxError,UnicodeError):print('parse exclusion',member)
    print(pkg,len(out),len(prev),flush=True)
    return out,prev
def join(out,prev):
    archived={audit.uid(r):r for r in read(BASE/'definitions.csv')}
    assert set(map(audit.uid,out))==set(archived) and len(out)==10627
    def key(r):return audit.uid(r)[:-1]
    before=collections.defaultdict(list)
    for r in prev:before[key(r)].append(r)
    cnt=collections.Counter(map(key,out))
    for r in out:
        z=archived[audit.uid(r)]
        r['old']=int(audit.nroot(z))
        r['direct']=int(r['old'] and z['screen']=='direct')
        r['keyed']=int(bool(r['key']))
        r['union']=max(r['old'],r['keyed'])
        v=before.get(key(r),[])
        ok=len(v)==cnt[key(r)]==1
        r['paired']=int(ok)
        prior=v[0] if ok else {}
        r['prior']=prior.get('status','unmatched')
        r['changed']=int(ok and r['body']!=prior['body'])
        r['both']=int(ok and r['status']==r['prior']=='emit')
        r['added']='|'.join(sorted(set(r['fields'].split('|'))-set(prior['fields'].split('|')))) if r['both'] else ''
        r['removed']='|'.join(sorted(set(prior['fields'].split('|'))-set(r['fields'].split('|')))) if r['both'] else ''
        r['drift']=int(bool(r['added'] or r['removed']))
        r['invalidated']=int(ok and r['prior']=='emit' and r['status']!='emit')
    assert sum(r['old'] for r in out)==332 and sum(r['direct'] for r in out)==282
    return out
if __name__=='__main__':
    directory=sys.argv[1] if len(sys.argv)>1 else D.parent.parent/'old_wheels'
    with concurrent.futures.ProcessPoolExecutor(6) as pool:
        a=list(pool.map(run,[(r,directory) for r in read(D/'releases.csv')]))
    old=[r for _,l in a for r in l]
    save('past',old);save('scope',join([r for l,_ in a for r in l],old))

