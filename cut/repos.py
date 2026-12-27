"""Retrieve source history only. No checkout or project installation."""
from pathlib import Path
import os,sys,csv,subprocess as sp,concurrent.futures as cf
D=Path(__file__).resolve().parent
def fetch(r):
    n=r.split('/')[-1]
    try:
        repo=root/n
        if pins and not pins[r]:return r,n,'','absent'
        ref=pins.get(r)
        opts=dict(env=dict(os.environ,GIT_TERMINAL_PROMPT='0'),timeout=210,capture_output=True,check=True)
        if not (repo/'HEAD').is_file():
            sp.run(['git','init','--bare',str(repo)],**opts)
        if not (repo/'shallow').exists() or ref:
            sp.run(['git','-C',str(repo),'fetch','--depth','1000','--no-tags','https://github.com/'+r+'.git',ref or 'HEAD'],**opts)
            sp.run(['git','-C',str(repo),'update-ref','refs/heads/panel','FETCH_HEAD'],**opts)
            sp.run(['git','-C',str(repo),'symbolic-ref','HEAD','refs/heads/panel'],**opts)
        v=sp.check_output(['git','-C',str(repo),'rev-parse','HEAD']).strip().decode()
        if ref:assert v==ref
        print(n,v[:8],flush=True);return r,n,v,'ok'
    except Exception as e:
        print(n,str(getattr(e,'stderr',e))[:130],flush=True);return r,n,'',type(e).__name__
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve();root.mkdir(exist_ok=True)
    f=D/'repos.csv';pins={r['repo']:r['rev'] for r in csv.DictReader(f.open())} if f.exists() else {}
    with cf.ThreadPoolExecutor(5) as e:rows=list(e.map(fetch,(D/'projects.txt').read_text().split()))
    with (root/'refetched.csv' if pins else f).open('w',newline='') as t:
        w=csv.writer(t);w.writerow(['repo','project','rev','status']);w.writerows(rows)

