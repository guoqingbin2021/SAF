"""CPU-constrained client and unchanged GPU server. Extension of V4.
No special priority, no change to global power settings. Per-process affinity only.
"""
import os,sys,pathlib,subprocess,time,contextlib,itertools
HERE=pathlib.Path(__file__).resolve().parent
V4=HERE.parents[1]/'v4'/'heavy'
sys.path[:0]=[str(V4),str(HERE.parent)]
from resident import *
import resident,run as stage, numba, caps
ORIG=resident.send_frame
CASELIST=['deep','reuse']
PRIMARY=[('Local',0),('SAF',1),('Hand',1),('DirtyDueKeep',1),('SAFnow',1),('SAF',0)]
SENS=[('Local',0),('SAF',1)]
# Client and local mode change together. Allocation 0 = four-thread control.
def schedule(c,msg):
    if isinstance(msg,tuple) and len(msg)==7:
        shape,upload,k,n,due,backend,audit=msg
        cost=0 if rate==0 else .001+(len(upload)+len(due))*3211264*8/1e9
        t=ns()
        if cost:time.sleep(cost)
        waits.append((round(cost*1e9),ns()-t))
    return ORIG(c,msg)
@contextlib.contextmanager
def compete(share,cpu):
    jobs=[]
    try:
        for _ in range(max(0,share-1)):
            proc=subprocess.Popen([sys.executable,'-B',str(HERE/'corunner.py'),str(cpu)],stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            jobs.append(proc)
            assert proc.stdout.readline().strip()==b'ready'
        yield
        assert all(p.poll() is None for p in jobs)
    finally:
        for p in jobs:
            p.stdin.close()
            try:p.wait(3)
            except subprocess.TimeoutExpired:p.terminate();p.wait()
def measure(c,a,keys,ref,case,seed,rep,share,mode,r,order):
    global rate,waits
    rate=r;waits=[]
    cpus=list(range(4)) if share==0 else [1]
    assert psutil.Process().cpu_affinity()==cpus
    if mode=='Local':
        name='Jit4' if share==0 else 'Jit1'
        rows=stage.run(c,a,keys,ref,case,seed,rep,name,order,False)
        waits=[(0,0)]*16
    else:
        rows=resident.run(c,a,keys,ref,case,seed,rep,mode,order,False)
    assert len(waits)==len(rows)==16
    return [row+(share,r,wait,actual) for row,(wait,actual) in zip(rows,waits)]
def main(quick=False):
    start=ns()
    pin([0,1,2,3]);d=data();resident.send_frame=schedule
    refdata={}
    # CPU-only client. Precompile local stencil on a separate copy before all timings.
    for seed in SEEDS:
        for case in CASELIST:
            a,keys=trace(d,seed,case)
            refdata[case,seed]=reference(a,keys,*CASES[case][-2:])
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(240)
        token=secrets.token_bytes(32)
        p=mp.Process(target=server,args=(s.getsockname()[1],token));p.start()
        try:
            c,_=s.accept()
            with c:
                c.settimeout(240);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert read_exact(c,len(token))==token and receive_frame(c)[0]=='ready'
                prefix='pilot-' if quick else ''
                meta={'cpu':os.environ.get('PROCESSOR_IDENTIFIER'),'cores':os.cpu_count(),'python':sys.version,'numpy':np.__version__,
                    'numba':numba.__version__,'server':[8,9,10,11],'gpu':os.environ.get('CUDA_VISIBLE_DEVICES','default'),
                    'P4':[0,1,2,3],'others':[1],'seeds':SEEDS,'sweeps':[128,48],'dataset':SHA,
                    'sha256':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in
                    [HERE/'edge.py',HERE/'corunner.py',V4/'run.py',V4/'resident.py',V4/'kernel.py']}}
                (HERE/(prefix+'meta.json')).write_text(json.dumps(meta,indent=2),encoding='utf8')
                with (HERE/(prefix+'calls.csv')).open('w',newline='') as f,(HERE/(prefix+'calibration.csv')).open('w',newline='') as fc:
                    w=csv.writer(f);wc=csv.writer(fc)
                    w.writerow('case seed rep method order step row up down elapsed_ns setup_ns plan_ns result preview sharing gbps scheduled_ns actual_ns'.split())
                    wc.writerow('seed sharing threads cpu_fraction hashes_per_s seconds'.split())
                    for seed in SEEDS[:1] if quick else SEEDS:
                        shares=[0,1,2,3,4]
                        random.Random(f'alloc-{seed}').shuffle(shares)
                        for share in shares:
                            pin([0,1,2,3] if not share else [1])
                            with compete(share,1):
                                cal=caps.calibrate(1.5)
                                wc.writerow([seed,share,(4 if not share else 1),cal['cpu_fraction'],cal['orders_per_s'],cal['wall_s']]);fc.flush()
                                cases=CASELIST.copy();random.Random(f'case-{seed}-{share}').shuffle(cases)
                                for case in cases:
                                    a,keys=trace(d,seed,case)
                                    ref=refdata[case,seed]
                                    for rep in range(1 if quick else REPS):
                                        items=(PRIMARY if case=='deep' else SENS).copy()
                                        if quick:items=[('Local',0),('SAF',1)]
                                        random.Random(f'shared-{seed}-{case}-{rep}').shuffle(items)
                                        for order,(mode,r) in enumerate(items):
                                            out=measure(c,a,keys,ref,case,seed,rep,share,mode,r,order)
                                            w.writerows(out)
                                            if quick:print(case,share,round(cal['cpu_fraction'],2),mode,round(sum(z[9]+z[10] for z in out)/1e6,2),flush=True)
                                    f.flush()
                                print('completed',seed,share,round((ns()-start)*1e-9,2),flush=True)
                send_frame(c,None)
        finally:
            p.join(8)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0
if __name__=='__main__':main('--quick' in sys.argv)
