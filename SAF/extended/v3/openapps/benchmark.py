"""Loopback benchmark of original package methods and a read-only plan adapter."""
from __future__ import annotations
import os, time, socket, pickle, hashlib, contextlib, struct, multiprocessing as mp
import csv, inspect, json, random, traceback, importlib.metadata as md, platform, sys, statistics
from collections import defaultdict, Counter
from queries import HERE, SEEDS, N, streams, analyze, records, PACKAGES, ARCHIVES, np

VARIANTS=('Full','Fields','Plan','FullCached','FieldsCached','PlanCached')
def dump(obj):
    return pickle.dumps(obj,protocol=5)
def digest(obj):
    return hashlib.sha256(dump(obj)).digest()
def project(o,rs,known):
    """One level of field indexing, with conservative deeper path projection."""
    changes=[]; pending=set()
    for path,mode in rs:
        assert mode in ('r','k','m')
        attr=path[0][1]
        value=getattr(o,attr)
        if path[0][0]!='a':raise ValueError('non-attribute')
        if (attr,None) in known:continue
        if len(path)==1 and not (mode=='m' and isinstance(value,np.ndarray)):
            changes.append(('attr',attr,None,None,None,value))
            pending.add((attr,None))
            continue
        if isinstance(value,np.ndarray):kind,info='array',(value.shape,value.dtype)
        elif isinstance(value,dict):kind,info='dict',type(value)
        elif isinstance(value,list):kind,info='list',len(value)
        else:raise TypeError(type(value))
        if len(path)==1:
            if (attr,b'm') not in known and (attr,b'm') not in pending:
                changes.append(('meta',attr,info,None,None,None));pending.add((attr,b'm'))
            continue
        if path[1][0]!='s':raise ValueError('non-index')
        key=path[1][1]
        token=(attr,dump(key))
        if token in known or token in pending:continue
        found=not isinstance(value,dict) or key in value
        changes.append((kind,attr,info,key,found,value[key] if found else None))
        pending.add(token)
    known.update(pending)
    return ('patch',type(o),changes)

def request(variant,o,a,args,seen):
    cached=variant.endswith('Cached')
    if cached and 'full' in seen:return ('hit',None,None),'full-cache'
    def full(reason):
        if cached:seen.add('full')
        return ('full',None,o),reason
    if variant.startswith('Full'):return full('full')
    if a.fallback or a.write_fields:return full('unsupported')
    if variant.startswith('Fields'):
        attrs=a.read_fields | a.write_fields
        if not attrs or a.root_read or any(callable(getattr(o,f,None)) or not hasattr(o,f) for f in attrs):
            return full('root-or-method')
        rs=[((('a',f),),'r') for f in sorted(attrs)]
    else:
        if a.while_loop:return full('while')
        try:rs=records(a,o,args)
        except Exception as e:return full('plan-'+type(e).__name__)
    if not rs or any(not p or m not in ('r','m','k') for p,m in rs):return full('root')
    try:return project(o,rs,seen if cached else set()),'selected'
    except Exception as e:return full('project-'+type(e).__name__)

def reconstruct(snapshot,prior):
    kind,cls,data=snapshot
    if kind=='full':return data
    if kind=='hit':return prior
    if prior is None:prior=object.__new__(cls)
    for op,attr,info,key,found,item in data:
        if op=='attr':
            object.__setattr__(prior,attr,item); continue
        if not isinstance(getattr(prior,attr,None),(dict,list,np.ndarray)):
            if op in ('meta','array'):value=np.zeros(*info)
            elif op=='dict':value=info()
            elif op=='list':value=[None]*info
            object.__setattr__(prior,attr,value)
        if found:getattr(prior,attr)[key]=item
    return prior

def check_equal(a,b):
    if type(a)!=type(b):return False
    if isinstance(a,np.ndarray):return a.dtype==b.dtype and np.array_equal(a,b,equal_nan=True)
    if isinstance(a,(tuple,list)):return len(a)==len(b) and all(check_equal(i,j) for i,j in zip(a,b))
    return bool(a==b)

def recvn(s,n):
    chunks=bytearray(n);view=memoryview(chunks)
    while view:
        k=s.recv_into(view)
        if not k:raise EOFError
        view=view[k:]
    return chunks
def sendpkt(s,obj):
    data=dump(obj);s.sendall(struct.pack('!Q',len(data))+data)
    return 8+len(data)
def receive(s):
    n=struct.unpack('!Q',recvn(s,8))[0]
    return pickle.loads(recvn(s,n)),8+n

def serve(s,control):
    try:
        cache={}
        while True:
            req,_=receive(s)
            if req is None:break
            try:
                code,reset,name,args,snapshot=req
                variant=VARIANTS[code]
                if reset:cache={}
                receiver=reconstruct(snapshot,cache.get(variant))
                answer=getattr(receiver,name)(*args)
                if variant.endswith('Cached'):cache[variant]=receiver
                sendpkt(s,(True,answer))
            except Exception:
                sendpkt(s,(False,traceback.format_exc()))
    finally:
        s.close()
        control.close()

