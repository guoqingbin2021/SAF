"""Reproduce the distinct-commit extension using the pinned first-parent mirrors."""
from pathlib import Path
import sys,csv,os,json,re,hashlib,subprocess,ast,warnings
from concurrent.futures import ProcessPoolExecutor
D=Path(__file__).resolve().parent
E=D.parent
sys.path.insert(0,str(E/'learn'))
from miner import expand,read,tree
def collect(name):
    warnings.filterwarnings('ignore')
    skip={x['rev'] for x in read(E/'learn/files.csv')}
    hist=E/'delta/history'/(name+'.csv')
    if hist.exists():skip.update(x['rev'] for x in read(hist))
    skip.update(x['rev'] for x in read(E/'guard/transitions.csv'))
    root=Path(os.environ['SAF_GIT'])/name
    head=json.load((D/'heads.json').open())[name]
    log=subprocess.check_output(['git','log',head,'--first-parent','--no-renames','--raw','--no-abbrev','--format=!%H %P','--','*.py'],cwd=root).decode(errors='replace')
    p=subprocess.Popen(['git','cat-file','--batch'],cwd=root,stdin=-1,stdout=-1)
    def get(h):
        p.stdin.write(h.encode()+b'\n');p.stdin.flush()
        s=p.stdout.readline()
        if b'missing' in s:raise ValueError()
        n=int(s.split()[-1]);raw=p.stdout.read(n);p.stdout.read(1)
        if n>350000:raise ValueError()
        return tree(raw),hashlib.sha256(raw).hexdigest()
    n=0;files=[];results=[]
    for item in re.split(r'(?m)^!',log)[1:]:
        lines=item.splitlines();x=lines[0].split()
        if len(x)<2 or x[0] in skip:continue
        rev,parent=x[:2];rows=[]
        for line in lines[1:]:
            if '\t' not in line:continue
            info,path=line.split('\t',1);a=info.split()
            if a[-1]!='M' or not path.endswith('.py') or re.search('(^|/)(_?tests?|_?vendor|examples?|benchmarks?|migrations?|docs?|testing|test_[^/]*)/',path) or path.split('/')[-1].startswith('test_'):continue
            rows.append((path,a[2],a[3]))
        if not rows:continue
        n+=1
        for path,x,y in sorted(rows)[:6]:
            try:(a,h),(b,k)=get(x),get(y)
            except Exception:
                files.append([name,rev,path,x,y,'skip',0]);continue
            total=0
            for cls in sorted(a.keys()&b.keys()):
                c=a[cls];d=b[cls]
                for fn in sorted(c.keys()&d.keys()):
                    if c[fn][1]!=d[fn][1]:continue
                    total+=1
                    X,P=expand(c,fn);Y,Q=expand(d,fn)
                    if X==Y:continue
                    results.append(dict(project=name,parent=parent,rev=rev,path=path,old=x,new=y,sha=[h,k],cls=cls,fn=fn,indirect=1,fields=[X,Y],sources=[P,Q]))
            files.append([name,rev,path,x,y,'ok',total])
        if n==300:break
    p.stdin.close();p.wait()
    print(name,n,len(results),flush=True)
    return files,results
if __name__=='__main__':
    with ProcessPoolExecutor(6) as pool:r=list(pool.map(collect,(E/'learn/repositories.txt').read_text().splitlines()))
    out=Path(sys.argv[2])
    with (out/'files.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow('project rev path old new status eligible'.split())
        for a,b in r:w.writerows(a)
    Path(sys.argv[1]).write_text(json.dumps([x for a,b in r for x in b]))

