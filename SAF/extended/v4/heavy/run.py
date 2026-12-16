"""Cold state, warm runtimes, paired trace. No packet pacing or assumed device factors."""
from kernel import *
import csv,random,socket,multiprocessing as mp,secrets,platform,json,gc
SEEDS=[11,23,37,53,71]
REPS=3
BASE=['Torch1','Jit1','Jit4','GPU','Dirty','DirtyDue','SAFnow','SAF','Hand']
# rows in the state, images per row, distinct rows touched, local preview period, sweeps / call
CASES={'reuse':(16,1024,2,4,48),'short':(16,1024,2,4,4),'deep':(16,1024,2,4,128),
       'inspect':(16,1024,2,1,48),'stream':(16,1024,16,4,48),'small':(16,64,2,4,48),
       'large':(32,1024,2,4,48)}
N=16
def digest(x):
    return hashlib.blake2b(memoryview(x).cast('B'),digest_size=16).hexdigest()
def into(conn,a):
    v=memoryview(a).cast('B')
    while len(v):
        n=conn.recv_into(v)
        if not n:raise EOFError()
        v=v[n:]
def push(conn,buf):
    conn.sendall(memoryview(buf).cast('B'))
def pin(cpus):
    psutil.Process().cpu_affinity(cpus)
    torch.set_num_threads(1)
    set_num_threads(4)
def warm():
    for b in (64,1024):
        for device in ('native','fused','cpu'):
            x=np.full(b*784,100,np.float32);solve(x,8,device)
def server(port,token):
    pin([8,9,10,11])
    with socket.create_connection(('127.0.0.1',port),timeout=240) as c:
        c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        c.sendall(token)
        warm()
        send_frame(c,'ready')
        while True:
            msg,_=receive_frame(c)
            if msg is None:break
            if msg=='retire':
                del worker
                send_frame(c,True);continue
            shape,reads,k,n,due,backend,audit=msg
            if shape is not None:
                worker=Inpaint(np.empty(shape,np.float32))
                if audit:worker.images.fill(np.nan)
                valid=set()
            for j in reads:
                into(c,worker.images[j]);valid.add(j)
            assert k in valid
            val=worker.update(k,n,backend)
            proof=digest(worker.images[k]) if audit else None
            send_frame(c,(val,proof))
            for j in due:
                assert j in valid
                push(c,worker.images[j])
