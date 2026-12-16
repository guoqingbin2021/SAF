"""Endpoint timings for V5 Auto and a protocol-5 external matrix.

Only run with trusted local peers. Additional frame checks run outside the timer.
"""
import argparse,sys,time,os,random,hashlib,struct,socket,csv,json,pickle,multiprocessing as mp
from pathlib import Path
from time import perf_counter_ns as clock,process_time_ns as cpu
H=Path(__file__).resolve().parent
BASE=H.parents[1]
V4=BASE/'v4'/'library'
V5=BASE/'v5'
sys.path[:0]=[str(V4),str(V5),str(V5/'library')]
import mutable as m
from caps import bind_cap,calibrate
from meter import load_reference
THRESHOLD=22
ARMS=('Auto','View','Local')
U32=struct.Struct('!I')
HDR=struct.Struct('!II')
def encode(o,view):
    if not view:
        return (m.pack(o),)
    buffers=[]
    def external(b):
        r=b.raw()
        if len(r)<1<<20:return True
        buffers.append(r)
        return False
    meta=pickle.dumps(o,protocol=5,buffer_callback=external)
    assert len(buffers)==1 and len(buffers[0])==m.matrix(o).nbytes
    # The large, writable array occupies offset zero, then metadata and a size trailer.
    return (buffers[0],meta,U32.pack(len(meta)))

def decode(payload,view):
    if not view:return pickle.loads(payload)
    b=memoryview(payload).cast('B')
    n=len(b)-4-U32.unpack(b[-4:])[0]
    assert n>0
    o=pickle.loads(b[n:-4],buffers=[b[:n]])
    a=m.matrix(o)
    assert a.flags.c_contiguous and a.flags.writeable and a.nbytes==n
    assert a.ctypes.data==m.np.frombuffer(b,dtype='u1').ctypes.data
    return o

def frame(meta,buffers):
    raw=m.pack(meta)
    return HDR.pack(len(raw),sum(map(len,buffers)))+raw
def send(s,header,buffers):
    s.sendall(header)
    for b in buffers:s.sendall(b)
def read_payload(s,n,view):
    if not view or not n:return m.readn(s,n)
    p=m.np.empty(n,dtype='u1')
    raw=memoryview(p)
    j=0
    while j<n:
        k=s.recv_into(raw[j:])
        if k==0:raise EOFError
        j+=k
    return p

def server(ch,other,key):
    m.psutil.Process().cpu_affinity([other])
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen(1)
        ch.send(listener.getsockname())
        s,_=listener.accept()
    with s:
        m.config(s)
        if m.readn(s,len(key))!=key:raise RuntimeError('local peer')
        s.sendall(b'K')
        model=None
        while True:
            h,n=HDR.unpack(m.readn(s,8))
            meta=pickle.loads(m.readn(s,h))
            if meta is None:return
            args,fetch,mode,audit,last=meta
            assert not audit and mode in ARMS[:2]
            view=mode=='View'
            if n:
                assert model is None
                buf=read_payload(s,n,view)
                model=decode(buf,view)
                del buf
            t=clock()
            identity=m.update(model,args)
            kernel=clock()-t
            parts=encode(model,view) if fetch else ()
            send(s,frame((identity,kernel,'',None),parts),parts)
            del parts
            if last:model=None

def session(sock,pack,seed,repeat,position,mode,ref,units,audit=False):
    start,batches,probe,method=pack
    model=pickle.loads(start)
    view=mode=='View'
    rows=[]
    c0=cpu()
    t=clock()
    sync=m.plan(m.local_callback) if mode!='Local' else (lambda peak,t:True)
    setup=clock()-t
    prepcpu=cpu()-c0
    for j,(args,y) in enumerate(batches):
        last=j==len(batches)-1
        c0=cpu()
        t=clock()
        largest=int(m.np.bincount(y,minlength=20).max())
        fetch=sync(largest,THRESHOLD) or last
        t1=clock()
        local=0
        if mode=='Local':
            digest,delta="",None
            n=first_size=up=dn=0
            prev=clock()
            identity=m.update(model,args)
            kernel=clock()-prev
            t6=clock()
            local=t6-t1
            t2=t3=t4=t5=t1
        else:
            sendbufs=encode(model,view) if j==0 else ()
            first_size=sum(map(len,sendbufs))
            header=frame((args,fetch,mode,False,last),sendbufs)
            up=len(header)+first_size
            t2=clock()
            send(sock,header,sendbufs)
            del header,sendbufs
            t3=clock()
            h,n=HDR.unpack(m.readn(sock,8))
            t4=clock()
            response=m.readn(sock,h)
            payload=read_payload(sock,n,view)
            dn=8+h+n
            t5=clock()
            identity,kernel,digest,delta=pickle.loads(response)
            if fetch:
                model=decode(payload,view)
            else:
                assert n==0
            del payload,response
            t6=clock()
        pred=m.local_callback(model,probe,largest,THRESHOLD)
        t7=clock()
        spent=cpu()-c0
        rh,ph=ref[j]
        predhash=m.digest(pred)
        state=m.digest(model) if (last or audit and fetch) else ''
        assert not digest and delta is None and identity and predhash==ph and (not state or state==rh)
        rows.append(dict(method=method,seed=seed,repeat=repeat,position=position,arm=mode,units=units,step=j+1,
              peak=largest,probe=int(pred is not None),fetch=int(fetch),upload=up,download=dn,
              first_estimator=first_size,model_payload=n,setup_ns=setup if j==0 else 0,
              decision_ns=t1-t,encode_ns=t2-t1,send_ns=t3-t2,header_ns=t4-t3,receive_ns=t5-t4,
              decode_ns=t6-t5-local,local_ns=local,predict_ns=t7-t6,elapsed_ns=t7-t,kernel_ns=kernel,
              cpu_ns=spent+(prepcpu if j==0 else 0),identity=int(identity),pred_sha=predhash,state_sha=state))
    return rows

