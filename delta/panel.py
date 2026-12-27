"""Disjoint installed-package panel and randomized two-process replay."""
from pathlib import Path
import os,sys,socket,multiprocessing as mp,pickle,importlib.metadata as md,hashlib,inspect,random,secrets,collections,copy,time,csv
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'study'))
from keytest import send,recv,read,ns,workloads
from bindings import *
import psutil
def panel():
    import cachetools,sortedcontainers,requests,werkzeug,multidict
    from jinja2.utils import LRUCache
    from boltons.setutils import IndexedSet
    from boltons.dictutils import OrderedMultiDict
    from fsspec.dircache import DirCache
    from tornado.httputil import HTTPHeaders
    from openpyxl import Workbook
    from fontTools.ttLib import TTFont
    from babel import Locale
    train=workloads.data('optdigits')[0]
    rows={'r'+str(i):bytes(r).hex() for i,r in enumerate(train)};K=list(rows)
    def text(t):
        for k,y in rows.items():t[k]=y
        return t
    for cls in (cachetools.Cache,cachetools.FIFOCache,cachetools.LRUCache,cachetools.LFUCache,cachetools.RRCache,cachetools.TTLCache):
        yield 'cachetools',cls.__name__,lambda cls=cls:text(cls(5000,3600) if cls==cachetools.TTLCache else cls(5000)),K
    yield 'sortedcontainers','SortedSet',lambda:sortedcontainers.SortedSet(K),K
    yield 'sortedcontainers','SortedDict',lambda:sortedcontainers.SortedDict(rows),K
    yield 'sortedcontainers','SortedList',lambda:sortedcontainers.SortedList(K),K
    yield 'requests','CaseInsensitiveDict',lambda:requests.structures.CaseInsensitiveDict(rows),K
    yield 'jinja2','LRUCache',lambda:text(LRUCache(5000)),K
    yield 'werkzeug','Headers',lambda:werkzeug.datastructures.Headers(rows),K
    yield 'werkzeug','MultiDict',lambda:werkzeug.datastructures.MultiDict(rows),K
    yield 'boltons','IndexedSet',lambda:IndexedSet(K),K
    yield 'boltons','OrderedMultiDict',lambda:OrderedMultiDict(rows),K
    yield 'tornado','HTTPHeaders',lambda:HTTPHeaders(rows),K
    yield 'fsspec','DirCache',lambda:text(DirCache()),K
    yield 'multidict','MultiDict',lambda:multidict.MultiDict(rows),K
    yield 'multidict','CIMultiDict',lambda:multidict.CIMultiDict(rows),K
    yield 'openpyxl','Workbook',Workbook,['Sheet']
    yield 'fontTools','TTFont',TTFont,['GlyphOrder']
    yield 'babel','Locale',lambda:Locale('en'),['en']
def dump(o):return pickle.dumps(o,protocol=5)
def inspect_all():
    cases=[];reports=[]
    for package,name,builder,keys in panel():
        for method in ('__getitem__','__contains__'):
            item=name+'.'+method
            row=dict(package=package,version=md.version(package),name=item,stage='construct',source='',rule='',features='',status='')
            reports.append(row)
            try:
                obj=builder();cls=type(obj)
                row['stage']='binding'
                fn=inspect.getattr_static(cls,method)
                row['source']=hashlib.sha256(inspect.getsource(fn).encode()).hexdigest()
                row['stage']='grammar'
                for level in range(6):
                    try:p=compile_plan(cls,method,level);break
                    except Exception:
                        if level==5:raise
                row['rule']=level;row['features']='|'.join(p[2])
                row['stage']='layout'
                require(len(keys)>=32 and cls.__new__==object.__new__)
                pre=dump(vars(obj));key=keys[0]
                row['stage']='return'
                ans=getattr(obj,method)(key);require(type(ans) in (int,float,str,bytes,bool,type(None)))
                require(pre==dump(vars(obj)))
                row['stage']='projection'
                for sub in [vars(obj),{f:vars(obj)[f] for f in p[1]},project(obj,p,key,set())]:
                    v=object.__new__(cls);vars(v).update(pickle.loads(dump(sub)))
                    require(getattr(v,method)(key)==ans)
                row.update(stage='admitted',status='ok')
                cases.append((package,item,method,obj,keys,p))
            except Exception as e:row['status']=type(e).__name__+' '+str(e)[:45]
    with (D/'inventory.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,list(reports[0]));w.writeheader();w.writerows(reports)
    print('admitted',[q[1] for q in cases],flush=True)
    return cases
def serve(port,nonce):
    psutil.Process().cpu_affinity([22])
    list(panel())
    with socket.create_connection(('127.0.0.1',port),timeout=120) as s:
        s.sendall(nonce);s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        while True:
            data,_=recv(s)
            if data is None:return
            header,items,k=data
            if header:
                cls,name=header;o=object.__new__(cls);vars(o).update(items)
            else:
                for key,v in items.items():vars(o)[key].update(v)
            send(s,getattr(o,name)(k))
def timed(s,cases):
    with (D/'library.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('package name seed rep order arm trace ns setup up down calls passed'.split())
        for seed in range(4101,4121):
            rng=random.Random(seed)
            for package,item,name,obj,keys,p in cases:
                queries=rng.sample(keys,32);ans=[getattr(obj,name)(k) for k in queries]
                ident=hashlib.sha256(repr(queries).encode()).hexdigest()
                for rep in range(3):
                    modes=['Full','Fields','Auto','Reuse','Local'];rng.shuffle(modes)
                    for order,arm in enumerate(modes):
                        start=ns();plan=compile_plan(type(obj),name) if arm in ('Auto','Fields') else p
                        seen=set();setup=ns()-start;elapsed=up=down=correct=0
                        for i,k in enumerate(queries):
                            t=ns()
                            if arm=='Local':v=getattr(obj,name)(k)
                            else:
                                header=(type(obj),name) if i==0 else None
                                if arm in ('Reuse','Auto'):data=project(obj,plan,k,seen)
                                elif i:data={}
                                else:data=vars(obj) if arm=='Full' else {a:vars(obj)[a] for a in plan[1]}
                                up+=send(s,(header,data,k));v,n=recv(s);down+=n
                            elapsed+=ns()-t
                            correct+=int(type(v)==type(ans[i]) and v==ans[i])
                        w.writerow([package,item,seed,rep,order,arm,ident,elapsed,setup,up,down,len(queries),correct])
                        assert correct==len(queries)
            f.flush();print(seed,flush=True)
if __name__=='__main__':
    cases=inspect_all()
    if 'inventory' not in sys.argv:
        assert cases
        psutil.Process().cpu_affinity([20])
        nonce=secrets.token_bytes(24)
        with socket.socket() as l:
            l.bind(('127.0.0.1',0));l.listen(1);l.settimeout(180)
            proc=mp.Process(target=serve,args=(l.getsockname()[1],nonce));proc.start()
            try:
                s,_=l.accept()
                with s:
                    s.settimeout(120);s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                    assert read(s,len(nonce))==nonce
                    timed(s,cases);send(s,None)
            finally:
                proc.join(10)
                if proc.is_alive():proc.terminate();proc.join()
            assert proc.exitcode==0