def trace(raw,seed,case):
    rows,b,distinct,q,n=CASES[case]
    g=np.random.default_rng(seed)
    # Keep the first 16 groups identical between 49 and 98 MiB states.
    idx=g.permutation(len(raw))[:rows*b]
    a=raw[idx].astype('f4')
    a[:,6:22,6:22]=0
    keys=np.random.default_rng(seed+710).permutation(16)[:distinct].tolist()
    return a.reshape(rows,-1),np.repeat(keys,N//distinct).tolist()
def reference(a,keys,q,n):
    ob=Inpaint(a.copy())
    checks=[]
    for t,k in enumerate(keys):
        val=ob.update(k,n,'native')
        prev=ob.preview(k,t,q)
        checks.append((val,prev,digest(ob.images[k])))
    return checks,digest(ob.images)
def run(c,a,keys,ref,case,seed,rep,name,order,audit):
    rows,b,distinct,q,n=CASES[case]
    checks,expected=ref
    ob=Inpaint(a.copy())
    local={'Jit1':'native','Jit4':'native','Torch1':'cpu','GPU':'fused'}
    set_num_threads(1 if name=='Jit1' else 4)
    mode=local.get(name)
    auto=name.startswith('SAF')
    full=name in ('Dirty','DirtyDue')
    immediate=name in ('Dirty','SAFnow')
    backend='native' if name=='SAFcpu' else 'fused'
    calls=[]
    seen=set();pending=set()
    start=ns()
    plan=Planner(ob) if auto else None
    setup=ns()-start
    for t,k in enumerate(keys):
        up=down=choose=0;proof=None
        stamp=ns()
        if mode is not None:
            val=ob.update(k,n,mode)
        else:
            if auto:
                reads,writes,want=plan.choose(k,t,q,n,backend)
            else:
                reads={k};writes={k};want={k} if (t+1)%q==0 else set()
            if full and t==0:reads=set(range(rows))
            upload=tuple(sorted(reads-seen));seen.update(upload)
            pending.update(writes)
            due=tuple(sorted(pending if immediate or t==N-1 else pending&want));pending.difference_update(due)
            choose=ns()-stamp
            header=(ob.images.shape if t==0 else None,upload,k,n,due,backend,audit)
            up=send_frame(c,header)
            for j in upload:
                buf=ob.images[j];push(c,buf);up+=buf.nbytes
            (val,proof),down=receive_frame(c)
            for j in due:
                buf=ob.images[j];into(c,buf);down+=buf.nbytes
        prev=ob.preview(k,t,q)
        elapsed=ns()-stamp
        v,p,h=checks[t]
        assert (val,prev)==(v,p),(case,name,t,seed,(v,p),(val,prev))
        if audit:
            assert (digest(ob.images[k]) if mode else proof)==h
            if not mode:
                assert writes=={k} and want==({k} if (t+1)%q==0 else set())
                for j in due:
                    last=max(z for z in range(t+1) if keys[z]==j)
                    assert digest(ob.images[j])==checks[last][2]
            calls.append(h)
        else:
            calls.append((case,seed,rep,name,order,t,k,up,down,elapsed,setup if t==0 else 0,choose,val,prev))
    assert not pending and digest(ob.images)==expected,(case,name,seed)
    if not mode:
        send_frame(c,'retire');assert receive_frame(c)[0]
    return calls
def main(quick=False):
    pin([0,1,2,3]);start=ns()
    data0=data()
    print('starting warmup',flush=True)
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(200)
        token=secrets.token_bytes(32)
        p=mp.Process(target=server,args=(s.getsockname()[1],token))
        p.start()
        try:
            warm()
            c,_=s.accept()
            with c:
                c.settimeout(240);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert read_exact(c,len(token))==token
                assert receive_frame(c)[0]=='ready'
                prefix='pilot-' if quick else ''
                import cupy,numba
                meta={'version':sys.version,'numpy':np.__version__,'torch':torch.__version__,'numba':numba.__version__,
                      'cupy':cupy.__version__,'platform':platform.platform(),'gpu':cupy.cuda.runtime.getDeviceProperties(0)['name'].decode(),
                      'kernel_sha256':hashlib.sha256((H/'kernel.py').read_bytes()).hexdigest(),'run_sha256':hashlib.sha256((H/'run.py').read_bytes()).hexdigest(),
                      'dataset_sha256':SHA,'cases':CASES,'N':N,'client':[0,1,2,3],'server':[8,9,10,11]}
                (H/(prefix+'meta.json')).write_text(json.dumps(meta,indent=2),encoding='utf8')
                with (H/(prefix+'calls.csv')).open('w',newline='') as f,(H/(prefix+'audit.csv')).open('w',newline='') as fa:
                    w=csv.writer(f);wa=csv.writer(fa)
                    w.writerow('case seed rep method order step row up down elapsed_ns setup_ns plan_ns result preview'.split())
                    wa.writerow('case seed method step worker_row_blake2b final_full_blake2b'.split())
                    for seed in SEEDS[:1] if quick else SEEDS:
                        cases=['reuse'] if quick else list(CASES)
                        random.Random(seed).shuffle(cases)
                        for case in cases:
                            a,keys=trace(data0,seed,case)
                            plan=Planner(Inpaint(a))
                            if case=='reuse':
                                (H/(prefix+'plan.txt')).write_text(plan.plan+'\n'+ast.unparse(plan.guard)+' == 0 -> images['+ast.unparse(plan.index)+']\n',encoding='utf8')
                            ref=reference(a,keys,*CASES[case][-2:])
                            methods=BASE+(['SAFcpu'] if case in ('reuse','deep') else [])
                            # Separate execution with poisoned rows and full per-call proofs, never timed as throughput.
                            for name in methods:
                                vals=run(c,a,keys,ref,case,seed,-1,name,-1,True)
                                wa.writerows([(case,seed,name,t,h,ref[1]) for t,h in enumerate(vals)])
                            fa.flush()
                            for rep in range(1 if quick else REPS):
                                rng=random.Random(f'paired-{case}-{seed}-{rep}')
                                order=rng.sample(methods,len(methods))
                                for j,name in enumerate(order):
                                    rows=run(c,a,keys,ref,case,seed,rep,name,j,False)
                                    w.writerows(rows)
                                    if quick:print(name,round(sum(r[9]+r[10] for r in rows)/N/1e6,3),flush=True)
                            f.flush();print(seed,case,round((ns()-start)*1e-9,2),flush=True)
                send_frame(c,None)
        finally:
            p.join(5)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0
if __name__=='__main__':main('--pilot' in sys.argv)
