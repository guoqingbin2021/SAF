"""Run five original methods in a persistent loopback TCP process.

This is a correctness audit. Full-state digests and validation add work to each
call. No elapsed-time, traffic reduction or read-slicing claim is made here.
"""
import collections
import csv
import hashlib
import io
import json
import multiprocessing as mp
import os
from pathlib import Path
import random
import secrets
import socket
import struct
import zipfile

HERE = Path(__file__).resolve().parent
if os.environ.get("SAF_EFFECT_CPUS"):
    import psutil
    cpus = [int(x) for x in os.environ["SAF_EFFECT_CPUS"].split(",")]
    psutil.Process().cpu_affinity(cpus)
from profiles import (PROFILES,BinaryHeap,PathBuffer,DisjointSet,MutableProbDist,DictionaryProbDist,
                      _AxesStack,apply,clone,image,patch)
from summary import Analyzer,compile_guarded,expected_bindings
EXT = HERE.parents[1]


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(',',':')).encode()


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def send(sock,obj):
    b = encode(obj)
    sock.sendall(struct.pack('!I',len(b)) + b)


def read(sock,n):
    b = bytearray()
    while len(b)<n:
        v = sock.recv(n-len(b))
        if not v:
            raise EOFError
        b.extend(v)
    return bytes(b)


def receive(sock):
    n, = struct.unpack('!I',read(sock,4))
    if not 0<n<2**20:
        raise ValueError('bad frame size')
    return json.loads(read(sock,n))


def worker(port,nonce):
    with socket.create_connection(('127.0.0.1',port),timeout=120) as s:
        s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        send(s,nonce)
        while True:
            msg = receive(s)
            if msg is None:
                return
            cmd = msg[0]
            if cmd=='open':
                p = PROFILES[msg[1]]
                assert p.pinned() and expected_bindings(p.fn)
                o = clone(p,msg[2])
                send(s,digest(image(p,o)))
            elif cmd=='apply':
                args = tuple(tuple(x) if type(x) is list else x for x in msg[1])
                assert p.valid(o,args) and expected_bindings(p.fn)
                result = p.fn(o,*args)
                # No worker-side effect discovery. Only the supplied plan
                # determines which poststate values cross back to the client.
                send(s,[result,patch(p,o,msg[2]),digest(image(p,o))])
            elif cmd=='check':
                # The full closing image is checked, never applied as a repair.
                send(s,image(p,o))
            else:
                raise ValueError('unknown command')


def inputs():
    env = json.loads((EXT/'v3/openapps/environment.json').read_text(encoding='utf8'))
    archive = EXT/'realworld/workloads/data/bikeshare.zip'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==env['sha256']['bike']
    with zipfile.ZipFile(archive) as z:
        data=[(int(r['hr']),int(r['cnt'])) for r in csv.DictReader(io.StringIO(z.read('hour.csv').decode()))]
    mass = collections.Counter()
    for h,n in data:
        mass[h] += n
    prob = {h:n/sum(mass.values()) for h,n in mass.items()}
    for seed in env['seeds']:
        ids = random.Random(seed).sample(range(len(data)),32)
        d = MutableProbDist(DictionaryProbDist(prob),list(range(24)),store_logs=False)
        a = []
        current = prob.copy()
        for i in ids:
            h = data[i][0]
            k = (h+1)%24
            current[h],current[k] = current[k],current[h]
            a.extend([(i,(h,current[h],False)),(i,(k,current[k],False))])
        yield seed, d, a
        yield seed, DisjointSet(), [(i,(data[i][0],)) for i in ids]
        yield seed, BinaryHeap(), [(i,(*data[i],bool(j%2))) for j,i in enumerate(ids)]
        yield seed, PathBuffer(), [(i,(data[i][1],(data[i][0],(data[i][0]+1)%24))) for i in ids]
        yield seed, _AxesStack(), [(i,(data[i][0],)) for i in ids]


def writes(records):
    return sorted({p for p,m in records if m in ('w','rw')})


def exercise(s):
    sessions,plans=[],{}
    for seed,oracle,calls in inputs():
        p, = [v for v in PROFILES.values() if v.cls is type(oracle)]
        label = p.fn.__qualname__
        new = compile_guarded(p.fn)
        old = Analyzer(p.fn)
        assert not (old.fallback or new.fallback)
        plans[label] = dict(source_sha=p.digest,fields=p.fields,base=old.plan_src,extension=new.plan_src)
        original = image(p,oracle)
        client = clone(p,original)
        send(s,['open',label,original])
        assert receive(s)==digest(original)
        run = dict(method=label,seed=seed,initial=original,steps=[])
        for i,args in calls:
            before = image(p,oracle)
            assert image(p,client)==before
            baseline = old.plan(oracle,args)
            events = new.plan(client,args)
            assert image(p,client)==before and image(p,oracle)==before
            predicted = writes(events)
            send(s,['apply',args,predicted])
            reference = p.fn(oracle,*args)
            after = image(p,oracle)
            result,cells,worker_hash = receive(s)
            assert type(result) is type(reference) and result==reference
            assert digest(after)==worker_hash
            apply(p,client,cells)
            assert image(p,client)==after
            run['steps'].append(dict(row=i,args=args,base=baseline,guarded=events,returned=result,
                 expected=reference,cells=cells,after=after,worker_digest=worker_hash,client_digest=digest(image(p,client))))
        send(s,['check'])
        run['closing']=receive(s)
        assert run['closing']==image(p,client)==image(p,oracle)
        sessions.append(run)
    (HERE/'plans.json').write_text(json.dumps(plans,indent=2)+'\n',encoding='utf8')
    (HERE/'sessions.json').write_bytes(encode(sessions)+b'\n')
    print(len(sessions),'TCP sessions',sum(len(t['steps']) for t in sessions),'calls')


def main():
    with socket.socket() as srv:
        srv.bind(('127.0.0.1',0))
        srv.listen(1)
        srv.settimeout(120)
        token = secrets.token_hex(32)
        process=mp.get_context('spawn').Process(target=worker,args=(srv.getsockname()[1],token))
        process.start()
        try:
            c,_ = srv.accept()
            with c:
                c.settimeout(120)
                c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert receive(c)==token
                exercise(c)
                send(c,None)
        finally:
            process.join(8)
            if process.is_alive():
                process.terminate()
                process.join()
        assert process.exitcode==0


if __name__=='__main__':
    main()
