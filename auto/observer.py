"""Offline receiver projection on successful tests. No live result substitution."""
import sys,types,inspect,ast,os,textwrap,collections,hashlib,pickle,csv,json,re,random,contextlib,warnings
from pathlib import Path
import numpy as np
D=Path(__file__).resolve().parent
class Refuse(Exception):pass
def require(x):
    if not x:raise Refuse()
def dump(x):
    v=pickle.dumps(x,5);require(len(v)<=2**20);return v
def atom(x):
    return type(x) in (str,int,float,complex,bytes,bool,type(None)) or type(x)==tuple and len(x)<=5 and all(atom(v) for v in x)
def data(x,dep=0):
    require(dep<=7)
    if type(x) in (str,int,float,complex,bytes,bool,type(None),slice,range):return
    if type(x) is np.ndarray or isinstance(x,np.generic):
        require(not x.dtype.hasobject and x.nbytes<=2**20);return
    if type(x) in (tuple,list,set,frozenset,dict,collections.OrderedDict,collections.Counter):
        require(len(x)<=2048)
        for k in x:data(k,dep+1)
        if isinstance(x,dict):
            for v in x.values():data(v,dep+1)
        return
    raise Refuse()
# A result with a reference to a mutable receiver part is outside the scalar cut.
def same(x,y):
    if type(x)!=type(y):return False
    if type(x)==np.ndarray:return x.shape==y.shape and x.dtype==y.dtype and x.tobytes()==y.tobytes()
    if isinstance(x,(tuple,list)):return len(x)==len(y) and all(same(a,b) for a,b in zip(x,y))
    if isinstance(x,dict):return same(list(x.items()),list(y.items()))
    if isinstance(x,(set,frozenset)):return x==y
    return dump(x)==dump(y)
BAD=set('open close write read save load dump dumps loads remove_file unlink exec eval globals locals compile file path requests requests_get socket plot render draw spawn system sleep run start terminate random seed random_state print input import_module urlopen show flush seek exit makedirs mkdir __dict__ setattr delattr __setattr__ __getattribute__ seterr configure register unregister __del__'.split())
def eligible(fn):
    code=fn.__code__;args=code.co_varnames
    require(not code.co_flags & (4|8|32|128|512) and not code.co_kwonlyargcount and code.co_argcount>=1 and args[0]=='self')
    require(not set(code.co_names)&BAD and code.co_name not in ('__init__','__getattr__','__setattr__','__getstate__','__getattribute__','__reduce__','__setstate__','__del__','__enter__','__exit__'))
    v=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    require(isinstance(v,ast.FunctionDef) and len(v.body)<=60)
    for n in ast.walk(v):
        require(not isinstance(n,(ast.Nonlocal,ast.Global,ast.Import,ast.ImportFrom,ast.With,ast.Yield,ast.YieldFrom,ast.Await)))
        if isinstance(n,ast.Call):
            require(not any(isinstance(k,ast.Name) and k.id=='self' for k in n.args))
        if isinstance(n,ast.Attribute):
            require(not any(t in n.attr.lower() for t in ('socket','file','fetch','download','urlopen','request','thread','subprocess','logger')))
    return set(code.co_names)
def members(cls):
    names=[]
    for c in cls.__mro__:
        for k,v in vars(c).items():
            if type(v)==types.MemberDescriptorType:names.append(k)
    return names
def state(o,slots):
    t=dict(vars(o)) if hasattr(o,'__dict__') else {}
    for k in slots:
        if hasattr(o,k):t[k]=getattr(o,k)
    return t
def create(cls,d,slots):
    o=object.__new__(cls)
    for k,v in d.items():
        if k in slots:object.__setattr__(o,k,v)
        else:vars(o)[k]=v
    return o
def resolve(cls,code,info):
    require(cls.__getattribute__ is object.__getattribute__ and not hasattr(cls,'__del__'))
    fn=next((vars(c).get(code.co_name) for c in cls.__mro__ if getattr(vars(c).get(code.co_name),'__code__',None) is code),None)
    require(isinstance(fn,types.FunctionType))
    co=eligible(fn);more=set(co);pending=list(co)
    for k in pending:
        v=inspect.getattr_static(cls,k,None)
        if type(v)==property:v=v.fget
        if type(v)==types.FunctionType and v.__module__.split('.')[0]==cls.__module__.split('.')[0]:
            other=set(v.__code__.co_names)
            require(not other&BAD)
            pending.extend(other-more);more.update(other);require(len(more)<256)
    return fn,co,more,members(cls)