def bench(method,units,client,other,pilot):
    me=m.psutil.Process()
    me.cpu_affinity([client])
    folder=H/('pilot' if pilot else 'results')
    folder.mkdir(exist_ok=True)
    name=f'{method}-{units}'
    seeds=m.SEEDS[:1] if pilot else m.SEEDS
    refs=load_reference()
    assert (V4/'20news-bydate.tar.gz').is_file(),'Prepare the original archive before launching both processes'
    x,y=m.data()
    inp={}
    for seed in seeds:
        ob,batches,probe=m.prepare(x,y,seed,method)
        inp[seed]=(m.pack(ob),batches,probe,method)
    ch,to=mp.Pipe()
    key=os.urandom(32)
    proc=mp.Process(target=server,args=(to,other,key),daemon=True)
    proc.start()
    assert ch.poll(120)
    s=socket.create_connection(ch.recv(),timeout=120)
    m.config(s)
    s.sendall(key)
    assert m.readn(s,1)==b'K'
    peer=m.psutil.Process(proc.pid)
    assert peer.cpu_affinity()==[other]
    def write(dst,seq):
        writer=None
        for data in seq:
            if writer is None:
                writer=csv.DictWriter(dst,fieldnames=data[0]);writer.writeheader()
            writer.writerows(data);dst.flush()
    # Replay each arm and seed separately, including state digests on every materialized reply.
    with (folder/(name+'-audit.csv')).open('w',newline='') as dst:
        write(dst,(session(s,inp[k],k,-1,i,tag,refs[method,k],units,True)
                   for k in seeds for i,tag in enumerate(ARMS)))
    limit=bind_cap(client,units)
    before=calibrate(1.0 if pilot else 3.0)
    meta=dict(units=limit,method=method,seeds=seeds,arms=ARMS,client=me.cpu_affinity(),worker=peer.cpu_affinity(),
        logicals=m.psutil.cpu_count(),before=before,sklearn=m.sklearn.__version__,numpy=m.np.__version__,
        scipy=m.scipy.__version__,python=sys.version,sha256=m.CHECKSUM,
        versions={str(f.relative_to(BASE).as_posix()):hashlib.sha256(f.read_bytes()).hexdigest()
            for f in [V4/'mutable.py',V4/'news_data.py',V5/'library'/'meter.py',V5/'caps.py',H/'meter6.py']},
        pools=[{k:v for k,v in p.items() if k in ('user_api','internal_api','num_threads','version')} for p in m.threadpoolctl.threadpool_info()])
    assert all(p['num_threads']==1 for p in meta['pools'])
    assert me.cpu_affinity()==[client] and peer.cpu_affinity()==[other] and limit==units
    print(name,before,flush=True)
    outfile=folder/(name+'.json');outfile.write_text(json.dumps(meta,indent=2))
    def run():
        for rep in range(1 if pilot else 3):
            seq=list(seeds);random.Random(f'v6-{method}-{rep}').shuffle(seq)
            for k in seq:
                arms=list(ARMS)
                random.Random(f'v6-{method}-{rep}-{k}').shuffle(arms)
                for pos,tag in enumerate(arms):
                    data=session(s,inp[k],k,rep,pos,tag,refs[method,k],units)
                    print(name,k,rep,tag,round(sum(r['elapsed_ns']+r['setup_ns'] for r in data)/1e6,1),flush=True)
                    yield data
    with s,(folder/(name+'.csv')).open('w',newline='') as dst:
        write(dst,run())
        meta['after']=calibrate(1.0 if pilot else 3.0)
        outfile.write_text(json.dumps(meta,indent=2))
        m.transmit(s,None)
    proc.join(30)
    assert proc.exitcode==0

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('method',choices=m.METHODS);p.add_argument('units',type=int)
    p.add_argument('client',type=int);p.add_argument('worker',type=int)
    p.add_argument('--pilot',action='store_true')
    a=p.parse_args()
    bench(a.method,a.units,a.client,a.worker,a.pilot)
