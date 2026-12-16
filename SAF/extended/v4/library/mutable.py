"""Mutable, unmodified scikit-learn methods over a persistent TCP connection.
Only use the loopback service with its own trusted client. Run in an isolated environment.
"""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
if (ROOT/'localdeps').is_dir():
    sys.path.insert(0,str(ROOT/'localdeps'))
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[key]='1'
import hashlib,inspect,ast,textwrap,random,socket,struct,json,pickle,csv,multiprocessing as mp,platform,io
from time import perf_counter_ns as now
import psutil
import sklearn,scipy,numpy as np,threadpoolctl
from sklearn.linear_model import SGDClassifier
from sklearn.cluster import MiniBatchKMeans
from news_data import data,CHECKSUM,URL

SEEDS=(11,23,37,53,71)
L=16
B=256
R=3
METHODS=['SGDClassifier','MiniBatchKMeans']
MODES=('Local','Eager','Delta','Auto','Hand')
PAGE=4096
def local_callback(model,probe,largest,threshold):
    if largest >= threshold:
        return model.predict(probe)
    return None

def plan(fn):
    """Recognize one pure conditional use. Unrecognized code must synchronize."""
    always=lambda largest,threshold: True
    f=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    if not (type(f) is ast.FunctionDef and not f.decorator_list and
            [a.arg for a in f.args.args]==['model','probe','largest','threshold'] and
            len(f.body)==2 and type(f.body[0]) is ast.If and not f.body[0].orelse and
            ast.dump(f.body[1])==ast.dump(ast.parse('return None').body[0])):
        return always
    target=f.body[0]
    if (len(target.body)!=1 or ast.dump(target.body[0])!=ast.dump(ast.parse('return model.predict(probe)').body[0])):
        return always
    ok=(ast.Name,ast.Load,ast.Constant,ast.Compare,ast.Gt,ast.GtE,ast.Eq,ast.Lt,ast.LtE)
    for node in ast.walk(target.test):
        if type(node) not in ok: return always
        if type(node) is ast.Name and node.id not in ('largest','threshold'): return always
        if type(node) is ast.Constant and type(node.value) is not int: return always
    check=ast.parse('lambda largest,threshold: True',mode='eval')
    check.body.body=target.test
    return eval(compile(check,'<local-plan>','eval'),{'__builtins__':{}})

def mkmodel(method,seed,first):
    if method=='SGDClassifier':
        return SGDClassifier(random_state=seed,n_jobs=1).partial_fit(first[0],first[1],classes=np.arange(20))
    return MiniBatchKMeans(n_clusters=20,n_init=1,batch_size=B,random_state=seed).partial_fit(first[0])

def update(model,args):
    result=model.partial_fit(*args)
    return result is model

def pack(o):
    return pickle.dumps(o,protocol=5)
def digest(o):
    if isinstance(o,(SGDClassifier,MiniBatchKMeans)):
        # Persistent IDs can change pickle's *cross-attribute* memo table.
        # Hash each public and private attribute independently, plus aliases.
        items=sorted(vars(o).items())
        arrays=[(k,v) for k,v in items if isinstance(v,np.ndarray)]
        shared=[(a,b) for a,x in arrays for b,y in arrays if a<b and np.shares_memory(x,y)]
        return hashlib.sha256(pack((type(o).__name__,[(k,digest(v)) for k,v in items],shared))).hexdigest()
    return hashlib.sha256(pack(o)).hexdigest()
def matrix(model):
    return model.coef_ if isinstance(model,SGDClassifier) else model.cluster_centers_

# App-specific strong eager control: transport all metadata but only changed
# 4 KiB regions of the single large parameter matrix. Compare exact bytes.
def frame_delta(model,previous):
    a=matrix(model)
    assert a.flags.c_contiguous and previous.flags.c_contiguous and a.shape==previous.shape
    source=a.view('u1').reshape(-1)
    old=previous.view('u1').reshape(-1)
    n=len(source)//PAGE
    selected=np.flatnonzero((source[:n*PAGE]!=old[:n*PAGE]).reshape(n,PAGE).any(axis=1)).astype('<u4')
    tail=bytes(source[n*PAGE:]) if not np.array_equal(source[n*PAGE:],old[n*PAGE:]) else b''
    # Avoid a gather for the dense case.
    if len(selected)==n:
        payload=source[:n*PAGE]
    else:
        payload=source[:n*PAGE].reshape(n,PAGE)[selected]
    dest=io.BytesIO()
    enc=pickle.Pickler(dest,protocol=5)
    enc.persistent_id=lambda x: 'matrix' if x is a else None
    enc.dump(model)
    return (selected,tail,dest.getvalue()),payload

