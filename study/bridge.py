"""Companion driver uses the unchanged reference, serializer and worker in confirm."""
from pathlib import Path
import sys,random,copy,hashlib,csv,multiprocessing as mp,socket,secrets
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'confirm'))
import joint as j
from joint import t,ns,OPS,F,np
def windows(seed):
    # Reuse original stratification with genuinely new RNG seeds. The corpus is shared.
    train,test,edges,breaks=j.data('optdigits')
    lo=(seed-3101)*len(test)//20
    hi=(seed-3100)*len(test)//20
    rng=np.random.default_rng(seed)
    start=int(rng.integers(lo,hi-80+1))
    obj,old=j.session(2001) # base training arrays independent of window
    events=[];cursor=breaks[:-1].copy()
    for i in range(80):
        idx=start+i
        x=test[idx,:64].astype(np.int32)
        g=int(np.searchsorted(edges,x.sum(),side='right'))
        args=x,int(test[idx,64]),g,int(breaks[g]),int(breaks[g+1])
        edits=[]
        if i:
            pix,label,k,a,b=events[-1][2];pos=int(cursor[k])
            edits=[('templates',pos,pix.astype(np.uint8)),('labels',pos,label)]
            cursor[k]=a+(pos-a+1)%(b-a)
        reset=events[i-2][2][2] if i and i%13==0 else None
        events.append(('optdigits.tes:'+str(idx+1),edits,args,reset))
    return obj,events
class Bound:
    """Specialize only unit-stride contiguous slices plus one-page reads.
    Inputs only. Invalidate the page of every observed local row store."""
    def __init__(self,o):
        lay,views,p,self.rule,self.killed=j.init(o,'Joint')
        if any(k not in ('range','page') for k,*_ in p.ops):raise ValueError()
        self.guard=p
        self.ranges=[(base,l,r,width,n) for k,base,l,r,width,n in p.ops if k=='range']
        self.fixed=[b for k,b,*_ in p.ops if k=='page']
        self.layout=lay;self.views=views;self.writes=tuple(p.writes)
    def select(self,obj,args,lay):
        # Executed per call. No values from unobserved edits are assumed fresh.
        self.guard.validate(obj,args,lay)
        pages=[]
        for base,l,r,width,n in self.ranges:
            lo,hi=args[l],args[r]
            if type(lo)!=int or type(hi)!=int or not 0<=lo<hi<=n:raise ValueError()
            pages.extend(range(base+lo*width//4096,base+1+(hi*width-1)//4096))
        pages.extend(self.fixed)
        out=[]
        for f,jj,size in self.writes:
            v=args[jj]
            if type(v)!=int or not 0<=v<size:raise ValueError()
            out.append((f,v))
        return pages,out
def invalidate(o,lay,cache,edits):
    for name,idx,_ in edits:
        a=getattr(o,name);step=a.strides[0]
        if type(idx)!=int or idx<0 or idx>=len(a) or not a.flags.c_contiguous:raise ValueError()
        base=lay.bases[name]
        for k in range(idx*step//4096,1+((idx+1)*step-1)//4096):cache.discard(base+k)
def run_one(s,seed,rep,order,arm,warm,initial,events,ref):
    o=copy.deepcopy(initial)
    auto=arm in ['Hybrid','Skip','Tracked']
    local=arm=='Local'
    def prepare():
        if arm in ('Hybrid','Skip'):
            c=Bound(o)
            return c.layout,c.views,c.select,c.rule,c.killed
        return j.init(o,'Joint' if arm=='Tracked' else arm)
    if warm and not local:cached=prepare()
    start=ns()
    if not local:
        if warm:
            lay=t.Layout(t.schema(o));views=t.bind(o,lay)
            select,rule,killed=cached[2:]
        else:lay,views,select,rule,killed=prepare()
        first=list(range(len(views)))
        mutable=frozenset(lay.bases[f] for f in F)
        rule=(rule[0],rule[1],tuple((sys.intern(f),k) for f,k in rule[2]))
        killed=tuple(sys.intern(f) for f in killed)
    pending=set();cache=set() if auto else {}
    setup=0 if local else ns()-start
    rows=[]
    for i,e in enumerate(events):
        source,edits,args,reset=e
        truth,obs,bits,end=ref[i]
        last=i==len(events)-1
        j.activate(o,e)
        up=down=sent=hit=0
        start=ns()
        if local:
            planned=start;y=o.query(*args)
        else:
            if arm=='Logged':
                pages=first if i==0 else [lay.bases[f]+z*getattr(o,f).strides[0]//4096 for f,z,v in edits]
                writes=[(f,args[2]) for f in F]
            else:
                pages,writes=select(o,args,lay)
                if auto and arm!='Skip':invalidate(o,lay,cache,edits)
            writes=[(sys.intern(f),z) for f,z in writes]
            planned=ns()
            changes=[];patches=[]
            for pid in pages:
                if i and pid in mutable:continue
                if auto:
                    if pid in cache:hit+=1;continue
                    blob=views[pid].tobytes()
                    cache.add(pid)
                else:
                    blob=views[pid].tobytes()
                    if cache.get(pid)==blob:hit+=1;continue
                    cache[pid]=blob
                changes.append((pid,blob))
            if reset is not None:
                for f in killed:
                    pending.discard((f,reset))
                    patches.append((f,reset,int(getattr(o,f)[reset])))
            pending.update(writes)
            header=(lay.shape,rule) if not i else None
            up=t.send_frame(s,(i,header,args,changes,writes,patches,0,last))
            (idx,y,out,kernel),down=t.receive_frame(s)
            assert idx==i
            for f,z,v in out:
                getattr(o,f)[z]=v;pending.discard((f,z))
            sent=len(changes)
        note=o.notify(y,args[1],args[2]);elapsed=ns()-start
        rows.append(dict(seed=seed,rep=rep,order=order,arm=arm,warm=warm,i=i,source=source,up=up,down=down,sent=sent,hit=hit,
                    plan=planned-start,time=elapsed,setup=setup if not i else 0,
                    output=int(y==truth),read=int(j.observe(note)==j.observe(obs)),closed=int(not last or j.full(o)==end)))
    if not local:
        t.send_frame(s,('audit',));worker,_=t.receive_frame(s)
    for i,row in enumerate(rows):
        row['counter']=int(local or worker[i]==ref[i][2])
        row['ok']=min(row[k] for k in ('output','read','closed','counter'))
        if arm!='Skip':assert row['ok'],row
    return rows
if __name__=='__main__':
    t.pin(12)
    token=secrets.token_bytes(32)
    with j.threadpool_limits(limits=1),socket.socket() as listener:
        j.hot()
        listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(180)
        p=mp.Process(target=j.remote,args=(listener.getsockname()[1],token));p.start()
        try:
            s,_=listener.accept()
            with s, (D/'bridge.csv').open('w',newline='') as stream:
                s.settimeout(180);s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert t.read_exact(s,len(token))==token
                w=None
                for seed in range(3101,3121):
                    o,e=windows(seed);ref=j.golden(o,e)
                    for rep in range(4):
                        modes=[(arm,h) for arm in ('Hybrid','Tracked','Joint','Hand','Logged','Local') for h in (0,1)] if rep!=3 else [('Skip',0)]
                        random.Random(f'bridge-{seed}-{rep}').shuffle(modes)
                        for order,(arm,h) in enumerate(modes):
                            rows=run_one(s,seed,rep,order,arm,h,o,e,ref)
                            if w is None:w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader()
                            w.writerows(rows);stream.flush()
                    print(seed,flush=True)
                t.send_frame(s,None)
        finally:
            p.join(5)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0

