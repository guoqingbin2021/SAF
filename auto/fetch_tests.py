"""Read the test modules of pinned PyPI releases. Do not execute setup scripts."""
import requests,tarfile,io,hashlib,json,zipfile,sys
from pathlib import Path,PurePosixPath
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parent
base=Path(sys.argv[1]).resolve()
groups={'cachetools':'5.3.3','cacheout':'0.16.0','sortedcollections':'2.1.0','intervaltree':'3.1.0','more-itertools':'10.1.0'}
def one(arg):
    n,v=arg
    j=requests.get('https://pypi.org/pypi/'+n+'/'+v+'/json',timeout=20).json()
    u=next(t for t in j['urls'] if t['packagetype']=='sdist')
    b=requests.get(u['url'],timeout=60);b.raise_for_status()
    assert hashlib.sha256(b.content).hexdigest()==u['digests']['sha256']
    t=base/n;t.mkdir(exist_ok=True,parents=True)
    with tarfile.open(fileobj=io.BytesIO(b.content)) as f:
        for m in f:
            path=PurePosixPath(m.name)
            if not m.isfile() or path.suffix!='.py' or '..' in path.parts or not all(p.replace('-','').replace('_','').replace('.','').isalnum() for p in path.parts):continue
            if not ('tests' in path.parts or 'test' in path.parts or path.name.startswith('test')):continue
            fp=(t/Path(*path.parts[1:])).resolve();assert fp.is_relative_to(t)
            fp.parent.mkdir(exist_ok=True,parents=True);fp.write_bytes(f.extractfile(m).read())
    print(n,[p.name for p in t.rglob('test*.py')][:28],flush=True)
    return [n,v,u['url'],u['digests']['sha256']]
with ThreadPoolExecutor(4) as pool:rows=list(pool.map(one,groups.items()))
p=D/'sdists.json'
if p.exists():assert rows==json.loads(p.read_text())
else:p.write_text(json.dumps(rows,indent=1))

