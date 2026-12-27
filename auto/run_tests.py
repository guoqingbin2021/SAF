import concurrent.futures as cf,subprocess,sys,json,os,re,importlib.util,tempfile
from pathlib import Path
D=Path(__file__).resolve().parent
inventory=json.loads((D/'inventory.json').read_text())
def env_flag():return os.environ.get('SAF_BASELINE')
def run(n,paths,folder='suites',extra=None,identity=None):
    out=D/folder;out.mkdir(exist_ok=True)
    name=(identity or n)+('_control' if env_flag() else '')
    env=dict(os.environ,PYTHONHASHSEED='6100',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',MPLBACKEND='Agg',PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
    if n=='gensim' and os.environ.get('SAF_GS'):env['PYTHONPATH']=os.environ['SAF_GS']+os.pathsep+env.get('PYTHONPATH','')
    if extra:env.update(extra)
    with tempfile.TemporaryDirectory() as t:
        env.update(MPLCONFIGDIR=t,JOBLIB_TEMP_FOLDER=t)
        cmd=[sys.executable,'-B',str(D/'observer.py'),n,json.dumps(list(map(str,paths))),str(out)]
        try:
            p=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=t,timeout=480)
            msg=p.stdout.decode('utf8','replace');(D.parent.parent/(name+'_run.log')).write_text(msg,encoding='utf8')
            print(n,len(paths),p.returncode,msg[-190:],flush=True)
        except subprocess.TimeoutExpired:print('timeout',n,flush=True)
def installed(n):
    root=Path(importlib.util.find_spec(n).origin).parent
    paths=[]
    for v in inventory[n].split():
        if '{' in v:
            a,b,c=re.split('[{}]',v)
            paths.extend([root/(a+w+c) for w in b.split(',')])
        else:paths.append(root/v)
    missing=[p.name for p in paths if not p.exists()]
    print(n,'missing',missing,flush=True)
    run(n,[p for p in paths if p.exists()],folder=os.environ.get('SAF_FOLDER','suites'),extra={})
if __name__=='__main__':
    with cf.ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(installed,sys.argv[1:] or inventory))



