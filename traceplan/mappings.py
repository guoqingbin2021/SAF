"""Class loading is a trusted installation step. Original local and worker methods."""
from guarded import *
sys.path.insert(0,str(E/"learn"))
import construct
from channel import channel,send,recv,ns
import random,hashlib,csv,zipfile,pickle,importlib,os,abc
import independent as api,extension
from plans import Plan
from types import SimpleNamespace
L=Path(os.environ.get('SAF_WHEELS',E.parent/'wheels')).resolve()
def rows(name):return list(csv.DictReader((E/"learn"/name).open(encoding='utf8')))
wheels={r['project']:r for r in rows('wheels.csv') if r['status']=='ok'}
added={'DictProxy':('mutagen','mutagen._util','_DictProxy__dict'),'HookValue':('dynaconf','dynaconf.hooking','value'),'Post':('python-frontmatter','frontmatter','metadata'),'PDFDictionary':('reportlab','reportlab.pdfbase.pdfdoc','dict'),'PDFPattern':('reportlab','reportlab.pdfbase.pdfpattern','arguments')}
prior=list(api.TYPES)+[x for x in extension.cases if x not in ('NodeKeywords','Properties','Spines')]
def load(n):
    project,path,_=added[n]
    z=wheels[project];p=L/z['wheel']
    if str(p) not in sys.path:
        assert hashlib.sha256(p.read_bytes()).hexdigest()==z['hash']
        sys.path.insert(0,str(p))
    mod=importlib.import_module(path)
    assert str(p) in mod.__file__
    return getattr(mod,n)
def instance(n):
    if n in added:return load(n)(*{'Post':['text'],'PDFPattern':[()],'HookValue':[{}]}.get(n,[]))
    return api.make(n) if n in api.TYPES else extension.create(n)
def meta(n):
    if n in added:return added[n][0],added[n][2]
    if n in api.TYPES:return api.TYPES[n].split('.')[0],api.FIELDS[n]
    return extension.cases[n][0].split('.')[0],extension.cases[n][1]
