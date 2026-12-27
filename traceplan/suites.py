"""Run selected component tests. Replay only clonable plain states with no external handles."""
import os,sys,json,inspect,csv,subprocess,copy,re,hashlib,random
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from native import contents,token,jobs,D,hashval
from link import summarize
groups={'click':('tests/test_types.py tests/test_options.py tests/test_arguments.py','choice or metavar or default or consume_value or get_help'),
'packaging':('tests/test_specifiers.py','hash or equality or canonical or equal'),
'werkzeug':('tests/test_datastructures.py','headers'),
'tornado':('tornado/test/httputil_test.py::HTTPHeadersTest','not performance and not large'),
'pluggy':('testing/test_multicall.py','result or exception'),
'jinja':('tests/test_api.py','context or resolve'),
'url'+'lib3':('test/test_retry.py','parse_retry_after or get_retry_after'),
'rich':('tests/test_prompt.py','prompt_str')}
def plain(x,m):
    if type(x) in (float,int,str,bytes,bool,type(None)):return
    if type(x) not in (list,dict,tuple):raise ValueError()
    if type(x)!=tuple:
        if id(x) in m:raise ValueError()
        m.add(id(x))
    for v in (x.items() if type(x)==dict else x):plain(v,m)
def single(ids,path,j,folder):
    p=jobs[ids[0]]['project']
    if p=='urllib3':
        import types
        m=types.ModuleType('urllib3._version');m.__version__='0+source';sys.modules[m.__name__]=m
    import pytest
    targets={(jobs[i]['cls'],jobs[i]['fn']):i for i in ids}
    pending={};out=[];seen=set();probes={}
    def profile(frame,event,v):
        if event=='return' and frame in pending:
            row,record=pending.pop(frame)
            if record is None:return
            try:
                stage='direct'
                o,data,kwargs,c,d=record
                plain((v,contents(o)),set())
                truth=token((v,contents(o)))
                def trial(mask):
                    z=object.__new__(c)
                    for k,val in copy.deepcopy(data).items():
                        if mask is None or k in mask:object.__setattr__(z,k,val)
                    fn=frame.f_code.co_name
                    x=getattr(z,fn)
                    if not isinstance(inspect.getattr_static(c,fn),property):x=x(**copy.deepcopy(kwargs))
                    state=contents(z)
                    if mask is not None:
                        a=dict(data)
                        for k in list(a):
                            if k in mask and k not in state:del a[k]
                        for k,val in state.items():
                            if k in mask:a[k]=val
                        state=a
                    return token((x,state))
                if trial(None)!=truth:row[3]='context';return
                stage='projected'
                row[3]='full' if d[2] else 'match' if trial(d[0])==truth else 'different'
            except Exception as e:row[3]=stage+':'+type(e).__name__
        elif event=='call' and frame.f_code.co_name in names:
            o=frame.f_locals.get('self');c=type(o)
            i=targets.get((c.__name__,frame.f_code.co_name))
            if i is None or len(out)>=500 or Path(frame.f_code.co_filename).resolve()!=(Path.cwd()/jobs[i]['path']).resolve():return
            row=[i,j,'','opaque'];out.append(row)
            try:
                d=contents(o);kw=dict(frame.f_locals);kw.pop('self')
                plain((kw,d),set());key=hashval(token((kw,d)));row[2]=key
                if (i,key) in seen:row[3]='repeat';return
                seen.add((i,key))
                if i not in probes:probes[i]=summarize(c,jobs[i]['fn'])
                pending[frame]=(row,(o,copy.deepcopy(d),copy.deepcopy(kw),c,probes[i]))
            except Exception:pass
    names={x[1] for x in targets}
    class Calls:
        def pytest_runtest_call(self,item):sys.setprofile(profile)
        def pytest_runtest_teardown(self,item,nextitem):sys.setprofile(None)
    files,s=groups[p]
    args=[x for x in files.split() if Path(x.split('::')[0]).exists()]
    if not args:raise ValueError('missing tests')
    code=pytest.main(['-q','--disable-warnings','--tb=short','-p','no:cacheprovider',* ([] if p=='click' else ['--noconftest']),*args]+(['-k',s] if s else []),plugins=[Calls()])
    sys.setprofile(None);Path(path).write_text(json.dumps(out));return code
def main(root,tmp,target):
    tmp.mkdir(exist_ok=True,parents=True)
    def launch(job):
        rev,j=job;ids=[i for i,r in jobs.items() if r['rev']==rev];r=jobs[ids[0]]
        folder=root/(r['project']+'_'+r[['parent','rev'][j]][:12])
        env=dict(os.environ,PYTHONHASHSEED='21',PYTHONUTF8='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONPATH=os.pathsep.join([str(folder/'src'),str(folder),os.environ.get('SAF_TEST_DEP',str(folder))]))
        q=tmp/(rev+str(j)+'.json')
        try:z=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'one',','.join(ids),str(j),str(q)],cwd=folder,capture_output=True,env=env,timeout=120)
        except subprocess.TimeoutExpired:return [r['project'],rev,j,124,0],[]
        msg=(z.stdout+z.stderr).decode('utf8',errors='replace');q.with_suffix('.log').write_text(msg,'utf8')
        m=re.findall(r'(\d+) passed',msg)
        return [r['project'],rev,j,z.returncode,int(m[-1]) if m else 0],json.loads(q.read_text()) if q.exists() else []
    with ThreadPoolExecutor(4) as t:results=list(t.map(launch,[(x,j) for x in sorted(set(r['rev'] for r in jobs.values())) for j in range(2)]))
    for fn,head,rows in [('suites','project rev version code passed',[r for r,g in results]),('observed','id version digest status suite_exit',[v+[r[3]] for r,g in results for v in g])]:
        with (target/(fn+'.csv')).open('w',newline='') as f:
            w=csv.writer(f);w.writerow(head.split());w.writerows(rows)
if __name__=='__main__':
    if sys.argv[1]=='one':sys.exit(single(sys.argv[2].split(','),sys.argv[4],int(sys.argv[3]),Path.cwd()))
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]) if len(sys.argv)>3 else D)

