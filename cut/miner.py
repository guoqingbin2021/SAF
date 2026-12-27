"""Collect disjoint first-parent Python histories read-only. Paths come from git, never run sources."""
import ast,os,sys,json,subprocess,csv,warnings,re,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
D=Path(__file__).resolve().parent;E=D.parent
def read(p):return list(csv.DictReader(p.open(encoding='utf8')))
def tree(raw):
    t=ast.parse(raw);res={}
    for c in t.body:
        if type(c)!=ast.ClassDef:continue
        methods={};duplicates=set()
        for f in c.body:
            if not isinstance(f,ast.FunctionDef) or not f.args.args or f.args.args[0].arg!='self':continue
            if f.name in methods:duplicates.add(f.name)
            at={a.attr for a in ast.walk(f) if type(a)==ast.Attribute and isinstance(a.value,ast.Name) and a.value.id=='self'}
            methods[f.name]=(at,ast.unparse(f))
        if c.name in res:res[c.name]={}
        else:res[c.name]={k:v for k,v in methods.items() if k not in duplicates}
    return res
def expand(m,n,depth=0):
    fields=set();parts={n:m[n][1]}
    for x in sorted(m[n][0]):
        if x in m and depth<3 and x not in parts:
            b,p=expand(m,x,depth+1);fields.update(b);parts.update(p)
        else:fields.add(x)
    return sorted(fields),parts
def mine(name):
    warnings.filterwarnings('ignore')
    G=Path(os.environ['SAF_GIT'])/name
    skip=set()
    args=['git','log','--first-parent','--no-renames','--raw','--no-abbrev','--format=!%H %P','--','*.py']
    log=subprocess.check_output(args,cwd=G).decode(errors='replace')
    proc=subprocess.Popen(['git','cat-file','--batch'],cwd=G,stdin=-1,stdout=-1)
    def source(h):
        proc.stdin.write(h.encode()+b'\n');proc.stdin.flush()
        head=proc.stdout.readline()
        if b'missing' in head:raise ValueError()
        n=int(head.split()[-1]);b=proc.stdout.read(n);proc.stdout.read(1)
        if n>350000:raise ValueError()
        return tree(b),hashlib.sha256(b).hexdigest()
    n=0;out=[];index=[];matched=0
    import functools
    source=functools.lru_cache(64)(source)
    for item in re.split(r'(?m)^!',log)[1:]:
        ls=item.splitlines();comm=ls[0].split()
        if len(comm)<2 or comm[0] in skip:continue
        rev,parent=comm[:2]
        rows=[]
        for line in ls[1:]:
            if '\t' not in line:continue
            key,path=line.split('\t',1);a=key.split()
            if a[-1]!='M' or not path.endswith('.py') or re.search('(^|/)(_?tests?|_?vendor|examples?|benchmarks?|migrations?|docs?|testing|test_[^/]*)/',path) or path.split('/')[-1].startswith('test_'):continue
            rows.append((path,a[2],a[3]))
        if not rows:continue
        n+=1
        for path,x,y in sorted(rows)[:6]:
            try:(a,h),(b,k)=source(x),source(y)
            except Exception:
                index.append([name,parent,rev,path,x,y,'skip',0,0]);continue
            total=cand=0
            for cls in sorted(a.keys()&b.keys()):
                c=a[cls];d=b[cls]
                for fn in sorted(c.keys()&d.keys()):
                    total+=1
                    X,P=expand(c,fn);Y,Q=expand(d,fn)
                    if X==Y and P==Q:continue
                    cand+=1
                    out.append(dict(project=name,parent=parent,rev=rev,path=path,old=x,new=y,sha=[h,k],cls=cls,fn=fn,indirect=int(c[fn][1]==d[fn][1]),fields=[X,Y],sources=[P,Q]))
            index.append([name,parent,rev,path,x,y,'ok',total,cand])
        if n==600:break
    proc.stdin.close();proc.wait()
    print(name,n,len(out),flush=True)
    return index,out
if __name__=='__main__':
    names=[r['project'] for r in read(D/'repos.csv') if r['status']=='ok']
    with ProcessPoolExecutor(8) as p:res=list(p.map(mine,names))
    with (D/'files.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow('project parent rev path old new status matched changed'.split())
        for a,b in res:w.writerows(a)
    items=[v for a,b in res for v in b]
    Path(sys.argv[1]).write_text(json.dumps(items),'utf8')
    print('changes',len(items))
