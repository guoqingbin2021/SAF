"""Controlled UCI sessions. Both peers run on localhost, with optional application delays."""
import os, sys, time, socket, struct, secrets, random, json, gc, copy, pickle, platform, hashlib, argparse, multiprocessing as mp
from collections import Counter
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
for name in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:
    os.environ[name]='1'
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parents[1]/'realworld'/'workloads'),str(HERE.parent/'live')]
import tcp_extended as tc
from tcp_mutable import read_exact, send_frame, receive_frame
from workloads import make_session, apply_edits, schema, PAGE
from export_traces import ReadLog
import numpy as np
from time import perf_counter_ns as clock
LINKS={'lan':(1000,1000,1),'wifi':(100,100,5),'limited':(20,80,15),'mobile':(10,40,40),'weak':(2,8,100),'slow':(1,4,200),'loop':(0,0,0)}
ROUTES=('sparse','dense','after8','payback')
def affinity():
    try:
        import psutil
        psutil.Process().cpu_affinity(list(range(10,22))+list(range(26,32)))
    except Exception: pass
def wait_send(c,msg,rate,rtt):
    raw=pickle.dumps(msg,protocol=5)
    buf=struct.pack('!Q',len(raw))+raw
    goal=round(rtt*5e5+8000*len(buf)/rate) if rate else 0
    then=clock()
    if goal:time.sleep(goal*1e-9)
    waited=clock()-then
    c.sendall(buf)
    return len(buf),goal,waited
def server(port,token):
    affinity()
    with socket.create_connection(('127.0.0.1',port),timeout=180) as c:
        c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        c.sendall(token)
        while True:
            msg,_=receive_frame(c)
            if msg is None:break
            ds,link=msg
            rate,down,rtt=LINKS[link]
            objs={}; sizes={}; logs=[]
            send_frame(c,True)
            while True:
                msg,_=receive_frame(c)
                if msg is None:
                    send_frame(c,logs)
                    break
                seq,k,args,shape,edits=msg
                start=clock()
                if shape is not None:
                    assert k not in objs
                    objs[k]=tc.skeleton(ds,shape)
                    sizes[k]=tc.Layout(shape)
                ob=objs[k]
                for pid,blob in edits:tc.restore_page(ob,sizes[k],pid,blob)
                pre=clock()
                result=ob.query(*args)
                t=clock()
                # Both kernels return both written scalar cells, checked at the client.
                receipt=tc.commit(ob,args,seq)
                reply=(seq,result,receipt)
                finish=clock()
                n,goal,waited=wait_send(c,reply,down,rtt)
                logs.append([seq,n,goal,waited,pre-start,t-pre,finish-t])
