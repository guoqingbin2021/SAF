"""Recollect held states on a trusted local machine. No serialized fixture is distributed."""
import run_tests as run,sys,os,subprocess,hashlib,json,tempfile,importlib.util,re
from pathlib import Path
import concurrent.futures as cf
D=run.D
def recollect(pkg):
    base=Path(importlib.util.find_spec(pkg).origin).parent
    paths=[]
    for v in run.inventory[pkg].split():
        if '{' in v:
            a,b,c=re.split('[{}]',v);paths.extend([base/(a+k+c) for k in b.split(',')])
        else:paths.append(base/v)
    paths=[p for p in paths if p.exists()]
    # Same temp working directory convention as the paired suite.
    t=D.parent.parent/('same_'+pkg);t.mkdir(exist_ok=True)
    dest=D.parent.parent/'local_only';dest.mkdir(exist_ok=True)
    env=dict(os.environ,PYTHONHASHSEED='6100',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',MPLCONFIGDIR=str(t),MPLBACKEND='Agg',JOBLIB_TEMP_FOLDER=str(t),PYTHONIOENCODING='utf-8')
    if pkg=='gensim' and os.environ.get('SAF_GS'):env['PYTHONPATH']=env['SAF_GS']+os.pathsep+env.get('PYTHONPATH','')
    cmd=[sys.executable,'-B',str(D/'capture.py'),pkg,json.dumps(list(map(str,paths))),str(dest)]
    p=subprocess.run(cmd,cwd=t,env=env,capture_output=True,timeout=600)
    print(pkg,p.returncode,(p.stdout+p.stderr)[-110:],flush=True)
if __name__=='__main__' and len(sys.argv)>1:
    import observer,pickle,csv
    pkg=sys.argv[1]
    src=D/'observer.py';dest=Path(sys.argv[3])
    def rows(path):
        with path.open(encoding='utf8') as f:return list(csv.DictReader(f))
    # Selection depends only on the calibration side, never held status.
    choose={(r['file'],r['method'],int(r['line'])):r['chosen'] for r in rows(D/'summary'/'method_detail.csv') if r['package']==pkg and r['chosen']!='-'}
    dev=set()
    for row in rows(D/'census'/(pkg+'_events.csv')):
        if int(row['item'],16)%3==0:dev.add((row['file'],row['method'],int(row['line']),row['pre']))
    seen=set();fp=(dest/(pkg+'.local')).open('wb')
    def emit(sig,item,pre,cls,desc,v,after):
        h=hashlib.sha256(pre).hexdigest()
        if sig not in choose or int(item,16)%3==0 or (*sig,h) in dev or (*sig,h) in seen:return
        fn,co,closure,slots=desc
        try:
            value=pickle.dumps((sig,item,h,cls,fn.__name__,sorted(co),sorted(closure),slots,pre,v,after,choose[sig]),5)
        except Exception:return
        seen.add((*sig,h));fp.write(value)
    code=src.read_text(encoding='utf8').replace("                logs.append([*sig,","                emit(sig,current[-1],pre,type(obj),desc,value,after)\n                logs.append([*sig,")
    exec(compile(code,str(src),'exec'),dict(__file__=str(src),__name__='__main__',emit=emit))
    fp.close();print('held captures',len(seen),flush=True)
elif __name__=='__main__':
    with cf.ThreadPoolExecutor(6) as pool:list(pool.map(recollect,['scipy','xarray','matplotlib','sklearn','numpy','gensim','astropy','skimage','dask','statsmodels','nltk','pandas']))

