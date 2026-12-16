"""Paired two-process accounting of selective read pages and delayed counter cells."""
import sys,os,copy,socket,secrets,random,struct,csv,hashlib
from pathlib import Path
from multiprocessing import Process
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/'live'),str(HERE.parents[1]/'realworld'/'workloads')]
import measure as t
from lower import PageSelector
from workloads import DigitSearch,HourlyDemand
import numpy as np
from time import perf_counter_ns as now
ROUTES=['eager','field','cell','skip']
# The only change to the two original query bodies is to return just the prediction.
class PredictDigit:
    def query(self, pixels, target, group, start, stop):
        delta = self.templates[start:stop].astype(np.int32) - pixels
        distance = (delta * delta).sum(axis=1)
        nearest = int(np.argmin(distance))
        guess = int(self.labels[start + nearest])
        recent_delta = self.recent_images[group].astype(np.int32) - pixels
        if int(recent_delta @ recent_delta) < int(distance[nearest]):
            guess = int(self.recent_labels[group])
        self.errors[group] += int(guess != target)
        self.seen[group] += 1
        return guess

class PredictDemand:
    def query(self, lags, target, hour):
        history = self.counts[lags]
        guess = float(np.nanmedian(history))
        self.errors[hour] += abs(guess - target)
        self.seen[hour] += 1
        return guess

def adapt(ob,ds):
    cls=PredictDigit if ds=='optdigits' else PredictDemand
    new=cls()
    vars(new).update(vars(ob))
    return new
def bits(obj):
    return obj.errors.tobytes()+obj.seen.tobytes()
def vals(obj,z):
    return float(obj.errors[z]),int(obj.seen[z])
def server(port,key):
    with socket.create_connection(('127.0.0.1',port),timeout=90) as c:
        c.sendall(key);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        while True:
            msg,_=t.receive_frame(c)
            if msg is None:break
            if msg[0]=='start':
                ds=msg[1];peers={};audit=[]
                t.send_frame(c,True)
                continue
            if msg[0]=='audit':
                t.send_frame(c,audit)
                continue
            seq,k,args,desc,pages,clear,mode,inspect=msg
            if desc is not None:
                peers[k]=(adapt(t.skeleton(ds,desc),ds),t.Layout(desc),set())
            p,lay,pending=peers[k]
            for j,data in pages:t.legacy.restore_page(p,lay,j,data)
            if clear is not None:
                p.errors[clear]=0.;p.seen[clear]=0
                pending.discard(clear)
            v=p.query(*args)
            z=int(args[2])
            pending.add(z)
            due=sorted(pending if mode==2 else pending&{inspect} if mode==1 else set())
            out=b''.join(struct.pack('!Hdq',g,*vals(p,g)) for g in due)
            pending.difference_update(due)
            t.send_frame(c,(seq,v,out))
            # A separate post-session audit transfers no information to the protocol.
            audit.append(bits(p))
def one(c,ds,seed,q,log):
    t.send_frame(c,('start',ds));assert t.receive_frame(c)[0]
    ref,events=t.make_session(ds,seed,96)
    data=adapt(copy.deepcopy(ref),ds)
    guard=t.DirectGuard(type(data).query,t.Analyzer(type(data).query))
    lay=t.Layout(t.schema(ref))
    selector=PageSelector(data,guard,lay)
    states=[(copy.deepcopy(data),{},set()) for _ in ROUTES]
    checks=[]
    for i,(key,edits,args) in enumerate(events):
        reset=int(events[i-2][2][2]) if i and i%13==0 else None
        group=int(args[2])
        check=(i+1)%q==0
        close=i==len(events)-1
        t.apply_edits(ref,edits)
        if reset is not None:ref.errors[reset]=ref.seen[reset]=0
        exp=ref.query(*args)
        digest=t.runtime.digest(ref)
        order=list(range(len(states)))
        random.Random(f'{i}/{seed}/{ds}/{q}').shuffle(order)
        for k in order:
            protocol=ROUTES[k];client,cache,owed=states[k]
            t.apply_edits(client,edits)
            if reset is not None:client.errors[reset]=client.seen[reset]=0
            seq=len(checks)
            start=now()
            pages,writes=selector(client,args,lay)
            assert set(writes)=={('errors',group),('seen',group)}
            tx=[]
            for pid in pages:
                name=lay.keys[pid][0]
                if i and name in ('errors','seen'):continue
                b=t.legacy.page_blob(client,lay,pid)
                if cache.get(pid)!=b:tx.append((pid,b));cache[pid]=b
            skip=protocol=='skip' and reset is not None and bool(owed)
            clear=None if skip else reset
            if reset is not None:owed.discard(reset)
            owed.add(group)
            mode=2 if close or protocol=='eager' or check and protocol=='field' else int(check)
            up=t.send_frame(c,(seq,k,args,lay.shape if not i else None,tx,clear,mode,group if mode==1 else None))
            (received,v,out),down=t.receive_frame(c)
            assert received==seq
            for z,a,b in struct.iter_unpack('!Hdq',out):
                client.errors[z]=a;client.seen[z]=b;owed.discard(z)
            elapsed=now()-start
            joint=copy.deepcopy(client)
            for z in owed:joint.errors[z],joint.seen[z]=vals(ref,z)
            joint.__class__=type(ref)
            row=dict(dataset=ds,seed=seed,period=q,call=i+1,source=key,protocol=protocol,
                 order=seq%4,reset=reset,skipped=int(skip),return_ok=int(exp[0]==v),
                 client_ok=int(t.runtime.digest(joint)==digest),observed=int(check),
                 observed_ok=int(not check or vals(client,group)==vals(ref,group)),close=int(close),
                 flushed=int(not close or (not owed and bits(client)==bits(ref))),cells=len(out)//18,
                 up=up,down=down,elapsed_ns=elapsed)
            checks.append((bits(ref),row))
    t.send_frame(c,('audit',))
    audit=t.receive_frame(c)[0]
    for actual,(expected,row) in zip(audit,checks,strict=True):
        row['worker_ok']=int(actual==expected)
        row['ok']=int(all(row[n] for n in ('worker_ok','return_ok','client_ok','observed_ok','flushed')))
        if not row['ok'] and row['protocol']!='skip':raise AssertionError(row)
        log.append(row)
def main():
    token=secrets.token_bytes(32);log=[]
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(80)
        p=Process(target=server,args=(s.getsockname()[1],token));p.start()
        try:
            c,_=s.accept()
            with c:
                assert t.read_exact(c,len(token))==token
                c.settimeout(90);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                for ds in ('optdigits','bikeshare'):
                    for seed in range(5):
                        for q in (1,8,96):one(c,ds,seed,q,log)
                t.send_frame(c,None)
        finally:
            p.join(5)
            if p.is_alive():p.terminate();p.join()
    assert p.exitcode==0
    with (HERE/'calls.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=log[0]);w.writeheader();w.writerows(log)
    import pandas as pd
    df=pd.DataFrame(log)
    result=df.groupby(['dataset','period','protocol'])[['ok','cells','up','down','skipped','observed','observed_ok','flushed']].sum()
    print(result.to_string())
    result.to_csv(HERE/'summary.csv')
if __name__=='__main__':main()
