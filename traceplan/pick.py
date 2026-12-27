from pathlib import Path
import hashlib,io,json,csv,zipfile,sys,os,subprocess
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parent
def choose(a):
    spec=json.loads((D/'adapters.json').read_text())
    skip={r['rev'] for r in csv.DictReader((D/'revisions.csv').open())}
    return {str(i):{k:x[k] for k in ('cls','fn','project','rev','parent','path','fields','indirect','sha')} for i,x in enumerate(a) if x['fn'] in spec.get(x['project'],{}).get(x['cls'],[]) and x['rev'] not in skip}
def extract(args):
    x,j=args;p=x['project'];h=x[['parent','rev'][j]]
    root=Path(sys.argv[1])/(p+'_'+h[:12]);repo=Path(os.environ['SAF_GIT'])/p
    root.mkdir(exist_ok=True,parents=True)
    prefix=x['path'].split('/')[0];paths=[prefix]
    for name in ('tests','testing','test'):
        if not subprocess.run(['git','cat-file','-e',h+':'+name],cwd=repo,stderr=-3).returncode:paths.append(name)
    raw=subprocess.check_output(['git','-c','core.autocrlf=false','archive','--format=zip',h,*paths],cwd=repo)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for item in z.namelist():
            if item.endswith(('.py','.txt','.json','.toml','.html','.rst','.ini')) and (root/item).resolve().is_relative_to(root.resolve()):z.extract(item,root)
    print(p,h[:8],flush=True)
if __name__=='__main__':
    if len(sys.argv)>2:
        records=choose(json.load(open(sys.argv[2])))
        (D/'selected.json').write_text(json.dumps(records,indent=1))
    else:records=json.loads((D/'selected.json').read_text())
    jobs={(r['project'],r[k]):(r,j) for r in records.values() for j,k in enumerate(('parent','rev'))}
    print(len(records),len(jobs))
    with ThreadPoolExecutor(4) as t:list(t.map(extract,jobs.values()))
    for r in records.values():
        for j,k in enumerate(('parent','rev')):
            f=Path(sys.argv[1])/(r['project']+'_'+r[k][:12])/r['path']
            if hashlib.sha256(f.read_bytes()).hexdigest()!=r['sha'][j]:
                f.write_bytes(subprocess.check_output(['git','show',r[k]+':'+r['path']],cwd=Path(os.environ['SAF_GIT'])/r['project']))
            assert hashlib.sha256(f.read_bytes()).hexdigest()==r['sha'][j]


