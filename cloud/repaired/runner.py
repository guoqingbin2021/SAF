"""SAF matched CPU tests over a persistent process stream. Python 3.10-3.12."""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
import argparse,csv,contextlib,hashlib,json,platform,random,sys,subprocess,statistics,struct,importlib.metadata as md
from pathlib import Path
import protocol as p, fusion as lib
from channel import send,recv,ns
D=Path(__file__).resolve().parent
def host():
    manifest=(D/'manifest.json').read_bytes()
    for k,v in json.loads(manifest).items():
        if v!=hashlib.sha256((D/k).read_bytes()).hexdigest():raise ValueError(k+' changed')
    return dict(architecture=platform.machine(),system=platform.system(),python=platform.python_version(),
        cores=os.cpu_count(),affinity=len(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else os.cpu_count(),
        manifest=hashlib.sha256(manifest).hexdigest(),versions={s.split('==')[0]:md.version(s.split('==')[0]) for s in (D/'requirements.txt').read_text().splitlines()})
def warm_images():
    global np,cpu
    import numpy as np,cpu
    cpu.set_num_threads(min(4,host()['affinity']))
    z=np.ones(64*784,'f4');cpu.solve(z,4,'native')
def image_worker(s):
    while True:
        req,_=recv(s)
        if req is None:return
        shape,packet,k,n,due=req
        if shape:
            assert shape==[16,64*784]
            w=cpu.Inpaint(np.full(shape,np.nan,'f4'));valid=set()
        for j,v in packet:
            assert j not in valid
            w.images[j]=np.frombuffer(v,'f4');valid.add(j)
        assert k in valid
        t=ns();answer=w.update(k,n,'native');compute=ns()-t
        send(s,(answer,[(j,w.images[j].tobytes()) for j in due],compute))
def server():
    s=(sys.stdin.buffer,sys.stdout.buffer)
    for spec in lib.SPECS:lib.lookup(spec)
    send(s,host())
    while True:
        mode,_=recv(s)
        if mode is None:return
        if mode=='echo':send(s,True)
        elif mode=='maps':p.serve(s);send(s,'end')
        elif mode=='images':
            warm_images();send(s,'warm');image_worker(s);send(s,'end')
        else:raise ValueError('unexpected request')
@contextlib.contextmanager
def endpoint(cfg):
    if not cfg.peer:
        cmd=[sys.executable,'-B',str(Path(__file__).resolve()),'worker']
    else:
        import re
        assert re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9.-]*',cfg.peer)
        assert cfg.ssh_config
        cmd=['ssh','-F',str(Path(cfg.ssh_config).resolve()),'-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
             '-o','ForwardAgent=no','-o','ClearAllForwardings=yes','-o','Compression=no','-o','ConnectTimeout=20',
             '-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3',cfg.peer,'cd saf-run && ./env/bin/python -B runner.py worker']
    start=ns()
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as worker:
        s=worker.stdout,worker.stdin
        try:
            other,_=recv(s);elapsed=ns()-start
            assert other['manifest']==host()['manifest']
            yield s,other,elapsed
            send(s,None);assert worker.wait(timeout=15)==0
        finally:
            if worker.poll() is None:worker.terminate()
def ping(s):
    times=[]
    for j in range(6):
        t=ns();send(s,'echo');a,n=recv(s);assert a is True;times.append(ns()-t)
    return int(statistics.median(times[1:]))
def trace(raw,seed):
    idx=np.random.default_rng(seed).permutation(len(raw))[:1024]
    a=raw[idx].astype('f4');a[:,6:22,6:22]=0
    rows=np.random.default_rng(seed+710).permutation(16)[:2].tolist()
    return a.reshape(16,-1),np.repeat(rows,8).tolist()