@contextlib.contextmanager
def connection():
    # Establish the pair within this process, then pass the worker endpoint by handle.
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen(1)
        client=socket.create_connection(listener.getsockname(),timeout=60)
        worker,_=listener.accept()
        assert client.getsockname()==worker.getpeername()
    for s in (client,worker):s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    ctx=mp.get_context('spawn')
    parent,child=ctx.Pipe()
    proc=ctx.Process(target=serve,args=(worker,child))
    proc.start();worker.close();child.close()
    try:yield client,proc.pid
    finally:
        with contextlib.suppress(Exception):sendpkt(client,None)
        client.close();parent.close();proc.join(timeout=5)
        if proc.is_alive():proc.terminate();proc.join()

def check_digest(o):
    # Pandas' ArrayManager cannot be pickled without axes on a projected receiver.
    if type(o).__name__=='ArrayManager':
        return digest((o.arrays,getattr(o,'_axes',None)))
    return digest(o)

def probe(o,name,a,args,answer):
    """Raw plan, intentionally without loop or exception fallback, for diagnosis."""
    try:
        rs=records(a,o,args)
        if any(not p for p,_ in rs):return "explicit-root"
        q=project(o,rs,set())
        test=reconstruct(pickle.loads(dump(q)),None)
        y=getattr(test,name)(*args)
        return 'match' if check_equal(answer,y) else 'wrong'
    except Exception as e:
        return type(e).__name__+': '+str(e)[:120]

def case(s,wpid,seed,o,name,qs,src):
    a=analyze(o,name)
    label=type(o).__qualname__+'.'+name
    projectname=type(o).__module__.split('.')[0]
    base=dict(project=projectname,receiver_method=label,defined=a.func.__module__+'.'+a.func.__qualname__,data=src,seed=seed,
              client=os.getpid(),worker=wpid)
    order=random.Random(f'{seed}.{label}')
    known=defaultdict(set); audit={}; rows=[]
    # Resolve imports and warm computation with one complete receiver. Clear cache for timing.
    sendpkt(s,(0,True,name,qs[0],('full',None,o)))
    (ok,y),_=receive(s)
    if not ok:raise RuntimeError(y)
    expected=getattr(o,name)(*qs[0])
    assert check_equal(y,expected),label
    before=check_digest(o)
    raw=probe(o,name,a,qs[0],expected)
    desc=dict(**base,compile_us=round(a.analysis_time*1e6,2),initial_size=len(dump(o)),raw_probe=raw,source_file="/".join(__import__("pathlib").Path(inspect.getsourcefile(a.func)).parts[-len(a.func.__module__.split(".")):]),source_line=inspect.getsourcelines(a.func)[1],source_hash=hashlib.sha256(inspect.getsource(a.func).encode()).hexdigest(),plan=a.plan_src)
    for i,args in enumerate(qs):
        expected=getattr(o,name)(*args)
        variants=list(VARIANTS);order.shuffle(variants)
        for j,v in enumerate(variants):
            start=time.perf_counter_ns()
            packet,reason=request(v,o,a,args,known[v])
            up=sendpkt(s,(VARIANTS.index(v),i==0 and j==0,name,args,packet))
            (ok,y),down=receive(s)
            elapsed=(time.perf_counter_ns()-start)/1e3
            if not ok:raise RuntimeError(y)
            same=check_equal(y,expected)
            # An untimed mirror replay checks that each projected receiver remains read-only.
            copy=reconstruct(pickle.loads(dump(packet)),audit.get(v))
            saved=check_digest(copy)
            again=getattr(copy,name)(*pickle.loads(dump(args)))
            unchanged=saved==check_digest(copy)
            if v.endswith('Cached'):audit[v]=copy
            assert unchanged and check_equal(again,expected) and same,(label,v,reason,i,unchanged)
            rows.append(dict(**base,call=i,order=j,variant=v,route=reason,up=up,down=down,us=round(elapsed,2),match=int(same),read_only=int(unchanged)))
        assert before==check_digest(o),label
    print(seed,label,Counter(r['route'] for r in rows if r['variant']=='Plan'),raw,flush=True)
    return rows,desc

def writecsv(path,rows):
    with path.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def run(seed,pilot=False):
    rows=[]; details=[]
    with connection() as (s,wpid):
        for o,n,qs,src in streams(seed):
            try:
                results,desc=case(s,wpid,seed,o,n,qs[:3] if pilot else qs,src)
                rows.extend(results);details.append(desc)
            except Exception:
                print('ERROR',type(o),n,flush=True)
                traceback.print_exc()
                if not pilot:raise
    if not pilot:
        writecsv(HERE/f'traces-{seed}.csv',rows)
        (HERE/f'plans-{seed}.json').write_text(json.dumps(details,indent=1),encoding='utf8')
if __name__=='__main__':
    if 'pilot' in sys.argv:run(SEEDS[0],True)
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(2) as pool:list(pool.map(run,SEEDS))
        metadata=dict(versions={pkg:md.version(pkg) for pkg in [*PACKAGES.values(),'threadpoolctl','openpyxl']},python=sys.version,platform=platform.platform(),
          sha256={name:hashlib.sha256(p.read_bytes()).hexdigest() for name,p in ARCHIVES.items()},seeds=SEEDS,calls=N)
        (HERE/'environment.json').write_text(json.dumps(metadata,indent=1),encoding='utf8')