def replay(desc,d,args,ret,after,cls,record):
    fn,co,broad,slots=desc
    data(ret);data(after)
    raw=dump(d);post=dump(after)
    before=len(raw);changed=not same(d,after)
    record['eligible']+=1
    # Full clone needed to check isolation. Restrict to data-state projections.
    def run(part):
        p,a=pickle.loads(dump((part,args)))
        o=create(cls,p,slots)
        with np.errstate(all='ignore'),warnings.catch_warnings():
            warnings.simplefilter('ignore');ans=fn(o,*a)
        data(ans);s=state(o,slots);data(s)
        return same(ans,ret),s
    ok,s=run(d)
    if not ok or not same(s,after):record['full_miss']+=1;return
    record['full']+=1
    if changed:record['full_write']+=1
    ks={k for k in args if atom(k)}
    def candidates():
        for label,names in [('direct',co),('closure',broad),('keys',set(d))]:
            fields={k:v for k,v in d.items() if k in names}
            cut={k:{i:v[i] for i in v if i in ks} if type(v)==dict and ks else v for k,v in fields.items()}
            if any(type(v)==dict and len(cut[k])<len(v) for k,v in fields.items()):yield label+'_keys',cut
            yield label,fields
    seen=set()
    results={};kept=False
    for tag,q in candidates():
        packed=dump(q)
        if not q or len(packed)>=before :continue
        seen.add(packed);results[tag]='trap'
        try:
            ok,s=run(q)
            # Keep all omitted attributes. Ignore no extra writes to omitted names.
            merged=d.copy()
            for k,v in q.items():
                if k not in s:merged.pop(k,None)
                elif type(v)==dict and len(v)<len(d[k]) and type(s[k])==dict:
                    r=d[k].copy()
                    for key in v:
                        if key not in s[k]:r.pop(key,None)
                    r.update(s[k]);merged[k]=r
                else:merged[k]=s[k]
            for k in s.keys()-q.keys():merged[k]=s[k]
            if not ok or not same(merged,after):
                record['wrong']+=1;results[tag]='wrong';continue
            results[tag]='correct'
            if kept:continue
            kept=True
            record['partial']+=1;record[tag]+=1
            record['pre_bytes']+=before;record['part_bytes']+=len(packed)
            if len(packed)<=before*.9:record['ten']+=1
            if atom(ret):record['value']+=1
            if changed:
                record['write']+=1
                if atom(ret):record['write_value']+=1
        except Exception:record['trapped']+=1
    return [before,int(changed),int(atom(ret)),*[results.get(n,'skip') for n in ['direct_keys','direct','closure_keys','closure','keys_keys']]]
