"""Observe unmodified pytest call phases. Each seed runs in a new interpreter."""
import ast
from collections import Counter, defaultdict
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys

HERE=Path(__file__).resolve().parent
SCOPE=HERE.parents[1]/"v4"/"scope"
SEEDS=(11,23,37,53,71)
if os.environ.get('SAF_REACH_CPUS'):
    import psutil
    psutil.Process().cpu_affinity([int(x) for x in os.environ['SAF_REACH_CPUS'].split(',')])
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
os.environ.update(MPLCONFIGDIR=str(HERE/'.cache'),MPLBACKEND='Agg',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
os.environ.pop('PYTEST_ADDOPTS',None)
os.environ.pop('NETWORKX_TEST_BACKEND',None)
os.environ.pop('NETWORKX_FALLBACK_TO_NX',None)


def table(name):
    with (SCOPE/name).open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def location(project):
    return Path(importlib.util.find_spec(project).origin).resolve().parent


def suites():
    nx=location('networkx')
    out={}
    for section in ['utils','classes','algorithms/shortest_paths']:
        for test in sorted((nx/section/'tests').glob('test*.py')):
            if test.name not in ('test_decorators.py','test_config.py','test_backends.py'):
                out[test.resolve()]=('networkx/'+test.relative_to(nx).as_posix(),'nx_'+section.split('/')[-1])
    sp=location('scipy')
    rel='cluster/tests/test_disjoint_set.py'
    out[(sp/rel).resolve()]=('scipy/'+rel,'scipy_disjoint')
    return out


def launch():
    for seed in SEEDS:
        env=dict(os.environ, PYTHONHASHSEED=str(seed))
        subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(seed)],cwd=HERE,env=env,check=True)


