"""Paired upstream test replays on local source distributions. Inputs never serialized to the report."""
import sys,os,ast,textwrap,copy,inspect,types,json,csv,re,hashlib,subprocess,socket
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fetchhold import table
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'traceplan'))
import link_proof as link,native as nat,effects_proof as effects
def digest(x):return hashlib.sha256(repr(x).encode()).hexdigest()
def check(x,m):
    t=type(x)
    if t in (int,str,float,bytes,bool,type(None)):
        if t in (bytes,str) and len(x)>8192:raise ValueError()
        return
    if t not in (tuple,list,dict,set,frozenset) or len(x)>128 or len(m)>96:raise ValueError()
    if t not in (tuple,frozenset):
        if id(x) in m:raise ValueError()
        m.add(id(x))
    for v in (x.items() if t is dict else x):check(v,m)
def analyze(cls,fn):
    mask,g,wide,_=link.summarize(cls,fn)
    deps={k:v['sha'] for k,v in g.items()};helpers=set();reads=set(mask)
    # Inspect visible global calls whose actual receiver is passed. Preserve
    # original widening unless every escape is covered and layout is known.
    definite=True;solved=False;external={}
    for k in g:
        name=k.rsplit('.',1)[-1];q=inspect.getattr_static(cls,name)
        if isinstance(q,property):q=q.fget
        src=textwrap.dedent(inspect.getsource(q));tree=ast.parse(src).body[0]
        if not tree.args.args or tree.args.args[0].arg!='self':definite=False
        funcs={}
        for y in ast.walk(tree):
            if isinstance(y,ast.Attribute) and y.attr in ('__dict__','__class__'):definite=False
            if isinstance(y,(ast.Assign,ast.AnnAssign)) and y.value and any(isinstance(a,ast.Name) and a.id=='self' for a in ast.walk(y.value)) and isinstance(y.value,ast.Name):
                definite=False
            if not isinstance(y,ast.Call):continue
            if isinstance(y.func,ast.Name):
                u=q.__globals__.get(y.func.id)
                if inspect.isfunction(u):
                    try:
                        code=effects.direct(u);deps['$'+u.__module__+'.'+u.__qualname__]=digest(code);funcs[y.func.id]=u
                    except Exception:pass
                if y.func.id in funcs:
                    label=u.__module__+'.'+u.__qualname__
                    try:
                        # Use the same conservative path substitution in isolation.
                        # All helper arguments must be ordinary source paths.
                        if y.keywords:raise ValueError()
                        par=tuple(inspect.signature(u).parameters)
                        if len(y.args)!=len(par):raise ValueError()
                        tr=ast.parse(code).body[0];tr.decorator_list=[]
                        paths={n:effects.path(value,{}) for n,value in zip(par,y.args)}
                        arglist=', '.join(paths.values())
                        if not all(isinstance(v,(ast.Name,ast.Attribute,ast.Constant)) for v in y.args):raise ValueError()
                        host='def expand(self):\n    return visible('+arglist+')'
                        x=effects.infer({'expand':host},{},{'visible':u})
                        external[label]=dict(read=x[1],write=x[2],args=paths)
                    except Exception:external.setdefault(label,None)
            if any(type(a)==ast.Name and a.id=='self' for a in y.args+[z.value for z in y.keywords]):
                if not isinstance(y.func,ast.Name) or y.func.id not in funcs:definite=False
        if funcs:
            try:
                a=effects.infer({name:src},{},funcs)
                helpers.update(a[3]);reads.update(a[0]);solved|=bool(a[3])
            except Exception:definite=False
    wide=not definite or (wide and not solved)
    # Bind lexical private names to their defining classes. Unknown descriptors,
    # formatting hooks and implicit dynamic storage require a complete receiver.
    for name in tuple(reads):
        if name.startswith('__') and not name.endswith('__'):
            reads.discard(name)
            reads.update('_'+t.__name__.lstrip('_')+name for t in cls.__mro__ if t is not object)
        obj=inspect.getattr_static(cls,name,None)
        if obj is not None and hasattr(type(obj),'__get__') and type(obj) is not types.MemberDescriptorType:wide=True
    if any(k in vars(t) for k in ('__getattr__','__getattribute__','__setattr__') for t in cls.__mro__ if t is not object):wide=True
    if not reads or fn in ('__repr__','__str__','__hash__') or any('__slots__' in vars(t) for t in cls.__mro__ if t is not object):wide=True
    return dict(mask=None if wide else sorted(reads),deps=deps,helper=sorted(helpers),external=external)
