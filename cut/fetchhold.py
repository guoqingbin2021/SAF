"""Fetch pinned upstream source packages. Do not install them."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys,urllib.request,json,hashlib,tarfile,zipfile,io,csv,time
D=Path(__file__).resolve().parent
table=[line.split() for line in (D/'holdout.txt').read_text().splitlines() if line.strip()]
def load(url):
    for i in range(3):
        try:return urllib.request.urlopen(url,timeout=35).read()
        except Exception:
            if i==2:raise
            time.sleep(2)
def fetch(t):
    p,v=t;dest=root/(p+'_'+v);dest.mkdir(exist_ok=True,parents=True)
    try:
        file=json.loads(load(f'https://pypi.org/pypi/{p}/{v}/json'))
        rec=next(x for x in file['urls'] if x['packagetype']=='sdist')
        h=rec['digests']['sha256']
        assert rec['url'].startswith('https://files.pythonhosted.org/') and rec['size']<40000000
        if (p,v) in pins:assert h==pins[p,v]
        b=load(rec['url']);assert hashlib.sha256(b).hexdigest()==h
        if rec['filename'].endswith('zip'):
            z=zipfile.ZipFile(io.BytesIO(b));items=((k,z.read(k)) for k in z.namelist() if not k.endswith('/'))
        else:
            z=tarfile.open(fileobj=io.BytesIO(b));items=((i.name,z.extractfile(i).read()) for i in z if i.isfile() and i.size<4000000)
        for name,data in items:
            if '/' not in name:continue
            q=dest/name.split('/',1)[1]
            if q.resolve().is_relative_to(dest.resolve()) and len(str(q))<247 and ':' not in name:
                q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(data)
        print(p,v,len(b),flush=True);return [p,v,h,rec['url'],'ok']
    except Exception as e:print(p,v,type(e).__name__,str(e)[:80],flush=True);return [p,v,'','',type(e).__name__]
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve();out=D/'holdout.csv';pins={}
    if out.exists():pins={(r['project'],r['version']):r['sha'] for r in csv.DictReader(out.open()) if r['sha']}
    with ThreadPoolExecutor(7) as ex:rows=list(ex.map(fetch,[(r[0],v) for r in table for v in r[1:3]]))
    with (out if not pins else root/'refetched.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('project version sha url status'.split());w.writerows(rows)

