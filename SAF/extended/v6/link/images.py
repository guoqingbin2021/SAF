"""V6. Same-host delayed loopback test for two granularities of image transfer."""
from pathlib import Path
import sys,time
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P.parents[1]/'v5'/'heavy'))
from edge import *
from resident import Device
import kernel
LINKS={1000:1,300:10,200:20,100:30}
KERNEL='4f2f670b369f1497d926a31f5fcaae60002a8f3ff43d72077465d22f8e3e2f30'
def rect(a,n):
    t=(28-n)//2
    return a.reshape(-1,28,28)[:,t:t+n,t:t+n]
def writebuf(c,a,n):
    b=np.ascontiguousarray(rect(a,n)) if n<28 else a
    push(c,b)
    return b.nbytes
def readbuf(c,a,n):
    if n==28:
        into(c,a)
        return a.nbytes
    dest=rect(a,n)
    b=np.empty(dest.shape,np.float32)
    into(c,b)
    dest[:]=b
    return b.nbytes
def serve(port,token):
    pin([8,9,10,11])
    with socket.create_connection(('127.0.0.1',port),timeout=240) as c:
        c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        c.sendall(token)
        resident.warm()
        send_frame(c,'ready')
        while True:
            msg,_=receive_frame(c)
            if msg is None:break
            if msg=='end':
                del obj,dev
                send_frame(c,True)
                continue
            shape,up,k,n,due,tile=msg
            if shape is not None:
                obj=Inpaint(np.empty(shape,np.float32))
                dev=Device(obj)
                valid=set()
            for i in up:
                assert i not in valid
                if tile:obj.images[i].fill(np.nan)
                readbuf(c,obj.images[i],18 if tile else 28)
                valid.add(i)
            assert k in valid
            v=dev.step(k,n)
            for i in due:dev.fetch(i)
            send_frame(c,v)
            for i in due:writebuf(c,obj.images[i],16 if tile else 28)
def session(c,inp,keys,ref,name,rate):
    obj=Inpaint(inp.copy())
    tile=name=='Tile'
    local=name=='Local'
    data=[]
    seen=set();pending=set()
    t0=ns()
    p=None if local else Planner(obj)
    setup=ns()-t0
    for i,k in enumerate(keys):
        U=D=payload=wait=observed=0
        start=ns()
        if local:v=obj.update(k,128,'native')
        else:
            reads,writes,want=p.choose(k,i,4,128,'retain')
            up=tuple(sorted(reads-seen));seen.update(up)
            pending.update(writes)
            due=tuple(sorted(pending if i==15 else pending&want))
            pending.difference_update(due)
            payload=4096*(len(up)*(324 if tile else 784)+len(due)*(256 if tile else 784))
            wait=round(1e6*LINKS[rate]+8000*payload/rate)
            t=ns();time.sleep(wait/1e9);observed=ns()-t
            U=send_frame(c,(inp.shape if i==0 else None,up,k,128,due,tile))
            measured=0
            for j in up:
                b=writebuf(c,obj.images[j],18 if tile else 28)
                U+=b;measured+=b
            v,D=receive_frame(c)
            for j in due:
                b=readbuf(c,obj.images[j],16 if tile else 28)
                D+=b;measured+=b
            assert measured==payload
        preview=obj.preview(k,i,4)
        dt=ns()-start
        ev,pr,h=ref[0][i]
        assert (v,preview)==(ev,pr)
        check=digest(obj.images[k]) if preview is not None else ''
        if check:assert check==h
        final=digest(obj.images) if i==15 else ''
        if final:assert final==ref[1]
        data.append([name,rate,LINKS.get(rate,0),i,k,U,D,payload,wait,observed,dt,setup if not i else 0,v,preview,check,final])
    assert not pending
    if not local:
        send_frame(c,'end');assert receive_frame(c)[0]
    return data
def main():
    assert hashlib.sha256(Path(kernel.__file__).read_bytes()).hexdigest()==KERNEL
    pin([0,1,2,3])
    src=data()
    ob={}
    for seed in SEEDS:
        a,k=trace(src,seed,'deep')
        ob[seed]=(a,k,reference(a,k,4,128))
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(200)
        token=secrets.token_bytes(32)
        p=mp.Process(target=serve,args=(s.getsockname()[1],token));p.start()
        try:
            c,_=s.accept()
            with c:
                c.settimeout(240);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert read_exact(c,len(token))==token and receive_frame(c)[0]=='ready'
                pin([1]);set_num_threads(1)
                meta=dict(seeds=SEEDS,links=LINKS,client=psutil.Process().cpu_affinity(),
                    worker=psutil.Process(p.pid).cpu_affinity(),version=sys.version,kernel=KERNEL,
                    cpu=platform.processor(),device=os.environ.get('CUDA_VISIBLE_DEVICES'),sha=SHA)
                (P/'images.json').write_text(json.dumps(meta,indent=2))
                with (P/'images.csv').open('w',newline='') as f:
                    w=csv.writer(f);w.writerow('seed jobs cpu_share rep position method mbps rtt step row up down payload wait_ns actual_ns elapsed_ns setup_ns value preview preview_hash final_hash'.split())
                    for seed in SEEDS:
                        levels=[2,3];random.Random(f'jobs6-{seed}').shuffle(levels)
                        for jobs in levels:
                            with compete(jobs+1,1):
                                frac=caps.calibrate(1.5)['cpu_fraction']
                                for rep in range(3):
                                    arms=[('Local',0)]+list(itertools.product(('Row','Tile'),LINKS))
                                    random.Random(f'i6-{seed}-{jobs}-{rep}').shuffle(arms)
                                    for j,(kind,rate) in enumerate(arms):
                                        out=session(c,*ob[seed],kind,rate)
                                        w.writerows([[seed,jobs,frac,rep,j]+r for r in out])
                                        f.flush()
                                        print(seed,jobs,rep,kind,rate,round(sum(r[10]+r[11] for r in out)/1e6,2),flush=True)
                send_frame(c,None)
        finally:
            p.join(8)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0
if __name__=='__main__':main()
