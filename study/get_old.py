"""Fetch published Python source members for an offline syntax comparison. Never import old releases."""
from pathlib import Path
import json,urllib.request,hashlib,zipfile,io,csv,sys,concurrent.futures
D=Path(__file__).resolve().parent
OUT=Path(sys.argv[1]) if len(sys.argv)>1 else D.parent.parent/'old_wheels'
OUT.mkdir(exist_ok=True,parents=True)
targets={'sklearn':('scikit-learn','1.3.2'),'skimage':('scikit-image','0.22.0'),'scipy':('scipy','1.12.0'),'statsmodels':('statsmodels','0.14.1'),'networkx':('networkx','3.3'),'nltk':('nltk','3.8'),'matplotlib':('matplotlib','3.8.0'),'numpy':('numpy','1.26.0'),'pandas':('pandas','2.1.4'),'xarray':('xarray','2023.5.0'),'astropy':('astropy','6.0.1'),'gensim':('gensim','4.3.1'),'dask':('dask','2024.4.2')}
def get(pkg):
    name,ver=targets[pkg]
    meta='https://pypi.org/pypi/'+name+'/'+ver+'/json'
    for i in range(3):
        try:
            payload=json.load(urllib.request.urlopen(meta,timeout=30))
            files=[v for v in payload['urls'] if v['filename'].endswith(('-any.whl','-win_amd64.whl'))]
            v=sorted(files,key=lambda a:('cp312-' not in a['filename'],'cp311-' not in a['filename'],a['filename']))[0]
            out=OUT/v['filename']
            buf=out.read_bytes() if out.exists() else urllib.request.urlopen(v['url'],timeout=90).read()
            assert hashlib.sha256(buf).hexdigest()==v['digests']['sha256']
            with zipfile.ZipFile(io.BytesIO(buf)) as z:assert z.testzip() is None
            out.write_bytes(buf)
            print(pkg,ver,out.name,flush=True)
            return [pkg,name,ver,out.name,meta,v['url'],v['digests']['sha256']]
        except Exception as e:print(pkg,repr(e),flush=True)
    raise RuntimeError(pkg)
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(5) as p:rows=list(p.map(get,targets))
    with (D/'releases.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow('project package version wheel metadata url sha256'.split());w.writerows(rows)

