"""Two local processes over TCP, controlled ordinary read-only instances."""
import sys,socket,random,secrets,multiprocessing as mp,hashlib,pickle,time,csv
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'SAF/extended/realworld/workloads'))
from keyplan import read_plan,patch
import numpy as np
import workloads,psutil
ns=time.perf_counter_ns
def objects():
    import networkx as nx
    from astropy.io.votable.ucd import UCDWords
    from dask.highlevelgraph import MaterializedLayer
    from scipy.cluster.hierarchy import DisjointSet
    from nltk.probability import DictionaryProbDist
    g=nx.les_miserables_graph()
    graph=nx.convert_node_labels_to_integers(g)
    edges=list(graph.edges())
    # Fresh receivers so the edge-view cache used by the generator is not present.
    graph=nx.Graph(edges);directed=nx.DiGraph(edges)
    ids=list(range(len(graph)))
    for name in ('has_edge','get_edge_data','has_node','__contains__'):
        yield graph,name,ids,2 if name in ('has_edge','get_edge_data') else 1
    for name in ('has_predecessor','has_successor'):yield directed,name,ids,2
    for name in ('has_edge','get_edge_data'):yield nx.MultiGraph(edges),name,ids,2
    u=UCDWords()
    for name in ('get_description','normalize_capitalization'):yield u,name,sorted(u._descriptions),1
    a=workloads.data('optdigits')[0]
    chunks={i:a[i:i+32].copy() for i in range(0,len(a),32)}
    for name in ('__getitem__','__contains__'):yield MaterializedLayer(chunks),name,list(chunks),1
    yield DisjointSet(range(len(a))),'__contains__',list(range(len(a))),1
    # Empirical probabilities of distinct UCI digit row strings.
    from collections import Counter
    d=Counter(''.join(map(str,v)) for v in a)
    yield DictionaryProbDist({k:v/len(a) for k,v in d.items()}),'prob',list(d),1
def send(s,msg):
    b=pickle.dumps(msg,protocol=5)
    s.sendall(len(b).to_bytes(4)+b);return 4+len(b)
def read(s,n):
    data=bytearray()
    while len(data)<n:
        z=s.recv(n-len(data))
        if not z:raise EOFError
        data.extend(z)
    return data
def recv(s):
    n=int.from_bytes(read(s,4));return pickle.loads(read(s,n)),n+4
def serve(port,nonce):
    psutil.Process().cpu_affinity([22])
    list(objects())
    with socket.create_connection(('127.0.0.1',port),timeout=180) as s:
        s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        s.sendall(nonce)
        while True:
            req,_=recv(s)
            if req is None:break
            header,args,initial,entries=req
            if header:
                cls,name=header
                o=object.__new__(cls);vars(o).update(initial)
            for f,k,v in entries:vars(o)[f][k]=v
            answer=getattr(o,name)(*args)
            send(s,answer)
def session(s,arm,o,name,qs,gold,cache):
    start=ns()
    if arm=='Auto':plan=read_plan(type(o),name)
    if arm=='Warm':plan=cache
    if arm=='Fields':fields=read_plan(type(o),name)[2]
    seen=set();setup=ns()-start;elapsed=up=down=count=0
    for i,args in enumerate(qs):
        start=ns()
        if arm=='Local':
            y=getattr(o,name)(*args)
        else:
            header=None if i else (type(o),name)
            if arm in ('Auto','Warm'):
                init,p=patch(o,plan,args,seen,i==0)
            else:
                init,p={},[]
                if i==0:init=vars(o) if arm=='Full' else {x:vars(o)[x] for x in fields}
            up+=send(s,(header,args,init,p));y,d=recv(s);down+=d
        elapsed+=ns()-start
        if isinstance(y,np.ndarray):ok=np.array_equal(y,gold[i])
        else:ok=type(y) is type(gold[i]) and y==gold[i]
        count+=int(ok)
    return [setup,elapsed,up,down,len(seen),len(qs),count]
def main():
    psutil.Process().cpu_affinity([20])
    objs=list(objects())
    plans=[]
    for o,n,ids,size in objs:
        plan=read_plan(type(o),n);plans.append(plan)
        print(type(o).__name__,n,plan,flush=True)
    nonce=secrets.token_bytes(32)
    with socket.socket() as l:
        l.bind(('127.0.0.1',0));l.listen();l.settimeout(180)
        proc=mp.Process(target=serve,args=(l.getsockname()[1],nonce));proc.start()
        try:
            s,_=l.accept()
            with s,(D/'keytest.csv').open('w',encoding='utf8',newline='') as f:
                s.settimeout(180);s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert read(s,len(nonce))==nonce
                w=csv.writer(f);w.writerow('seed workload name body axis rep order arm trace setup time up down distinct calls match'.split())
                for seed in range(3101,3121):
                    rng=random.Random(seed)
                    for ii,(o,n,ids,size) in enumerate(objs):
                        fn=getattr(o,n)
                        body=fn.__module__+'.'+fn.__qualname__
                        for axis in ('spread','hot'):
                            pool=ids if axis=='spread' else rng.sample(ids,4)
                            qs=[tuple([rng.choice(pool)]+[rng.choice(ids) for _ in range(size-1)]) for _ in range(32)]
                            h=hashlib.sha256(repr(qs).encode()).hexdigest()
                            before=pickle.dumps(vars(o),protocol=5)
                            gold=[fn(*a) for a in qs]
                            assert before==pickle.dumps(vars(o),protocol=5)
                            for rep in range(3):
                                arms=['Auto','Full','Fields','Warm','Local'];rng.shuffle(arms)
                                for order,arm in enumerate(arms):
                                    r=session(s,arm,o,n,qs,gold,plans[ii])
                                    w.writerow([seed,ii,type(o).__name__+'.'+n,body,axis,rep,order,arm,h]+r)
                                    assert r[-1]==r[-2],(ii,n)
                            assert before==pickle.dumps(vars(o),protocol=5)
                    f.flush();print(seed,flush=True)
                send(s,None)
        finally:
            proc.join(4)
            if proc.is_alive():proc.terminate();proc.join()
        assert proc.exitcode==0
if __name__=='__main__':main()