def capture(idx,j,out,old):
    p,ver,version,mod,files=table[idx]
    if p=='arrow':files+=',tests/test_factory.py,tests/test_formatter.py,tests/test_parser.py'
    if p=='tqdm':files='tests/tests_utils.py'
    if p=='pathspec':files+=',tests/test_02_gitwildmatch.py,tests/test_03_pathspec.py'
    if p=='packaging':files+=',tests/test_tags.py'
    if p=='marshmallow':files+=',tests/test_validate.py,tests/test_serialization.py'
    if p=='babel':files+=',tests/test_plural.py,tests/test_units.py'
    if p=='jinja2':files+=',tests/test_filters.py,tests/test_utils.py' 
    root=Path.cwd()
    def deny(*a,**kw):raise OSError('offline sample')
    socket.create_connection=deny;socket.socket.connect=deny
    import pytest
    paths=[x for x in files.split(',') if Path(x).is_file()]
    if not paths:return 81
    cases={};book={};active={};rows=[];seen=set();stack=set()
    previous=json.loads(Path(old).read_text())['book'] if j and Path(old).exists() else {}
    if p=='pluggy' and not any(Path(x).is_file() for x in ('src/pluggy/_version.py','pluggy/_version.py')):
        tmp=types.ModuleType('pluggy._version');tmp.version=table[idx][j+1];sys.modules[tmp.__name__]=tmp
    def run(c,func,d,kw,mask):
        o=object.__new__(c);before=copy.deepcopy(d)
        for k,v in before.items():
            if mask is None or k in mask:object.__setattr__(o,k,v)
        inputs=copy.deepcopy(kw);a=func(o,**inputs);after=nat.contents(o)
        if mask is None:b=after
        else:
            b=dict(d)
            for k in list(b):
                if k in mask and k not in after:del b[k]
            for k,v in after.items():
                if k in mask:b[k]=v
        return nat.hashval(nat.token((a,inputs,b))),o,inputs
    def profile(frame,event,value):
        code=frame.f_code
        if event=='return' and frame in active:
            row,obj,fn,args,c,data,method=active.pop(frame)
            try:
                inputs={k:v for k,v in args.items()}
                final=nat.contents(obj);check((value,final,inputs),set())
                row[4]='context';oracle=nat.hashval(nat.token((value,inputs,final)))
                if run(c,fn,data,args,None)[0]!=oracle:return
                row[4]='analyzer'
                if method not in book:book[method]=analyze(c,row[2])
                plan=book[method];row[5]=len(data);mask=plan['mask'];row[6]=len(data) if mask is None else len(set(data)&set(mask))
                def audit(sub):
                    try:
                        got,z,kw=run(c,fn,data,args,sub)
                        if got!=oracle:return 'different'
                    except Exception:return 'exception'
                    return 'match'
                row[7]=audit(mask)
                if method in previous:row[8]=audit(previous[method]['mask'])
                row[4]='paired';row[9]=oracle
                try:
                    gt=run(c,fn,final,inputs,None)[0]
                    row[10]='match' if run(c,fn,final,inputs,mask)[0]==gt else 'different'
                except Exception:row[10]='unavailable'
            except Exception:pass
            return
        if event!='call' or len(rows)>=7600:return
        module=frame.f_globals.get('__name__','')
        if not (module==mod or module.startswith(mod+'.')):return
        name=code.co_name
        if code.co_flags & 0x2ac or code.co_argcount==0 or code.co_varnames[0]!='self' or code.co_posonlyargcount>1:return
        if name.startswith('__') and name not in ('__getitem__','__setitem__','__len__','__hash__','__eq__','__str__','__repr__'):return
        try:
            obj=frame.f_locals['self'];c=type(obj)
            if not c.__module__.startswith(mod) or c.__base__ in (str,dict,int,list,tuple,bytes,set,float):return
            method=module+'|'+c.__qualname__+'|'+name
            if cases.get(method,0)>=18:return
            cases[method]=cases.get(method,0)+1
            if not Path(code.co_filename).resolve().is_relative_to(root):return
            row=[method,j,name,'','opaque',0,0,'','','',''];rows.append(row)
            if any(n in code.co_names for n in ('open','write','system','exec','eval','unlink','remove','rmdir','connect','send','start','spawn','exit','sleep','setattr','__del__')):row[4]='outside';return
            fn=inspect.getattr_static(c,name)
            if type(fn)==property:fn=fn.fget
            if getattr(fn,'__code__',None) is not code:return
            if any('__del__' in vars(t) for t in c.__mro__):return
            data=nat.contents(obj);args=dict(frame.f_locals);args.pop('self')
            if not data:row[4]='empty';return
            check((data,args),set());sig=nat.hashval(nat.token((data,args)));row[3]=sig
            if (method,sig) in seen:row[4]='repeat';return
            seen.add((method,sig))
            row[4]='exit';active[frame]=row,obj,fn,copy.deepcopy(args),c,copy.deepcopy(data),method
        except Exception:return
    # Retain the per-test outcome even in a suite with unrelated failures.
    events=[]
    class Profile:
        def pytest_runtest_logreport(self,report):
            if report.when=='call':
                events.extend([(digest(report.nodeid),report.outcome)]*(len(rows)-len(events)))
        def pytest_runtest_call(self,item):sys.setprofile(profile)
        def pytest_runtest_teardown(self,item,nextitem):sys.setprofile(None);active.clear()
    args=['-q','-o','addopts=',*(['-p','pytest_mock.plugin'] if p=='arrow' else []),*(['-W','ignore'] if p in ('python-dateutil','tqdm') else []),'-p','no:cacheprovider','--disable-warnings','--tb=short','--maxfail=5']+paths
    result=pytest.main(args,plugins=[Profile()])
    sys.setprofile(None)
    events.extend([('','unfinished')]*(len(rows)-len(events)))
    Path(out).write_text(json.dumps(dict(book=book,rows=[x+list(t) for x,t in zip(rows,events)])))
    return result
