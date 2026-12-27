"""Session-local, trusted parent and child. Use only on a trusted host."""
import socket,struct,secrets,sys,pickle,multiprocessing as mp,contextlib,psutil
from pathlib import Path
from time import perf_counter_ns as ns
D=Path(__file__).resolve().parent
def send(s,msg):
    b=pickle.dumps(msg,protocol=5)
    s.sendall(struct.pack('!I',len(b))+b)
    return len(b)+4
def read(s,n):
    b=bytearray()
    while len(b)<n:
        r=s.recv(n-len(b))
        if not r:raise EOFError
        b.extend(r)
    return b
def recv(s):
    n=struct.unpack('!I',read(s,4))[0]
    if n>33554432:raise ValueError(n)
    return pickle.loads(read(s,n)),4+n
def child(port,token,handler,core):
    psutil.Process().cpu_affinity([core])
    with socket.create_connection(('127.0.0.1',port),timeout=180) as s:
        s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        s.sendall(token); handler(s)
@contextlib.contextmanager
def channel(handler,cores=(14,18)):
    psutil.Process().cpu_affinity([cores[0]])
    with socket.socket() as l:
        l.bind(('127.0.0.1',0));l.listen(1);l.settimeout(180)
        nonce=secrets.token_bytes(32)
        p=mp.get_context('spawn').Process(target=child,args=(l.getsockname()[1],nonce,handler,cores[1]));p.start()
        try:
            s,_=l.accept()
            with s:
                s.settimeout(180)
                if not secrets.compare_digest(read(s,len(nonce)),nonce):raise RuntimeError()
                s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                yield s
                send(s,None)
        finally:
            p.join(4)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0

