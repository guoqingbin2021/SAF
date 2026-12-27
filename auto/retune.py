"""Paired time to select a projection and pack a new input. Uses stable objects."""
import recipe as r
from recipe import ns,D,csv,random,pack,hashlib
from panel import panel
import pickle
def token(o,op,keys):
    # Guard within one process and one immutable receiver epoch. A changed
    # epoch is notified explicitly. A cheap descriptor never proves immutability.
    return type(o),id(o),op,id(getattr(type(o),op,None)),len(keys),tuple(sorted((k,type(v).__name__) for k,v in getattr(o,'__dict__',{}).items()))
def rebuild(o,op,keys):
    # Never calibrate a potentially mutating lookup on the running object.
    if len(keys)<32:return None
    try:v=pickle.loads(pack(o))
    except Exception:
        # For cyclic objects, create a public copy and check its representation.
        try:
            v=type(o)()
            for k,val in o.items():v[k]=val
            if r.snapshot(o)!=r.snapshot(v):return None
        except Exception:return None
    plan,_,_=r.search(v,op,keys)
    if not plan:return None
    label=plan[0]
    return label,r.index(o,op,label,keys)
def one(o,op,keys,ref,current,q,mode):
    start=ns()
    key=token(o,op,keys)
    if mode=='Cached' and key==current[0]:
        selected=current[1]
    else:selected=rebuild(o,op,keys)
    if selected:
        label,f=selected
        payload=pack(f(q))
    else:label='refuse';payload=b''
    elapsed=ns()-start
    if selected:
        obj=r.restore(type(o),label,pickle.loads(payload),len(keys))
        assert [r.observe(obj,op,k) for k in q]==ref
    return elapsed,label,len(payload)
def main():
    with (D/'retune.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('package cls op seed rep order arm ns rule payload digest'.split())
        for pkg,cls,builder,keys in panel():
            for op in ['__contains__','__getitem__']:
                o=builder();plan=rebuild(o,op,keys)
                current=(token(o,op,keys),plan)
                print(pkg,cls,op,plan and plan[0],flush=True)
                for seed in range(6101,6121):
                    rng=random.Random(str((pkg,cls,seed,op)))
                    q=rng.sample(keys,min(len(keys),32));ref=[r.observe(o,op,k) for k in q] if plan else None
                    for rep in range(3):
                        arms=['Fresh','Cached'];rng.shuffle(arms)
                        m=[]
                        for i,a in enumerate(arms):
                            dt,name,n=one(o,op,keys,ref,current,q,a)
                            m.append((name,n))
                            w.writerow([pkg,cls,op,seed,rep,i,a,dt,name,n,hashlib.sha256(pack(q)).hexdigest()])
                        assert m[0]==m[1]
                fp.flush()
if __name__=='__main__':main()

