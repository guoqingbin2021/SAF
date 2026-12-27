"""Fetch the bounded public history only. No checkout, installations or imports."""
from pathlib import Path
import os,sys,subprocess as sp,concurrent.futures as cf,time,csv
D=Path(__file__).resolve().parent
G=Path(os.environ.get('SAF_GIT',D.parents[1]/'repos')).resolve()
def git(p,*a,timeout=180):
    cmd=['git','-c','credential.interactive=never','-c','core.longpaths=true','-c','http.lowSpeedLimit=300','-c','http.lowSpeedTime=35',*a]
    z=sp.run(cmd,cwd=p,env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GIT_LFS_SKIP_SMUDGE='1'),capture_output=True,timeout=timeout)
    if z.returncode:raise RuntimeError(z.stderr.decode(errors='replace')[-320:])
    return z.stdout
def projects():
    return [s.split() for s in (D/'projects.txt').read_text().splitlines() if s.strip()]
def directory(name):return G/name.split('/')[-1]
def one(spec):
    name,path,part=spec
    p=directory(name)
    expected=pins.get(name,'')
    for i in range(3):
        try:
            if not (p/'.git').exists():
                git(G,'clone','--depth=210','--single-branch','--no-tags','--no-checkout','--quiet','https://github.com/'+name+'.git',str(p),timeout=260)
            if expected:
                try:git(p,'cat-file','-e',expected)
                except RuntimeError:git(p,'fetch','--depth=210','--no-tags','origin',expected)
            h=git(p,'rev-parse',expected or 'HEAD').decode().strip()
            assert len(h)==40
            print('OK',name,h,flush=True)
            return name,path,part,h
        except Exception as e:
            print('Retry',name,str(e)[-180:],flush=True)
            time.sleep(2+i*2)
    return name,path,part,''
if __name__=='__main__':
    G.mkdir(exist_ok=True,parents=True)
    target=D/'heads.csv'
    pins={r['repo']:r['sha'] for r in csv.DictReader(target.open())} if target.exists() else {}
    with cf.ThreadPoolExecutor(6) as pool:rows=list(pool.map(one,projects()))
    with target.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['repo','path','part','sha']);w.writerows(rows)
    print('Collected',sum(bool(r[-1]) for r in rows))