def run(seed):
    import pytest
    import numpy as np
    import numpy.testing  # preload optional CPU feature check before the test-only process guard
    import matplotlib.figure
    sys.path.insert(0,str(HERE.parent/'effects'))
    from profiles import PROFILES,apply,clone,image,patch
    from summary import Analyzer,Local,compile_guarded
    import networkx,scipy
    assert (networkx.__version__,scipy.__version__)==('3.4.2','1.13.1')
    random.seed(seed)
    np.random.seed(seed)
    assert os.environ['PYTHONHASHSEED']==str(seed)
    artifacts=suites()
    manifest={v[0]:hashlib.sha256(k.read_bytes()).hexdigest() for k,v in artifacts.items()}
    manifest["networkx/conftest.py"]=hashlib.sha256((location('networkx')/'conftest.py').read_bytes()).hexdigest()
    controls = ['BinaryHeap.insert','DisjointSet.add','MutableProbDist.update']
    special={PROFILES[n].fn.__code__:(PROFILES[n],Analyzer(PROFILES[n].fn),compile_guarded(PROFILES[n].fn))
             for n in controls}
    roots={r['project']:location(r['project']) for r in table('projects.csv')}
    files={(x['project'],x['path']):x['sha256'] for x in table('manifest.csv')}
    reverse={}
    eligible=defaultdict(dict)
    names=set()
    for j,r in enumerate(table('definitions.csv')):
        k=(r['project'],r['path'])
        reverse[os.path.normcase(str(roots[k[0]]/k[1]))]=k
        q=r['class_name']+'.'+r['method']
        names.add(q)
        key=q,int(r['line'])
        assert key not in eligible[k]
        eligible[k][key]=j
    indexes={}
    positions={}
    resolved={}
    def bind(code):
        q=code.co_qualname
        if q not in names:
            return None
        k=reverse.get(os.path.normcase(os.path.abspath(code.co_filename)))
        if k is None:
            return None
        if k not in indexes:
            content=(roots[k[0]]/k[1]).read_bytes()
            assert hashlib.sha256(content).hexdigest()==files[k]
            index={}
            for c in ast.parse(content).body:
                if not isinstance(c,ast.ClassDef):
                    continue
                for f in c.body:
                    if not isinstance(f,ast.FunctionDef):
                        continue
                    label=c.name+'.'+f.name
                    i=eligible[k].get((label,f.lineno))
                    if i is None:
                        continue
                    fst=min([f.lineno]+[d.lineno for d in f.decorator_list])
                    assert (label,fst) not in index
                    index[label,fst]=i
            indexes[k]=index
        number=indexes[k].get((q,code.co_firstlineno))
        if number is not None:
            positions[number]=code.co_firstlineno
        return number

    tests={}
    active=[]
    shadow=[]
    pending={}
    M=sys.monitoring
    tool=3
    M.use_tool_id(tool,'SAF eligibility reach')

    class Watch:
        @pytest.hookimpl(hookwrapper=True,tryfirst=True)
        def pytest_runtest_call(self,item):
            path=Path(item.path).resolve()
            rel,group=artifacts[path]
            label=rel+'::'+item.nodeid.split('::',1)[1]
            assert not active and label not in tests
            curr=dict(name=label,group=group,events=Counter(),outcome='unknown')
            tests[label]=curr
            active.append(curr)
            try:
                yield
            finally:
                active.pop()

        def pytest_runtest_logreport(self,report):
            if report.when not in ('setup','call','teardown'):
                return
            t=report.nodeid.split('::',1)
            found=[(v[0],v[1]) for k,v in artifacts.items() if t[0].replace('\\','/').endswith(k.name)]
            assert len(found)==1
            rel,group=found[0]
            label=rel+'::'+t[1]
            if report.when=='call' or report.skipped or report.failed:
                rec=tests.setdefault(label,dict(name=label,group=group,events=Counter(),outcome='unknown'))
                rec['outcome']=report.outcome

    def hits(plan):
        return sorted({path for path,mode in plan if mode in ('w','rw')})
    def start(code,offset):
        hit=resolved.get(id(code))
        if hit is None:
            i=bind(code)
            if i is not None:
                resolved[id(code)]=(code,i)
        else:
            assert hit[0] is code
            i=hit[1]
        if i is None:
            return M.DISABLE
        if not active:
            return
        current=active[-1]
        current['events'][i]+=1
        if code in special and special[code][0].fn.__code__ is code:
            f=sys._getframe(1)
            assert f.f_code is code
            values=f.f_locals
            p,base,fix=special[code]
            names=code.co_varnames[:code.co_argcount]
            obj=values[names[0]]
            args=tuple(values[k] for k in names[1:])
            info=dict(test=current['name'],method=i,types=[type(a).__name__ for a in args],result='unresolved')
            shadow.append(info)
            try:
                rec=fix.plan(obj,args)
            except Local as problem:
                info.update(result='declined',reason=str(problem))
                return
            state=image(p,obj)
            old=base.plan(obj,args)
            assert state==image(p,obj)
            pending[id(f)]=(p,obj,state,hits(old),hits(rec),info)

    def finish(code,offset,value):
        item=pending.pop(id(sys._getframe(1)),None)
        if item is None:
            return
        p,obj,state,old,fix,info=item
        after=image(p,obj)
        def check(plan):
            copy=clone(p,state)
            apply(p,copy,patch(p,obj,plan))
            return image(p,copy)==after
        info.update(result='checked',changed=state!=after,base=check(old),repaired=check(fix))

    def offline(event,args):
        if event in ('socket.connect','socket.sendto','socket.bind','subprocess.Popen','os.system','os.startfile'):
            raise RuntimeError('This suite is offline')
    sys.addaudithook(offline)
    M.register_callback(tool,M.events.PY_START,start)
    M.register_callback(tool,M.events.PY_RETURN,finish)
    for code in special:
        M.set_local_events(tool,code,M.events.PY_RETURN)
    M.set_events(tool,M.events.PY_START)
    status=[]
    try:
        for package in ('networkx','scipy'):
            paths=[str(k) for k,v in artifacts.items() if v[0].startswith(package+'/')]
            argv=['-q','--tb=short','--disable-warnings','-p','no:cacheprovider','--rootdir='+str(location(package))]
            argv+=['--confcutdir='+str(location(package))] if package=='networkx' else ['--noconftest']
            status.append(int(pytest.main(argv+paths,plugins=[Watch()])))
    finally:
        M.set_events(tool,0)
        for code in special:
            M.set_local_events(tool,code,0)
        M.free_tool_id(tool)
    data=dict(seed=seed,python=sys.version.split()[0],pytest=pytest.__version__,test_files=manifest,
             exit=status,methods=positions,tests=list(tests.values()),effects=shadow)
    (HERE/f'trace_{seed}.json').write_text(json.dumps(data,separators=(',',':'))+'\n',encoding='utf8')
    print(seed,status,len(tests),'records',len(shadow),'effect calls',len(pending),'unresolved')
    assert not pending and not any(status),(seed,status)


if __name__=='__main__':
    if len(sys.argv)==1:
        launch()
    else:
        run(int(sys.argv[1]))