def apply_delta(model,desc,payload):
    selected,tail,metadata=desc
    a=matrix(model)
    raw=a.view('u1').reshape(-1)
    n=len(raw)//PAGE
    if len(selected)==n:
        raw[:n*PAGE]=np.frombuffer(payload,'u1')
    else:
        raw[:n*PAGE].reshape(n,PAGE)[selected]=np.frombuffer(payload,'u1').reshape(-1,PAGE)
    if tail:
        raw[n*PAGE:]=np.frombuffer(tail,'u1')
    dec=pickle.Unpickler(io.BytesIO(metadata))
    dec.persistent_load=lambda key:a
    return dec.load()

def transmit(s,meta,buffer=b''):
    p=pack(meta)
    ext=memoryview(buffer).cast('B') if memoryview(buffer).nbytes else b''
    s.sendall(struct.pack('!II',len(p),len(ext))+p)
    if len(ext): s.sendall(ext)
    return len(p)+len(ext)+8
def readn(s,n):
    m=bytearray(n)
    pos=0
    while pos<n:
        got=s.recv_into(memoryview(m)[pos:])
        if got==0: raise EOFError()
        pos+=got
    return m
def receive(s):
    a,b=struct.unpack('!II',readn(s,8))
    return pickle.loads(readn(s,a)),readn(s,b),8+a+b
def config(s):
    s.settimeout(120)
    s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)

def worker(channel,cpuid):
    psutil.Process().cpu_affinity([cpuid])
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen(1)
        channel.send(listener.getsockname())
        sock,_=listener.accept()
    config(sock)
    with sock:
        transmit(sock,None)
        model=None
        while True:
            request,start,_=receive(sock)
            if request is None: return
            args,read,mode,audit,last=request
            if start:
                model=pickle.loads(start)
            del start
            previous=matrix(model).copy() if mode=='Delta' else None
            t=now()
            identity=update(model,args)
            runtime=now()-t
            full_hash=digest(model) if audit else ''
            delta=None
            if mode=='Delta':
                delta,out=frame_delta(model,previous)
            else:
                out=pack(model) if read else b''
            transmit(sock,(identity,runtime,full_hash,delta),out)
            del previous,out,delta
            if last: model=None

def prepare(x,y,seed,method):
    index=np.random.default_rng(seed).permutation(len(y))
    first=index[:B]
    initial=mkmodel(method,seed,(x[first],y[first]))
    probe=x[index[-64:]]
    batches=[]
    for k in range(1,L+1):
        ix=index[k*B:(k+1)*B]
        sparse=x[ix]
        arg=(sparse,y[ix]) if method=='SGDClassifier' else (sparse,)
        batches.append((arg,y[ix]))
    return initial,batches,probe

