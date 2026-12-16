"""Run the unmodified SciPy test module. Every simulated execution starts from that call's actual prestate."""
import os,sys,random,hashlib,json,inspect,subprocess
from pathlib import Path
H=Path(__file__).resolve().parent
E=H.parent/'effects'
TEST='scipy/cluster/tests/test_disjoint_set.py'
SEEDS=[11,23,37,53,71]
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
os.environ.update(MPLBACKEND='Agg',MPLCONFIGDIR=str(H/'.cache'),PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
os.environ.pop('PYTEST_ADDOPTS',None)
def run(seed):
    if os.environ.get('SAF_TYPED_CPUS'):
        import psutil
        psutil.Process().cpu_affinity([int(os.environ['SAF_TYPED_CPUS'].split(',')[SEEDS.index(seed)])])
    import numpy as np, numpy.testing, pytest,scipy,matplotlib.figure
    sys.path.insert(0,str(E))
    from profiles import PROFILES,Contract,DisjointSet
    from summary import compile_guarded,Local,Effects,expected_bindings
    from codec import key,unkey,MAXFRAME,MAX,MAPS,image,restore,patch,apply,digest,Decline
    pkg=Path(scipy.__file__).resolve().parent
    test=pkg/'cluster/tests/test_disjoint_set.py'
    reference=json.loads((H.parent/'reach'/f'trace_{seed}.json').read_text(encoding='utf8'))
    expected=[r for r in reference['effects'] if r['method']==781]
    assert (scipy.__version__,np.__version__)==('1.13.1','1.26.4')
    assert digest(test.read_bytes())==reference['test_files'][TEST]
    assert os.environ['PYTHONHASHSEED']==str(seed)
    random.seed(seed);np.random.seed(seed)
    p=PROFILES['DisjointSet.add']; old=compile_guarded(p.fn)
    class Typed(Contract):
        def valid(self,o,args):
            self.state=None
            if (type(o) is not p.cls or self.fn is not p.fn or self.fn.__code__ is not p.code
                or inspect.getattr_static(p.cls,'add') is not p.fn or not expected_bindings(p.fn)
                or type(args) is not tuple or len(args)!=1
                or any(inspect.getattr_static(p.cls,k,None) is not None for k in p.fields)):return False
            try:
                a=key(args[0]);b=image(o)
                if len(b)+len(a)+8>MAXFRAME or len(o._indices)>=MAX:return False
            except Decline:return False
            self.state=b,a
            return True
    typed=Typed(p.cls,p.fn,p.fields,p.argcheck,p.digest)
    plan=Effects(p.fn,typed)
    assert not plan.fallback and plan.plan_src==old.plan_src and p.pinned()
    def check_plan(o,x):
        paths=plan.plan(o,(x,))
        writes=[r for r,mode in paths if mode in ('w','rw')]
        assert len(writes)==5 and {r[0][1] for r in writes}==set(p.fields)
        assert all(r[0][0]=='a' and (len(r)==1 if r[0][1]=='n_subsets' else
                    len(r)==2 and r[1][0]=='s' and r[1][1] is x) for r in writes)
        return typed.state
    def before(o,x):
        try:old.plan(o,(x,));base=True
        except Local:base=False
        state,arg=check_plan(o,x)
        return state,arg,base
    def replay(o,x,pre,ret):
        b,a,base=pre
        worker=restore(p.cls,b)
        x2=unkey(a)
        assert type(x2) is type(x) and digest(image(worker))==digest(b)
        reply=p.fn(worker,x2)
        assert reply is ret is None
        delta=patch(worker,x2)
        client=restore(p.cls,b)
        apply(client,delta)
        true=image(o)
        w,c=image(worker),image(client)
        assert true==w==c
        return dict(arg=a.hex(),base=base,pre=digest(b),post=digest(true),worker=digest(w),client=digest(c),
                    patch=delta.hex(),changed=b!=true),true
    trac=[];current=[];pending={};tests={};last=[None]
    class Watch:
        @pytest.hookimpl(hookwrapper=True,tryfirst=True)
        def pytest_runtest_call(self,item):
            s=TEST+'::'+item.nodeid.split('::',1)[1]
            current.append(s)
            try:yield
            finally:current.pop()
        def pytest_runtest_logreport(self,report):
            if report.when=='call':
                tests[TEST+'::'+report.nodeid.split('::',1)[1]]=report.outcome
    def start(code,offset):
        if not current:return
        f=sys._getframe(1)
        assert f.f_code is code is p.fn.__code__
        o,x=f.f_locals['self'],f.f_locals['x']
        expect=expected[len(trac)]
        assert expect['result']=='declined' and expect['test']==current[-1] and expect['types']==[type(x).__name__]
        try:pre=before(o,x)
        except Local:
            pre=None
        pending[id(f)]=(o,x,pre)
    def finish(code,offset,ret):
        z=pending.pop(id(sys._getframe(1)),None)
        if z is None:return
        o,x,pre=z
        row=dict(test=current[-1].split('::',1)[1],kind=type(x).__name__,admit=pre is not None)
        if pre is None:last[0]=None
        else:
            assert not pre[2]
            if pre[0]!=last[0]:row['reset']=pre[0].hex()
            rec,last[0]=replay(o,x,pre,ret)
            row.update(rec)
        trac.append(row)
    M=sys.monitoring
    M.use_tool_id(3,'typed add')
    M.register_callback(3,M.events.PY_START,start)
    M.register_callback(3,M.events.PY_RETURN,finish)
    M.set_local_events(3,p.fn.__code__,M.events.PY_START|M.events.PY_RETURN)
    try:
        status=int(pytest.main(['-q','--tb=short','--disable-warnings','-p','no:cacheprovider',
            '--rootdir='+str(pkg),'--noconftest',str(test)],plugins=[Watch()]))
    finally:
        M.set_local_events(3,p.fn.__code__,0)
        M.free_tool_id(3)
    assert not status and not pending and len(trac)==len(expected)==2187 and len(tests)==21
    refs={e['name']:e['outcome'] for e in reference['tests'] if e['group']=='scipy_disjoint'}
    assert refs==tests and set(tests.values())=={'passed'}
    src={str(f.relative_to(H.parent).as_posix()):digest(f.read_bytes()) for f in [H/'collect.py',H/'codec.py',E/'profiles.py',E/'summary.py']}
    res=dict(seed=seed,versions=[sys.version.split()[0],np.__version__,scipy.__version__,pytest.__version__],
             test=reference['test_files'][TEST],source=p.digest,plan=plan.plan_src,files=src,tests=tests,calls=trac)
    (H/f'run_{seed}.json').write_text(json.dumps(res,separators=(',',':'))+'\n',encoding='utf8')
    print(seed,len(trac),sum(r['admit'] for r in trac),sum(r.get('changed',False) for r in trac),flush=True)
    if seed==11:
        from boundary import exercise
        exercise(H,p,check_plan,before,replay,Local)
if __name__=='__main__':
    if len(sys.argv)==2:run(int(sys.argv[1]))
    else:
        tasks=[]
        for seed in SEEDS:
            env=dict(os.environ,PYTHONHASHSEED=str(seed))
            f=(H/f'run_{seed}.log').open('w')
            tasks.append((subprocess.Popen([sys.executable,'-B',str(H/'collect.py'),str(seed)],env=env,
                    cwd=H,stdout=f,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)),f))
        for p,f in tasks:
            code=p.wait();f.close()
            print(Path(f.name).read_text()[-1200:],flush=True)
            assert code==0