def discover():
    result=[]
    for k,r in wheels.items():
        z=zipfile.ZipFile(L/r['wheel'])
        assert hashlib.sha256((L/r['wheel']).read_bytes()).hexdigest()==r['hash']
        for s in rows('setters.csv'):
            if s['project']!=k:continue
            for c in ast.walk(ast.parse(z.read(s['path']))):
                if not isinstance(c,ast.ClassDef) or c.name!=s['cls'] or not any(getattr(f,'name','')=='__setitem__' and f.lineno==int(s['line']) for f in c.body):continue
                try:f=candidate(c)
                except Exception:continue
                name=c.name
                why='admitted' if name in added else {'AttrMap':'non-scalar ancillary class','LayoutObject':'sequence layout','TempSettingsHolder':'indirect storage','Row':'sequence layout'}[name]
                result.append([k,s['path'],name,f,why])
    with (D/'matches.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('project file cls field result'.split());w.writerows(result)
def datum(n,i,v):
    if n in api.TYPES:return api.item(n,i,v)
    return 'k'+str(i),str(v)
def assess(n):
    obj=instance(n);project,field=meta(n)
    z=vars(obj)[field];z.clear();z.update(datum(n,i,i+1) for i in range(1024))
    got=layout=auto=builder=0;reason='pass'
    try:
        require(direct(type(obj))==field);got=1
        require(type(type(obj)) in (type,abc.ABCMeta))
        inspect_table(obj,field);layout=1
        Auto()(obj,api.old,[],True);auto=1
    except (ValueError,AttributeError,TypeError,KeyError):
        reason='getter' if not got else 'metaclass' if type(type(obj)) is not type else 'layout'
    if auto:
        try:construct.make(type(obj),dict(z));builder=1
        except (TypeError,ValueError,AttributeError,IndexError,KeyError,OSError):pass
    return ['held' if n in added else 'prior',project,n,got,layout,auto,builder,reason]
def typed(v):
    if type(v) in (tuple,list):return (type(v),tuple(map(typed,v)))
    return type(v),v
def server(s):
    while True:
        m,_=recv(s)
        if m is None:return
        new,patch,lk,k,v,due=m
        if new is not None:
            cls,field=new
            # Same reviewed classes preloaded on each host.
            obj=object.__new__(cls);vars(obj)[field]={};tab=vars(obj)[field]
        tab.update(patch)
        ret=obj[lk],obj.__setitem__(k,v)
        send(s,(ret,[(a,tab[a]) for a in due]))
def execute(s,o,f,work,arm,truth=None):
    active=set();pending={};out=[];auto=None;part=None
    for j,b in enumerate(work):
        obs=[];ans=[];cb=api.old if j<4 else api.edited
        up=down=0;t=ns()
        if arm=='Auto':
            if auto is None:auto=Auto()
            f,d=auto(o,cb,b,j==0);period=d.period;goal=d.target
        elif arm=='Partial':
            if part is None:part=Plan()
            f,d,kind=part(o,cb);period=d.period;goal=d.target
        else:period=4 if j<4 else 3;goal=None
        tab=vars(o)[f];setup=ns()-t
        for i,(lk,k,v,reset) in enumerate(b):
            if reset:
                a,val=reset;o[a]=val;active.discard(a);pending.pop(a,None)
            if arm=='Local':z=o[lk],o.__setitem__(k,v)
            else:
                opening=(type(o),f) if j==i==0 else None
                patch=tab if arm=='Closure' and opening else {} if lk in active else {lk:tab[lk]}
                if patch is tab:active.update(tab)
                active.add(lk);active.add(k);pending[k]=1
                a=k if goal is None else goal
                due=list(pending) if i==15 else [a] if (i+1)%period==0 and a in pending else []
                up+=send(s,(opening,patch,lk,k,v,due))
                (z,changes),size=recv(s);down+=size
                for a,val in changes:tab[a]=val;pending.pop(a)
            ans.append(z);obs.append(cb(o,k,i))
        elapsed=ns()-t
        assert not pending
        result=typed((ans,obs,list(tab.items())))
        if truth is None:out.append(result)
        else:
            assert result==truth[j],(arm,j)
            out.append([j,elapsed,setup,up+down,1,1,1])
    return out
def child(s):
    for n in added:load(n)
    server(s)
def suite(s,n,w,create):
    project,field=meta(n)
    initial=dict(datum(n,i,i+1) for i in range(1024))
    def fresh():
        o=instance(n);c=vars(o)[field];c.clear();c.update(initial);return o
    for seed in range(14500,14521):
        rng=random.Random(seed)
        hot=rng.sample(list(initial),64);work=[]
        for j in range(8):
            b=[]
            for i in range(16):
                k=rng.choice(hot);lk=b[-1][1] if i%3 else rng.choice(hot)
                v=datum(n,0,rng.randrange(1,31000))[1]
                reset=(b[-1][1],initial[b[-1][1]]) if i==5 else None
                b.append((lk,k,v,reset))
            work.append(b)
        ref=execute(s,fresh(),field,work,'Local')
        arms=['Auto','Partial','Manual','Closure','Local'];random.Random(str((n,seed))).shuffle(arms)
        if create:arms.insert(seed%6,'Built')
        digest=hashlib.sha256(pickle.dumps(work,5)).hexdigest()
        cls=type(fresh())
        for pos,arm in enumerate(arms):
            t=ns()
            if arm=='Built':o=construct.make(cls,initial)
            else:o=fresh()
            factory=ns()-t
            z=execute(s,o,None if arm in ('Auto','Partial','Built') else field,work,'Auto' if arm=='Built' else arm,ref)
            for row in z:row.append(factory if row[0]==0 else 0)
            if seed>14500:w.writerows([['held' if n in added else 'prior',project,n,seed,digest,pos,arm,*r] for r in z])
if __name__=='__main__':
    assert __debug__
    # The screen is frozen.
    cells=[assess(n) for n in prior+list(added)]
    with (D/'guarded.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('panel project cls methods storage auto ctor reason'.split());w.writerows(cells)
    with channel(child,cores=(20,22)) as s,(D/'mapping.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('panel project cls seed digest pos arm batch ns bind bytes returns observations close factory'.split())
        for a in cells:
            if a[5]:print(a[2],flush=True);suite(s,a[2],w,False);f.flush()
