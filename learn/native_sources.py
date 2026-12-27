from pathlib import Path
import json,io,subprocess,zipfile
from concurrent.futures import ThreadPoolExecutor
import os,sys,csv
A={int(r['id']):r for r in csv.DictReader((Path(__file__).resolve().parent/'revisions.csv').open(encoding='utf8'))}
def get(job):
 i,j=job
 a=A[i];rev=a[('parent','rev')[j]]
 root=Path(sys.argv[1])/(str(i)+'_'+str(j));root.mkdir(exist_ok=True,parents=True)
 repo=Path(os.environ['SAF_GIT'])/a['project']
 paths={'click':['src/click','tests/test_exceptions.py','tests/test_termui.py'],'packaging':['src/packaging','tests/test_markers.py'],'werkzeug':['src/werkzeug','tests/test_routing.py'],'tornado':['tornado'],'starlette':['starlette','tests/test_formparsers.py']}[a['project']]
 paths=[p for p in paths if not subprocess.run(['git','cat-file','-e',rev+':'+p],cwd=repo,stderr=-3).returncode]
 z=zipfile.ZipFile(io.BytesIO(subprocess.check_output(['git','archive','--format=zip',rev,*paths],cwd=repo)))
 for n in z.namelist():
    if n.endswith(('.py','.txt','.json')) and (root/n).resolve().is_relative_to(root.resolve()):z.extract(n,root)
 print(i,j,a['project'],paths)
with ThreadPoolExecutor(4) as pool:list(pool.map(get,[(i,j) for i in (160,164,503,1247,1261,1287,1506,1508) for j in range(2)]))
