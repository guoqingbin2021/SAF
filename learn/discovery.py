"""Wheel inventory only. No module imports from downloaded distributions."""
import os,ast,sys,io,csv,zipfile,hashlib,urllib.request,json,warnings,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parent;E=D.parent
warnings.filterwarnings('ignore')
def clean(t):return re.sub('[-_.]+','-',t.lower())
def records(p):return list(csv.DictReader(p.open(encoding='utf8')))
def screen(src):
    z=ast.parse(src);classes=methods=0;ans=[]
    for c in ast.walk(z):
        if not isinstance(c,ast.ClassDef):continue
        classes+=1;fs=[f for f in c.body if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef))]
        methods+=len(fs)
        names={f.name:f for f in fs}
        if '__setitem__' not in names:continue
        setter=names['__setitem__']
        ans.append([c.name, setter.lineno,int('__getitem__' in names),int(any(isinstance(n,ast.Subscript) and isinstance(n.ctx,ast.Store) and isinstance(n.value,ast.Attribute) for n in ast.walk(setter)))])
    return classes,methods,ans
def fetch(job):
    name,version,expect=job
    try:
        url='https://pypi.org/pypi/'+name+('/'+version if version else '')+'/json'
        j=json.load(urllib.request.urlopen(url,timeout=12))
        candidates=[x for x in j['urls'] if x['filename'].endswith('none-any.whl') and x['size']<5000000 and not x['yanked']]
        if not candidates:raise ValueError('no wheel')
        meta=candidates[0];digest=meta['digests']['sha256']
        if expect and digest!=expect:raise ValueError('wrong digest')
        p=L/meta['filename']
        if not p.is_file():p.write_bytes(urllib.request.urlopen(meta['url'],timeout=20).read())
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('digest')
        z=zipfile.ZipFile(io.BytesIO(raw))
        c=m=t=bad=0;rows=[]
        for f in z.namelist():
            if not f.endswith('.py') or any(v in ('tests','test','docs','examples','_vendor','vendor','benchmarks') for v in f.split('/')) or f.split('/')[-1].startswith('test_'):continue
            t+=1
            try:x,y,zz=screen(z.read(f))
            except Exception:bad+=1;continue
            c+=x;m+=y
            for a in zz:rows.append([name,f,*a])
        return [name,'ok',j['info']['version'],p.name,digest,meta['url'],t,bad,c,m,len(rows)],rows
    except Exception as ex:return [name,type(ex).__name__,'','','','',0,0,0,0,0],[]
if __name__=='__main__':
    L=Path(sys.argv[1]);L.mkdir(exist_ok=True,parents=True)
    skip={clean(r['project']) for q in ['guard','adapt'] for r in records(E/q/'projects.csv')}|{clean(n) for n in (D/'repositories.txt').read_text().splitlines()}|{'river','cachetools'}
    jobs=[(n,'','') for n in sorted({clean(v) for v in (D/'targets.txt').read_text().split()}-skip)]
    if '--locked' in sys.argv:jobs=[(r['project'],r['version'],r['hash']) for r in records(D/'wheels.csv') if r['status']=='ok']
    with ThreadPoolExecutor(8) as t:db=list(t.map(fetch,jobs))
    for n,head,rows in [('wheels','project status version wheel hash url files bad classes methods setters',[a for a,b in db]),('setters','project path cls line get store',[v for a,b in db for v in b])]:
        with (L/(n+'.csv')).open('w',newline='',encoding='utf8') as f:
            w=csv.writer(f);w.writerow(head.split());w.writerows(rows)
        print(n,len(rows))
