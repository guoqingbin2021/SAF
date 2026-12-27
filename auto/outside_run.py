"""Paired control and observation in one stable cwd for copied and external tests."""
from pathlib import Path
import tempfile,subprocess,sys,os,json,importlib.util,shutil,concurrent.futures as cf
from run_tests import D,inventory
import re
sources=Path(sys.argv[1]).resolve()
def pair(arg):
    pkg,source=arg
    out=D/('outside' if source else 'census');out.mkdir(exist_ok=True)
    if source:
        p=sources/source
        paths=sorted(p.rglob('test*.py'))
        if not paths:print('missing',pkg);return
    else:
        base=Path(importlib.util.find_spec(pkg).origin).parent
        a,b,c=re.split('[{}]',inventory[pkg])
        paths=[base/(a+k+c) for k in b.split(',')]
    # A stable test filename is needed because the pytest node ID can include its directory.
    t=D.parent.parent/('same_'+pkg);t.mkdir(exist_ok=True)
    for control in [1,0]:
        env=dict(os.environ,PYTHONHASHSEED='6100',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',MPLBACKEND='Agg',PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',MPLCONFIGDIR=str(t))
        if source:env['PYTHONPATH']=str(p)+os.pathsep+env.get('PYTHONPATH','')
        if control:env['SAF_BASELINE']='1'
        else:env.pop('SAF_BASELINE',None)
        cmd=[sys.executable,'-B',str(D/('external_runner.py' if source else 'observer.py')),pkg,json.dumps(list(map(str,paths))),str(out)]
        run=subprocess.run(cmd,cwd=t,env=env,capture_output=True,timeout=450)
        msg=(run.stdout+run.stderr).decode('utf8','replace')
        (t/('log'+str(control)+'.txt')).write_text(msg,encoding='utf8')
        print(pkg,control,run.returncode,msg[-160:],flush=True)
with cf.ThreadPoolExecutor(4) as pool:list(pool.map(pair,[('cacheout','cacheout'),('sortedcollections','sortedcollections'),('intervaltree','intervaltree'),('more_itertools','more-itertools'),('cachetools','cachetools')]))


