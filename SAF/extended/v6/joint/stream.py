"""Duration from plan setup to final callback, without gaps for per-call validation."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bench import *
import subprocess,contextlib
from time import process_time_ns

@contextlib.contextmanager
def compete(count):
    helpers=[]
    try:
        for _ in range(count):
            p=subprocess.Popen([sys.executable,'-B',str(HERE.parents[1]/'v5'/'heavy'/'corunner.py'),'12'],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
            helpers.append(p)
            assert p.stdout.readline().strip()==b'ready'
        yield
        assert all(h.poll() is None for h in helpers)
    finally:
        for p in helpers:
            p.stdin.close()
            try:p.wait(4)
            except subprocess.TimeoutExpired:p.terminate();p.wait()

def rolling(s,seed,rep,order,share,mode,initial,events,ref):
    obj=copy.deepcopy(initial)
    local=mode=='Local'
    outlog=[]
    up=down=0
    cpu_start=process_time_ns()
    start=ns()
    if not local:
        lay,views,select,rule,killed=init(obj,'Joint')
        mutable=frozenset(lay.bases[f] for f in F)
        rule=(rule[0],rule[1],tuple((sys.intern(f),j) for f,j in rule[2]))
        killed=tuple(sys.intern(f) for f in killed)
        cache={}
    for i,e in enumerate(events):
        args=activate(obj,e)
        if local:y=obj.query(*args)
        else:
            pages,writes=select(obj,args,lay)
            writes=[(sys.intern(f),z) for f,z in writes]
            changes=[];patches=[]
            for pid in pages:
                if i and pid in mutable:continue
                blob=views[pid].tobytes()
                if cache.get(pid)!=blob:
                    changes.append((pid,blob))
                    cache[pid]=blob
            reset=e[-1]
            if reset is not None:
                patches=[(f,reset,int(getattr(obj,f)[reset])) for f in killed]
            header=(lay.shape,rule) if i==0 else None
            up+=t.send_frame(s,(i,header,args,changes,writes,patches,0,i==len(events)-1))
            (idx,y,out),n=t.receive_frame(s)
            assert idx==i
            down+=n
            for f,z,v in out:getattr(obj,f)[z]=v
        seen=obj.notify(y,args[1],args[2])
        outlog.append((y,seen))
    elapsed=ns()-start
    cpu=process_time_ns()-cpu_start
    if not local:
        t.send_frame(s,('audit',));worker,_=t.receive_frame(s)
        assert worker==[r[2] for r in ref]
    assert outlog==[r[:2] for r in ref] and full(obj)==ref[-1][-1]
    return dict(seed=seed,rep=rep,rank=order,competitors=share,mode=mode,
                total_ns=elapsed,cpu_ns=cpu,calls=len(outlog),upload=up,download=down,
                final_digest=full(obj),expected_digest=ref[-1][-1],observed_ok=len(outlog),
                worker_steps_checked=0 if local else len(worker))

def execute():
    t.pin(12)
    token=secrets.token_bytes(32);probes={}
    with threadpool_limits(limits=1),socket.socket() as listener:
        hot()
        listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(180)
        p=mp.Process(target=remote,args=(listener.getsockname()[1],token));p.start()
        try:
            s,_=listener.accept()
            with s,(HERE/'stream.csv').open('w',newline='') as stream:
                s.settimeout(180);s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert t.read_exact(s,len(token))==token
                writer=None
                assert t.psutil.Process(p.pid).cpu_affinity()==[14]
                for seed in range(5):
                    obj,events=session(seed);ref=golden(obj,events)
                    shares=[0,2]
                    random.Random(f'competitors-{seed}').shuffle(shares)
                    for count in shares:
                        with compete(count):
                            probes[str((seed,count))]=caps.calibrate(1.2)
                            for rep in range(3):
                                modes=['Local','Joint']
                                random.Random(f'stream-{seed}-{count}-{rep}').shuffle(modes)
                                for rank,m in enumerate(modes):
                                    row=rolling(s,seed,rep,rank,count,m,obj,events,ref)
                                    if writer is None:
                                        writer=csv.DictWriter(stream,fieldnames=row)
                                        writer.writeheader()
                                    writer.writerow(row)
                                stream.flush()
                    print(seed,flush=True)
                t.send_frame(s,None)
        finally:
            p.join(6)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0
    files=[HERE/'bench.py',HERE/'application.py',HERE/'stream.py',HERE/'stream.csv',
           HERE.parents[1]/'v5'/'heavy'/'corunner.py',Path(caps.__file__)]
    (HERE/'stream.json').write_text(json.dumps(dict(probes=probes,
          sha256={p.relative_to(HERE.parents[2]).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in files}),indent=2),encoding='utf8')
if __name__=='__main__':execute()

