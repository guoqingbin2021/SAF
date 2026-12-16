"""Run V5 training and vary only the serial link wait. No network services outside loopback."""
import sys,os,subprocess
from pathlib import Path
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P.parents[1]/'v5'/'library'))
import meter
from meter import *
RATES={'L300':(300,10),'L200':(200,20),'L100':(100,30)}
class Link(Pace):
    def recv(self,s):
        meta,buf,dn=recv0(s)
        mbps,rt=RATES[tag_now]
        goal=int(round(rt*1e6+8*(self.last+dn)*1000/mbps))
        t=now()
        time.sleep(goal/1e9)
        self.events.append((goal,now()-t))
        return meta,buf,dn
def play(c,case,arm,seed,rep,rank,ref):
    global tag_now
    tag_now=arm
    rows=meter.trial(c,case,'Local' if arm=='Local' else 'Auto1G',seed,rep,rank,ref,39)
    for r in rows:r['arm']=arm
    return rows
def go(method,cpu,other):
    me=m.psutil.Process()
    me.cpu_affinity([cpu])
    refs=load_reference()
    x,y=m.data()
    cases={}
    for seed in m.SEEDS:
        ob,batches,probe=m.prepare(x,y,seed,method)
        cases[seed]=(m.pack(ob),batches,probe,method)
    ch,to=mp.Pipe()
    proc=mp.Process(target=m.worker,args=(to,other),daemon=True)
    proc.start()
    assert ch.poll(120)
    sock=socket.create_connection(ch.recv(),timeout=120);m.config(sock);m.receive(sock)
    peer=m.psutil.Process(proc.pid)
    assert peer.cpu_affinity()==[other]
    for a in ['Auto','Local']:
        meter.trial(sock,cases[11],a,11,0,0,refs[method,11],39)
    meter.Pace=Link
    cap=bind_cap(cpu,39)
    rec=dict(method=method,client=me.cpu_affinity(),worker=peer.cpu_affinity(),rates=RATES,
        units=cap,before=calibrate(3),sklearn=m.sklearn.__version__,numpy=m.np.__version__,
        python=sys.version,sha=m.CHECKSUM,
        versions={str(f.relative_to(P.parents[1]).as_posix()):hashlib.sha256(f.read_bytes()).hexdigest()
            for f in [V/'mutable.py',V/'news_data.py',Path(meter.__file__),Path(__file__).resolve()]},
        pools=[p['num_threads'] for p in m.threadpoolctl.threadpool_info()])
    assert set(rec['pools'])=={1} and cap==39
    out=P/(method+'.json');out.write_text(json.dumps(rec,indent=2))
    print(method,rec['before'],flush=True)
    with sock,(P/(method+'.csv')).open('w',newline='') as f:
        w=None
        for r in range(3):
            seq=list(cases);random.Random(f'link6-{r}').shuffle(seq)
            for s in seq:
                arms=['Local',*RATES]
                random.Random(f'link6-{method}-{s}-{r}').shuffle(arms)
                for j,a in enumerate(arms):
                    rows=play(sock,cases[s],a,s,r,j,refs[method,s])
                    if w is None:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader()
                    w.writerows(rows);f.flush()
                    print(method,r,s,a,round(sum(z['elapsed_ns']+z['setup_ns'] for z in rows)/1e6),flush=True)
        rec['after']=calibrate(3)
        out.write_text(json.dumps(rec,indent=2))
        m.transmit(sock,None)
    proc.join(30)
    assert proc.exitcode==0
if __name__=='__main__':
    if len(sys.argv)>1:
        i=int(sys.argv[1])
        go(m.METHODS[i],*[(20,22),(25,26)][i])
    else:
        jobs=[]
        for i in range(2):
            f=(P/f'train{i}.log').open('w')
            jobs.append((subprocess.Popen([sys.executable,'-B','-u',str(P/'train.py'),str(i)],cwd=P,stdout=f,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)),f))
        for p,f in jobs:p.wait();f.close()
        assert all(p.returncode==0 for p,f in jobs)
