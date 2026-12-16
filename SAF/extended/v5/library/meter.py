"""Equal CPU restrictions for local training and for the client of a separate worker.
Run with the previous release available as ../../v4/library. Trusted local TCP peers only.
"""
from pathlib import Path
import argparse,sys,time,json,csv,random,hashlib,pickle,struct,socket,multiprocessing as mp
H=Path(__file__).resolve().parent
V=H.parents[1]/'v4'/'library'
sys.path[:0]=[str(V),str(H.parent)]
import mutable as m
from caps import bind_cap,calibrate
from time import perf_counter_ns as now
send0=m.transmit
recv0=m.receive
class Pace:
    """For a serial request add a single wait for the exact bytes of both real frames.
    The sole extra wait is after receive, before client unpickling. No headers estimated.
    """
    def __init__(self,paced):
        self.paced=paced
        self.events=[]
    def send(self,s,meta,buffer=b''):
        self.last=send0(s,meta,buffer)
        return self.last
    def recv(self,s):
        meta,buf,dn=recv0(s)
        goal=1_000_000+8*(self.last+dn) if self.paced else 0
        t=now()
        if goal:time.sleep(goal/1e9)
        self.events.append((goal,now()-t if goal else 0))
        return meta,buf,dn
def load_reference():
    refs={}
    with (V/'results'/'calls.csv').open(newline='') as f:
        for r in csv.DictReader(f):
            if r['mode']=='Local' and int(r['threshold'])==22 and int(r['repeat'])==-1:
                out=refs.setdefault((r['method'],int(r['seed'])),[])
                assert int(r['step'])==len(out)+1
                out.append((r['client_sha'],r['prediction_sha']))
    assert len(refs)==10 and all(len(v)==16 for v in refs.values())
    return refs
def trial(sock,pack,tag,seed,rep,rank,ref,units):
    init,batches,probe,method=pack
    measured=Pace(tag=='Auto1G')
    mode='Auto' if measured.paced else tag
    m.transmit,m.receive=measured.send,measured.recv
    cpu0=time.process_time_ns()
    try:
        events=m.session(sock,init,batches,probe,method,seed,22,rep,rank,mode,ref)
    finally:
        m.transmit,m.receive=send0,recv0
    total_cpu=time.process_time_ns()-cpu0
    assert len(events)==16 and len(measured.events)==(0 if mode=='Local' else 16)
    for i,e in enumerate(events):
        goal,actual=measured.events[i] if mode!='Local' else (0,0)
        e.update(arm=tag,units=units,wait_ns=goal,wall_wait_ns=actual,
                 whole_trial_cpu_ns=total_cpu if i==0 else 0)
    return events
def run(units,cpu,other,pilot,subset=None):
    me=m.psutil.Process();me.cpu_affinity([cpu])
    folder=H/('pilot' if pilot else 'results')
    folder.mkdir(exist_ok=True)
    stem=f'cap{units}'
    if subset:stem+=f'-{subset}'
    targets=[subset] if subset else m.METHODS
    refs=load_reference()
    x,y=m.data()
    cases={}
    seeds=m.SEEDS[:1] if pilot else m.SEEDS
    for seed in seeds:
        for method in targets:
            ob,batches,probe=m.prepare(x,y,seed,method)
            cases[method,seed]=(m.pack(ob),batches,probe,method)
    ch,to=mp.Pipe()
    proc=mp.Process(target=m.worker,args=(to,other),daemon=True)
    proc.start()
    assert ch.poll(120)
    sock=socket.create_connection(ch.recv(),timeout=120);m.config(sock);m.receive(sock)
    peer=m.psutil.Process(proc.pid)
    assert peer.cpu_affinity()==[other]
    # Warm the client and worker on an independent run; correctness checked against V4.
    for k in [(method,seeds[0]) for method in targets]:
        trial(sock,cases[k],'Auto',k[1],0,0,refs[k],units)
        trial(sock,cases[k],'Local',k[1],0,0,refs[k],units)
    cap=bind_cap(cpu,units)
    before=calibrate(3)
    manifest=dict(client=me.cpu_affinity(),worker=peer.cpu_affinity(),logicals=m.psutil.cpu_count(),units=cap,
        labels=['Local','Auto','Auto1G','Eager'],before=before,sklearn=m.sklearn.__version__,numpy=m.np.__version__,
        digest=hashlib.sha256((V/'mutable.py').read_bytes()).hexdigest(),py=sys.version,data_sha=m.CHECKSUM,
        versions={n:hashlib.sha256((V/n).read_bytes()).hexdigest() for n in ['mutable.py','news_data.py']},
        pools=[{k:v for k,v in p.items() if k in ('user_api','internal_api','num_threads','version')} for p in m.threadpoolctl.threadpool_info()])
    print(stem,manifest['before'],manifest['pools'],flush=True)
    assert all(p['num_threads']==1 for p in manifest['pools'])
    assert cap==units and me.cpu_affinity()==[cpu] and peer.cpu_affinity()==[other]
    out=folder/(stem+'.json');out.write_text(json.dumps(manifest,indent=2))
    with sock,(folder/(stem+'.csv')).open('w',newline='') as dst:
        writer=None
        for rep in range(1 if pilot else 3):
            schedule=list(cases)
            random.Random(f'lib5-{rep}').shuffle(schedule)
            for method,seed in schedule:
                k=method,seed
                arms=manifest['labels'].copy()
                random.Random(f'lib5-{method}-{seed}-{rep}').shuffle(arms)
                for rank,arm in enumerate(arms):
                    rec=trial(sock,cases[k],arm,seed,rep,rank,refs[k],units)
                    if writer is None:
                        writer=csv.DictWriter(dst,fieldnames=rec[0]);writer.writeheader()
                    writer.writerows(rec);dst.flush()
                    print(stem,method,seed,rep,arm,round(sum(v['elapsed_ns']+v['setup_ns'] for v in rec)/1e6,1),flush=True)
        manifest['after']=calibrate(3)
        out.write_text(json.dumps(manifest,indent=2))
        m.transmit(sock,None)
    proc.join(30)
    assert proc.exitcode==0
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('units',type=int);p.add_argument('client',type=int);p.add_argument('worker',type=int)
    p.add_argument('--pilot',action='store_true')
    p.add_argument('--method',choices=m.METHODS)
    a=p.parse_args();run(a.units,a.client,a.worker,a.pilot,a.method)