def image_run(s,work,arm,n,expected):
    a,keys=work;ob=cpu.Inpaint(a.copy())
    start=ns();plan=cpu.Planner(ob) if arm in ['SAF','Now'] else None
    seen=set();pending=set();answer=[];up=down=svc=0
    planning=ns()-start
    for t,k in enumerate(keys):
        if arm=='Local':
            v=ob.update(k,n,'native')
        else:
            u=ns()
            if plan:reads,writes,want=plan.choose(k,t,4,n,'native')
            else:reads,writes,want={k},{k},({k} if (t+1)%4==0 else set())
            if t==0 and arm=='Full':reads=set(range(16))
            need=sorted(reads-seen);seen.update(reads);pending.update(writes)
            due=sorted(pending if arm=='Now' or t==15 else pending&want)
            pending.difference_update(due);planning+=ns()-u
            up+=send(s,(a.shape if not t else None,[(j,ob.images[j].tobytes()) for j in need],k,n,due))
            (v,delta,compute),z=recv(s);down+=z;svc+=compute
            for j,x in delta:ob.images[j]=np.frombuffer(x,'f4')
        answer.append((v,ob.preview(k,t,4)))
    dt=ns()-start
    result=(answer,hashlib.sha256(ob.images).hexdigest())
    if expected is None:return result
    if result!=expected or pending:raise AssertionError(('image mismatch',arm))
    return (dt,up,down,svc,planning,0,0,len(keys))
def run(cfg):
    assert __debug__ and cfg.scale in ('check','core')
    out=Path(cfg.output);out.mkdir(parents=True,exist_ok=False)
    small=cfg.scale=='check';nr=1 if small else 3
    inputs=[[v] for v in json.loads((D/'inputs.json').read_text())]
    me=host()
    images=cfg.mode in ('all','images')
    if images:
        warm_images()
        path=Path(cfg.mnist)
        if path.suffix=='.gz':
            import gzip
            b=gzip.decompress(path.read_bytes())
            assert struct.unpack('!IIII',b[:16])==(2051,60000,28,28)
            raw=np.frombuffer(b[16:],dtype=np.uint8).reshape(60000,28,28)
        else:
            assert hashlib.sha256(path.read_bytes()).hexdigest()==cpu.SHA
            raw=np.load(path,allow_pickle=False)['x_train']
        assert hashlib.sha256(raw.tobytes()).hexdigest()=='741c988805d008ac6e4c904b69001ba184c24b2c540a4ef403f4c71b676cf757'
    with endpoint(cfg) as (s,remote,startup),(out/'sessions.csv').open('w',newline='') as stream:
        record=dict(mode=cfg.mode,scale=cfg.scale,client=me,worker=remote,transport=('ssh' if cfg.peer else 'local-pipes'),
            startup_ns=startup,initial_ping_ns=ping(s),complete=False)
        def save():(out/'run.json').write_text(json.dumps(record,indent=1))
        save()
        w=csv.writer(stream)
        w.writerow('regime seed spec rep order arm ns up down worker_ns plan_ns compact switches calls trace ping_ns'.split())
        def phase(name,lo,specs,arms):
            for seed in range(lo-1,lo+(1 if small else 20)):
                picture=name=='images'
                if picture:
                    work=trace(raw,seed);digest=hashlib.sha256(work[0]).hexdigest()
                else:
                    work=p.instance(lib.task(inputs,seed)[0],seed,name)
                    digest=hashlib.sha256(json.dumps(work[1:],default=sorted).encode()).hexdigest()
                rtt=ping(s);send(s,'images' if picture else 'maps')
                if picture:assert recv(s)[0]=='warm'
                for spec in specs:
                    base=image_run(s,work,'Local',48,None) if picture else p.ref(spec,work)
                    for rep in range(nr if seed>=lo else 1):
                        order=list(arms);random.Random(str((seed,name,spec,rep))).shuffle(order)
                        for position,arm in enumerate(order):
                            m=image_run(s,work,arm,48,base) if picture else p.run(s,spec,work,base,arm)[0]
                            if seed>=lo:w.writerow([name,seed,spec,rep,position,arm,*m,digest,rtt])
                send(s,None);assert recv(s)[0]=='end'
                stream.flush();print(name,seed,'app ping, ms',round(rtt/1e6,3),flush=True)
        if cfg.mode in ('maps','all'):
            phase('repeat',7101,lib.SPECS,['Old','Auto','Same','All','Local'])
            phase('mixed',7201,lib.SPECS,['Old','Switch','ManualSwitch','Auto','Local'])
        if images:phase('images',7301,['MNIST64'],['SAF','Hand','Full','Now','Local'])
        record.update(complete=True,final_ping_ns=ping(s));save()
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['worker','maps','images','all'])
    parser.add_argument('--peer');parser.add_argument('--ssh-config')
    parser.add_argument('--scale',choices=['check','core'],default='check')
    parser.add_argument('--output',default='smoke');parser.add_argument('--mnist',default='mnist.npz')
    cfg=parser.parse_args()
    if cfg.mode=='worker':server()
    else:run(cfg)

