"""Secondary store coalescing. The schedule only exposes values at barriers."""
from fusion import *
import fusion,importlib.metadata as md
def server(s):
    while True:
        msg,_=recv(s)
        if msg is None:return
        spec,batch,patch,notice,killed,style=msg
        if spec:
            cls=lookup(spec);obj=cls();dirty=set()
        t=ns();writes=0
        dirty.difference_update(killed)
        for k,v in patch.items():obj[k]=v;dirty.discard(k)
        ans=[]
        if style=='register':
            buf={}
            for key,delta in batch:
                old=buf[key] if key in buf else obj[key]
                ans.append(old);buf[key]=old+delta
            for key,v in buf.items():obj[key]=v
            writes=len(buf);dirty.update(buf)
        else:
            for k,d in batch:ans.append(step(obj,k,d));dirty.add(k)
            writes=len(batch)
        keys=dirty if notice is None else dirty.intersection(notice)
        reply={k:obj[k] for k in keys}
        dirty.difference_update(reply)
        send(s,(ans,reply,ns()-t,writes))
def timed(s,work,spec,ref,arm):
    vals,ops,ends,obs,resets=work;cls=lookup(spec);o=make(cls,vals)
    t=ns()
    compiled=arm in ('Bound','Plain')
    if compiled:
        role=cached(step)
        ends=partition(len(ops),obs,resets)
    blocks=blockify(ops,ends,64);valid=set();i=0;up=down=svc=writes=0
    ans=[];observations={}
    for b in blocks:
        kill=[]
        if i in resets:
            z=resets[i];o[z]=vals[z]+1234;valid.discard(z);kill.append(z)
        last=i+len(b)-1;notice=None if last==len(ops)-1 else obs.get(last,())
        needed=({v[role] for v in b} if compiled else {k for k,d in b})-valid
        valid.update(needed);patch={k:o[k] for k in needed}
        style='register' if arm in ('Bound','Expert') else 'standard'
        up+=send(s,(spec if not i else '',b,patch,notice,kill,style))
        (result,delta,cost,count),n=recv(s);ans.extend(result);down+=n;svc+=cost;writes+=count
        for k,v in delta.items():o[k]=v
        if last in ends:observations[last]={k:o[k] for k in obs[last]}
        i=last+1
    elapsed=ns()-t
    assert (ans,observations,dict(o.items()))==ref
    return elapsed,up,down,svc,writes
if __name__=='__main__':
    sys.path.insert(0,str(D.parent/'SAF/extended/realworld/workloads'))
    import workloads
    data=workloads.data('optdigits')[0]
    cached(step)
    with channel(server,cores=(14,24)) as s,(D/'promoted.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('spec seed length rep order arm ns up down service writes'.split())
        for seed in range(5301,5321):
            for length in (8,32,128):
                rng=random.Random(seed*40+length)
                vals=task(data,seed)[0];keys=rng.sample(list(vals),40)
                seq=[(rng.choice(keys[:(5 if i%4 else 40)]),rng.randint(1,19)) for i in range(length*8)]
                ends=set(range(length-1,len(seq),length))
                obs={i:(seq[i][0],keys[0]) for i in ends}
                edits={i:seq[i-3][0] for i in (length*2,length*4,length*6)}
                work=vals,seq,ends,obs,edits
                # Existing keys, disjoint value intervals and no intermediate
                # externally visible writes. Summed increments remain in range.
                assert len(seq)*19+1234+1024<100000
                for spec in SPECS:
                    g=reference(spec,work)
                    if seed==5301:timed(s,work,spec,g,'Bound')
                    for r in range(3):
                        arms=['Hand','Expert','Bound','Plain'];rng.shuffle(arms)
                        for j,a in enumerate(arms):w.writerow([spec,seed,length,r,j,a,*timed(s,work,spec,g,a)])
            print(seed,flush=True);f.flush()

