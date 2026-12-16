"""Independent run with cross-process timestamps and a 1 Gb/s serial wait.
The Windows perf_counter_ns clock uses a machine-wide QPC time base.
"""
from meter6 import *
ARMS=('Auto','View','Local','Auto1G','View1G')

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
        trace=[]
        while True:
            h,n=HDR.unpack(m.readn(s,8))
            meta=pickle.loads(m.readn(s,h))
            if meta is None:
                ch.send(trace)
                return
            args,fetch,mode,audit,last=meta
            assert not audit and mode in ARMS[:2]
            view=mode=='View'
            buf=read_payload(s,n,view)
            arrived=clock()
            if n:
                assert model is None
                model=decode(buf,view)
                del buf
            t=clock()
            identity=m.update(model,args)
            trained=clock()
            kernel=trained-t
            parts=encode(model,view) if fetch else ()
            head=frame((identity,kernel,'',None),parts)
            ready=clock()
            s.sendall(head)
            replied=clock()
            for b in parts:s.sendall(b)
            complete=clock()
            if parts:del b
            del parts,head
            trace.append(dict(arm=mode,initial=n,arrived=arrived,started=t,trained=trained,ready=ready,
                              replied=replied,complete=complete,kernel_ns=kernel,fetch=int(fetch),last=int(last)))
            if last:model=None

def session(sock,pack,seed,repeat,position,mode,ref,units,audit=False):
    tag=mode
    paced=tag.endswith("1G")
    mode=tag.removesuffix("1G")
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
        local=goal=wall_wait=0
        if mode=='Local':
            digest,delta="",None
            n=first_size=up=dn=0
            prev=clock()
            identity=m.update(model,args)
            kernel=clock()-prev
            t6=clock()
            local=t6-t1
            t2=t3=t4=t5=t5a=t1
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
            if paced:
                goal=1_000_000+8*(up+dn)
                time.sleep(goal/1e9)
            t5a=clock()
            wall_wait=t5a-t5 if paced else 0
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
        rows.append(dict(method=method,seed=seed,repeat=repeat,position=position,arm=tag,units=units,step=j+1,
              peak=largest,probe=int(pred is not None),fetch=int(fetch),upload=up,download=dn,
              first_estimator=first_size,model_payload=n,setup_ns=setup if j==0 else 0,
              decision_ns=t1-t,encode_ns=t2-t1,send_ns=t3-t2,header_ns=t4-t3,receive_ns=t5-t4,
              decode_ns=t6-t5-local-wall_wait,local_ns=local,predict_ns=t7-t6,elapsed_ns=t7-t,kernel_ns=kernel,
              sent=t3 if mode!='Local' else 0,got_head=t4 if mode!='Local' else 0,
              got_body=t5 if mode!='Local' else 0,goal_ns=goal,wait_ns=wall_wait,
              cpu_ns=spent+(prepcpu if j==0 else 0),identity=int(identity),pred_sha=predhash,state_sha=state))
    return rows

def bench(method,units,client,other,pilot):
    me=m.psutil.Process()
    me.cpu_affinity([client])
    folder=H/('pilot-clock' if pilot else 'clock')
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
    # Warm the two wire paths and local training on a separate copy.
    for i,tag in enumerate(ARMS[:3]):
        session(s,inp[seeds[0]],seeds[0],-1,i,tag,refs[method,seeds[0]],units,True)
    limit=bind_cap(client,units)
    before=calibrate(1.0 if pilot else 3.0)
    meta=dict(units=limit,method=method,seeds=seeds,arms=ARMS,client=me.cpu_affinity(),worker=peer.cpu_affinity(),
        logicals=m.psutil.cpu_count(),before=before,sklearn=m.sklearn.__version__,numpy=m.np.__version__,
        scipy=m.scipy.__version__,python=sys.version,sha256=m.CHECKSUM,
        versions={str(f.relative_to(BASE).as_posix()):hashlib.sha256(f.read_bytes()).hexdigest()
            for f in [V4/'mutable.py',V4/'news_data.py',V5/'library'/'meter.py',V5/'caps.py',H/'meter6.py',H/'clock6.py']},
        pools=[{k:v for k,v in p.items() if k in ('user_api','internal_api','num_threads','version')} for p in m.threadpoolctl.threadpool_info()])
    assert all(p['num_threads']==1 for p in meta['pools'])
    assert me.cpu_affinity()==[client] and peer.cpu_affinity()==[other] and limit==units
    print(name,before,flush=True)
    outfile=folder/(name+'.json');outfile.write_text(json.dumps(meta,indent=2))
    def run():
        for rep in range(1 if pilot else 3):
            seq=list(seeds);random.Random(f'v6clock-{method}-{rep}').shuffle(seq)
            for k in seq:
                arms=list(ARMS)
                random.Random(f'v6clock-{method}-{rep}-{k}').shuffle(arms)
                for pos,tag in enumerate(arms):
                    data=session(s,inp[k],k,rep,pos,tag,refs[method,k],units)
                    print(name,k,rep,tag,round(sum(r['elapsed_ns']+r['setup_ns'] for r in data)/1e6,1),flush=True)
                    yield data
    with s,(folder/(name+'.csv')).open('w',newline='') as dst:
        write(dst,run())
        meta['after']=calibrate(1.0 if pilot else 3.0)
        outfile.write_text(json.dumps(meta,indent=2))
        m.transmit(s,None)
    assert ch.poll(120)
    trace=ch.recv()
    remote=trace[32:]
    assert len(remote)==len(seeds)*(1 if pilot else 3)*4*16
    with (folder/(name+'-server.csv')).open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=remote[0])
        wr.writeheader()
        wr.writerows(remote)
    proc.join(30)
    assert proc.exitcode==0

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('method',choices=m.METHODS);p.add_argument('units',type=int)
    p.add_argument('client',type=int);p.add_argument('worker',type=int)
    p.add_argument('--pilot',action='store_true')
    a=p.parse_args()
    bench(a.method,a.units,a.client,a.worker,a.pilot)