def collect(root,tmp,out):
    out.mkdir(exist_ok=True,parents=True)
    tmp.mkdir(exist_ok=True,parents=True)
    def single(idx):
        p,a,b,mod,files=table[idx];allrows=[];summary=[];books=[]
        for j,v in enumerate((a,b)):
            folder=root/(p+'_'+v);outf=tmp/(p+str(j)+'.json')
            env=dict(os.environ,PYTHONHASHSEED='21',PYTHONUTF8='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONPATH=os.pathsep.join([str(folder/'src'),str(folder),os.environ['PROOF_TEST_DEPS']]),MULTIDICT_NO_EXTENSIONS='1')
            cmd=[sys.executable,'-B',str(Path(__file__).resolve()),'one',str(idx),str(j),str(outf),str(tmp/(p+'0.json'))]
            try:
                z=subprocess.run(cmd,cwd=folder,env=env,capture_output=True,timeout=175)
                msg=(z.stdout+z.stderr).decode('utf8',errors='replace');outf.with_suffix('.log').write_text(msg,'utf8')
                counts=re.findall(r'(\d+) passed',msg);code=z.returncode;passed=int(counts[-1]) if counts else 0
            except Exception:code=124;passed=0
            data=json.loads(outf.read_text()) if outf.exists() else dict(rows=[],book={})
            summary.append([p,v,j,code,passed,len(data['rows']),len(data['book'])])
            allrows.extend([[p]+r for r in data['rows']]);books.append(data['book'])
            print(*summary[-1],flush=True)
        return summary,allrows,books
    with ThreadPoolExecutor(6) as pool:x=list(pool.map(single,range(len(table))))
    for file,head,pos in [('suite','project release endpoint exit passed captured methods',0),('replay','project method endpoint name input status fields kept fresh frozen outcome continuation test test_result',1)]:
        with (out/(file+'.csv')).open('w',newline='') as f:
            w=csv.writer(f);w.writerow(head.split())
            for row in x:w.writerows(row[pos])
    (out/'plans.json').write_text(json.dumps({p[0]:r[2] for p,r in zip(table,x)},sort_keys=True))
if __name__=='__main__':
    if sys.argv[1]=='one':sys.exit(capture(int(sys.argv[2]),int(sys.argv[3]),*sys.argv[4:]))
    collect(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]) if len(sys.argv)>3 else D)