class Peer:
    def __init__(self,obj,mode,layout):
        self.obj=copy.deepcopy(obj)
        self.valid=set()
        self.all=set(range(len(layout.keys)))
        self.sizes=[len(tc.page_blob(obj,layout,j)) for j in range(len(layout.keys))]
        self.mode=mode
        self.pay=0
        self.dense=mode=='dense'
        self.left=sum(self.sizes)
    def invalidate(self,edits,layout):
        for f,i,val in edits:
            a=getattr(self.obj,f)
            # One edited row of a C-contiguous array, as in both kernels.
            lo=int(i)*a.strides[0]
            for j in range(lo//PAGE,(lo+a.strides[0]-1)//PAGE+1):
                p=layout.bases[f]+j
                if p in self.valid:
                    self.valid.remove(p)
                    self.left+=self.sizes[p]
def readlog(obj):
    shadow=copy.deepcopy(obj)
    pages={}
    base=0
    for f,arr in sorted(vars(shadow).items()):
        setattr(shadow,f,ReadLog(arr,base,pages))
        base+=(arr.nbytes+PAGE-1)//PAGE
    return shadow,pages
def session(c,ds,seed,link,count,backend,rep):
    ref,ev=make_session(ds,seed,count)
    obs,touched=readlog(ref)
    layout=tc.Layout(schema(ref))
    tm=clock()
    guard=tc.DirectGuard(type(ref).query,tc.Analyzer(type(ref).query))
    if guard.fallback:raise RuntimeError('unsupported method')
    if backend=='lower':
        from lower import PageSelector
        sel=PageSelector(ref,guard,layout)
    else:
        def sel(obj,args,layout):
            return tc.ordered_plan(obj,guard,args,layout)
    build=clock()-tm
    send_frame(c,(ds,link)); assert receive_frame(c)[0] is True
    peers=[Peer(ref,p,layout) for p in ROUTES]
    up,down,rtt=LINKS[link]
    rows=[]
    for i,(key,edits,args) in enumerate(ev):
        apply_edits(ref,edits)
        expected=ref.query(*args)
        sig=tc.runtime.digest(ref)
        apply_edits(obs,edits)
        touched.clear()
        if obs.query(*args)!=expected:raise ValueError('observer mismatch')
        order=list(range(len(peers)))
        random.Random(f'{ds}/{seed}/{i}/{link}/{rep}').shuffle(order)
        for rank,k in enumerate(order):
            seq=len(rows)
            p=peers[k]
            apply_edits(p.obj,edits)
            begin=clock()
            p.invalidate(edits,layout)
            due=p.left
            fill=due*(8000/(up or 10000)+2.0) # transfer + 500 MB/s copy, in ns
            prev=p.dense
            if p.mode=='after8' and i>=8:p.dense=True
            if p.mode=='payback' and i and p.pay>=fill:p.dense=True
            plan_ns=0
            if p.dense:
                need=p.all
            else:
                pt=clock()
                read,written=sel(p.obj,args,layout)
                need=set(read)
                plan_ns=clock()-pt
                p.pay+=plan_ns
            missing=need-p.valid
            payload=[(pid,tc.page_blob(p.obj,layout,pid)) for pid in sorted(missing)]
            p.left-=sum(len(x) for _,x in payload)
            p.valid.update(missing)
            packet=(seq,k,args,layout.shape if i==0 else None,payload)
            front=clock()
            n,goal,waited=wait_send(c,packet,up,rtt)
            (s,value,receipt),nb=receive_frame(c)
            if s!=seq: raise AssertionError
            group=int(args[2])
            p.obj.errors[group]=value[1]
            p.obj.seen[group]=value[2]
            if tc.commit(p.obj,args,seq)!=receipt:raise RuntimeError('receipt')
            end=clock()
            ok=bool(value==expected and tc.runtime.digest(p.obj)==sig and set(touched)<=p.valid)
            if not ok:raise ValueError((ds,link,seed,i,p.mode))
            rows.append([i,k,rank,key,int(p.dense),int(p.dense!=prev),len(touched),len(need),len(missing),n,nb,begin,end-begin,plan_ns,front-begin,goal,waited,due,round(fill),p.pay,int(ok)])
    send_frame(c,None)
    logs,_=receive_frame(c)
    assert len(logs)==len(rows)
    for j,(row,worker) in enumerate(zip(rows,logs)):
        assert worker[:2]==[j,row[10]]
        row.extend(worker[2:])
    headers='call route order source dense switched observed requested new up down begin elapsed plan prepare up_goal up_wait invalid_bytes fill paid ok down_goal down_wait restore kernel reply'.split()
    return dict(dataset=ds,seed=seed,link=link,count=count,rep=rep,backend=backend,compile_ns=build,fields=headers,rows=rows)
def task(cfg):
    ds,seed,backend,links,count,reps,out=cfg
    affinity()
    fn=HERE/out/(ds+str(seed)+'.json')
    token=secrets.token_bytes(32)
    records=[]
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(90)
        proc=mp.Process(target=server,args=(s.getsockname()[1],token));proc.start()
        try:
            conn,_=s.accept()
            with conn:
                conn.settimeout(180)
                conn.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert read_exact(conn,len(token))==token
                for rep in range(reps):
                    order=list(links)
                    random.Random(f'{ds}/{rep}/{seed}').shuffle(order)
                    for link in order:
                        records.append(session(conn,ds,seed,link,count,backend,rep))
                        fn.write_text(json.dumps(dict(routes=ROUTES,profiles=LINKS,platform=platform.platform(),python=sys.version,numpy=np.__version__,sessions=records),separators=(',',':')),encoding='utf8')
                send_frame(conn,None)
        finally:
            proc.join(20)
            if proc.is_alive():proc.terminate();proc.join()
        if proc.exitcode:raise RuntimeError(proc.exitcode)
    return (fn.name, sum(len(z['rows']) for z in records))
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--backend',choices=('original','lower'),default='original')
    arg.add_argument('--profiles',nargs='+',default=list(LINKS)[:-1],choices=LINKS)
    arg.add_argument('--calls',type=int,default=96)
    arg.add_argument('--workers',type=int,default=10)
    arg.add_argument('--rep',type=int,default=1)
    arg.add_argument('--out',required=True)
    a=arg.parse_args()
    (HERE/a.out).mkdir(exist_ok=True)
    print('Run',vars(a),flush=True)
    with ProcessPoolExecutor(a.workers) as pool:
        futures=[pool.submit(task,(ds,sd,a.backend,a.profiles,a.calls,a.rep,a.out)) for ds in ['optdigits','bikeshare'] for sd in range(5)]
        for x in as_completed(futures):print(x.result(),flush=True)