def session(sock,start,batches,probe,method,seed,threshold,repeat,order,mode,ref):
    # Input estimator and already sliced batches exist on the caller. Every
    # protocol starts with the same independent copy, and an empty worker.
    model=pickle.loads(start)
    audit=repeat<0
    rows=[]
    t=now()
    if mode=='Auto':
        sync=plan(local_callback)
    elif mode=='Hand':
        sync=lambda largest,threshold: largest>=threshold
    else:
        sync=lambda largest,threshold: True
    prep=now()-t
    for j,(args,y) in enumerate(batches):
        last=j==len(batches)-1
        t=now()
        largest=int(np.bincount(y,minlength=20).max())
        fetch=sync(largest,threshold) or last
        if mode=='Local':
            t1=now()
            identity=update(model,args)
            kernel=now()-t1
            up=dn=initial_bytes=0
            remote_hash=''
        else:
            sent=pack(model) if j==0 else b''
            initial_bytes=len(sent)
            up=transmit(sock,(args,fetch,mode,audit,last),sent)
            del sent
            (identity,kernel,remote_hash,delta),payload,dn=receive(sock)
            if fetch:
                if mode=='Delta':
                    model=apply_delta(model,delta,payload)
                else:
                    model=pickle.loads(payload)
            else:
                assert not payload
            del payload,delta
        prediction=local_callback(model,probe,largest,threshold)
        elapsed=now()-t
        # Assertions, state digests and result logging are outside the timer.
        # The worker only computes digests on a separate untimed audit replay.
        pred_hash=digest(prediction)
        check_hash=digest(model) if last or (audit and fetch) else ''
        if mode=='Local':
            if audit: ref.append((check_hash,pred_hash))
            remote_hash=check_hash if audit else ''
        rh,ph=ref[j]
        ok=identity and pred_hash==ph and (not audit or remote_hash==rh) and (not check_hash or check_hash==rh)
        if not ok:
            raise AssertionError((mode,method,seed,j,identity,pred_hash==ph,check_hash==rh,remote_hash==rh))
        rows.append(dict(method=method,seed=seed,threshold=threshold,repeat=repeat,position=order,mode=mode,step=j+1,
                 peak=largest,probe=int(prediction is not None),state_available=int(fetch),
                 setup_ns=prep if j==0 else 0,elapsed_ns=elapsed,kernel_ns=kernel,upload=up,download=dn,
                 first_estimator=initial_bytes,self_return=int(identity),ok=int(ok),prediction_sha=pred_hash,
                 remote_sha=remote_hash,client_sha=check_hash))
    return rows

def run(pilot=False):
    here=ROOT/('pilot' if pilot else 'results')
    here.mkdir(exist_ok=True)
    cpu=int(os.environ.get('MUTABLE_CLIENT_CPU','20'))
    other=int(os.environ.get('MUTABLE_WORKER_CPU','22'))
    psutil.Process().cpu_affinity([cpu])
    x,y=data()
    rng=random.Random(8765)
    manifest={'sklearn':sklearn.__version__,'python':sys.version,'os':platform.platform(),'scipy':scipy.__version__,
              'numpy':np.__version__,'threadpoolctl':threadpoolctl.__version__,'pools':threadpoolctl.threadpool_info(),
              'cpu':[cpu,other],'L':L,'B':B,'seeds':SEEDS,'url':URL,'sha256':CHECKSUM,'R':R,'shape':x.shape,
              'sources':{k.__name__:hashlib.sha256(inspect.getsource(k.partial_fit).encode()).hexdigest() for k in [MiniBatchKMeans,SGDClassifier]}}
    (here/'manifest.json').write_text(json.dumps(manifest,indent=2))
    ch,other_ch=mp.Pipe()
    cp=mp.Process(target=worker,args=(other_ch,other),daemon=True)
    cp.start()
    assert ch.poll(120),'worker timeout'
    sock=socket.create_connection(ch.recv(),timeout=120)
    config(sock)
    receive(sock)
    with sock, (here/'calls.csv').open('w',newline='') as dst:
        writer=None
        for seed in (SEEDS[:1] if pilot else SEEDS):
            for method in METHODS:
                initial,batches,probe=prepare(x,y,seed,method)
                start=pack(initial)
                print(method,seed,len(start))
                for threshold in ([22,0] if not pilot else [22]):
                    ref=[]
                    for repeat in range(-1,1 if pilot else R):
                        modes=list(MODES)
                        if repeat>=0:rng.shuffle(modes)
                        for pos,mode in enumerate(modes):
                            out=session(sock,start,batches,probe,method,seed,threshold,repeat,pos,mode,ref)
                            if writer is None:
                                writer=csv.DictWriter(dst,fieldnames=out[0])
                                writer.writeheader()
                            writer.writerows(out);dst.flush()
                            if repeat==0:
                                print(threshold,mode,'ms',round(sum(v['elapsed_ns']+v['setup_ns'] for v in out)/1e6,1),
                                      'MB',round(sum(v['upload']+v['download'] for v in out)/1e6,1),'probes',sum(v['probe'] for v in out))
        transmit(sock,None)
    cp.join(15)
    assert cp.exitcode==0
if __name__=='__main__':
    run('--pilot' in sys.argv)