def monitor(pkg,base,paths,out):
    import pytest
    from collections import Counter,defaultdict
    cnt=defaultdict(Counter);status={};dests={};pending={};book={};items={};current=[];logs=[]
    root=os.path.normcase(str(base.resolve()))+os.sep
    M=sys.monitoring;tool=3;M.use_tool_id(tool,'SAF offline probe')
    def start(code,offset):
        rec=dests.get(code)
        if rec is None:
            if not code.co_argcount or code.co_varnames[0]!='self':return M.DISABLE
            file=os.path.normcase(code.co_filename)
            if not file.startswith(root) or any(k in file[len(root):].split(os.sep) for k in ['tests','test','testing']) or Path(file).name.startswith('test_'):return M.DISABLE
            sig=(file[len(root):].replace(os.sep,'/'),code.co_qualname,code.co_firstlineno)
            dests[code]=rec=(sig,cnt[sig])
            M.set_local_events(tool,code,M.events.PY_RETURN)
        if not current:return
        sig,r=rec;r['entry']+=1
        if r['capture']>=60 or r['entry']>300:return
        frame=sys._getframe(1);loc=frame.f_locals
        if 'self' not in loc:return
        obj=loc['self'];cls=type(obj)
        try:
            key=(cls,code)
            if key not in book:
                book[key]=None;book[key]=resolve(cls,code,r)
            desc=book[key]
            if desc is None:return
            d=state(obj,desc[3]);require(d)
            args=tuple(loc[k] for k in code.co_varnames[1:code.co_argcount])
            data(args);data(d);pre=dump((d,args))
            pending[id(frame)]=obj,desc,pre,r,sig
            r['capture']+=1
        except Exception:r['excluded']+=1
    def unwind(code,off,err):pending.pop(id(sys._getframe(1)),None)
    def finish(code,off,value):
        item=pending.pop(id(sys._getframe(1)),None)
        if not item or not current:return
        obj,desc,pre,r,sig=item
        try:
            d,args=pickle.loads(pre);after=state(obj,desc[3])
            pre_count=r['partial'];w=r['write'];full=r['full']
            result=replay(desc,d,args,value,after,type(obj),r)
            if r['full']>full:
                logs.append([*sig,current[-1],hashlib.sha256(pre).hexdigest(),int(r['partial']>pre_count),int(r['write']>w),*result])
        except Exception:r['excluded']+=1
    class Count:
        def pytest_runtest_logreport(self,report):
            if report.when=='call' or report.outcome!='passed':
                items[hashlib.sha256(report.nodeid.encode()).hexdigest()]=report.outcome
        @pytest.hookimpl(hookwrapper=True,tryfirst=True)
        def pytest_runtest_call(self,item):
            current.append(hashlib.sha256(item.nodeid.encode()).hexdigest())
            try:yield
            finally:current.pop()
    M.register_callback(tool,M.events.PY_START,start)
    M.register_callback(tool,M.events.PY_RETURN,finish)
    M.register_callback(tool,M.events.PY_UNWIND,unwind)
    if not os.environ.get('SAF_BASELINE'):M.set_events(tool,M.events.PY_START|M.events.PY_UNWIND)
    try:
        rc=pytest.main((['-p','pytest_mock.plugin'] if pkg=='nltk' else [])+['--import-mode=importlib','-q','--tb=short','--disable-warnings','-p','no:cacheprovider','--continue-on-collection-errors','--confcutdir='+str(base.parent),'--rootdir='+str(paths[0].parent if pkg=='matplotlib' else base.parent)]+list(map(str,paths)),plugins=[Count()])
    finally:
        M.set_events(tool,0);M.free_tool_id(tool)
    cols='entry capture eligible full_miss full full_write wrong trapped partial direct direct_keys closure closure_keys keys_keys ten value write write_value pre_bytes part_bytes excluded'.split()
    if os.environ.get('SAF_BASELINE'):
        (out/(pkg+'_control.json')).write_text(json.dumps(dict(rc=int(rc),items=Counter(items.values()),outcomes=items)))
        return
    (out/(pkg+'_observed.json')).write_text(json.dumps(items))
    with (out/(pkg+'_methods.csv')).open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['file','method','line',*cols])
        for sig,x in sorted(cnt.items()):
            if x['entry']:w.writerow([*sig,*[x[k] for k in cols]])
    with (out/(pkg+'_events.csv')).open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow('file method line item pre partial write before changed atom direct_keys direct closure_keys closure keys_keys outcome'.split())
        for item in logs:w.writerow(item+[items.get(item[3],'unknown')])
    (out/(pkg+'_counts.json')).write_text(json.dumps(dict(rc=int(rc),items=Counter(items.values()),paths=[(p.name,hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths]),indent=1))
if __name__=='__main__':
    import importlib.util
    pkg,pp,output=sys.argv[1:4];root=Path(importlib.util.find_spec(pkg).origin).parent
    np.random.seed(6100);random.seed(6100)
    paths=[Path(p) for p in json.loads(pp)]
    if pkg=='matplotlib':
        import shutil
        paths=[Path(shutil.copy2(p,Path.cwd()/p.name)) for p in paths]
    selection=os.environ.get('SAF_SELECTION','')
    if selection:paths=[p for p in paths if p.name in selection.split(',')]
    monitor(pkg,root,paths,Path(output))



