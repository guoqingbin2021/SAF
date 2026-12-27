"""Independent UCI dataset. The range of the selected neighbor is a supplied certificate."""
import io,zipfile,inspect,types,ast
from functools import lru_cache
import bridge as b
from bridge import *
from pathlib import Path
import hashlib
ARCHIVE='1e02bea023613c2b11c9492f6f34caf975420455934f3527d270cee9a1f03b64'
URL='https://archive.ics.uci.edu/static/public/81/pen+based+recognition+of+handwritten+digits.zip'
@lru_cache(None)
def data():
    content=(D/'pendigits.zip').read_bytes()
    assert hashlib.sha256(content).hexdigest()==ARCHIVE
    with zipfile.ZipFile(io.BytesIO(content)) as source:
        x,y=[np.loadtxt(io.BytesIO(source.read('pendigits.'+a)),delimiter=',',dtype=np.uint8) for a in ['tra','tes']]
    assert x.shape==(7494,17) and y.shape==(3498,17)
    order=np.argsort(x[:,:16].sum(axis=1),kind='stable')
    ink=x[order,:16].sum(axis=1)
    edges=np.unique(np.quantile(ink,np.arange(1,32)/32,method='nearest'))
    borders=np.r_[0,np.searchsorted(ink,edges,side='left'),len(x)]
    return x[order],y,edges,borders
def make_pen(seed):
    x,y,e,h=data();g=len(h)-1
    assert min(np.diff(h))>0
    lo=(seed-3301)*len(y)//20;hi=(seed-3300)*len(y)//20
    start=int(np.random.default_rng(seed).integers(lo,hi-80+1))
    o=j.Triage()
    o.templates=x[:,:16].copy();o.labels=x[:,16].copy()
    o.errors=np.zeros(g);o.seen=np.zeros(g,dtype='i8')
    o.recent_images=o.templates[h[:-1]].copy()
    o.recent_labels=o.labels[h[:-1]].copy()
    events=[];cursor=h[:-1].copy()
    for i in range(80):
        z=y[start+i];pixels=z[:16].astype('i4');k=int(np.searchsorted(e,pixels.sum(),side='right'))
        edits=[]
        if i:
            prev,target,a,first,stop=events[i-1][2];pos=int(cursor[a])
            edits=[('templates',pos,prev.astype('u1')),('labels',pos,target)]
            cursor[a]=first+(pos-first+1)%(stop-first)
        reset=events[i-2][2][2] if i and i%13==0 else None
        events.append((f'pendigits.tes:{start+i+1}',edits,(pixels,int(z[-1]),k,int(h[k]),int(h[k+1])),reset))
    return o,events
original=j.init
def plan(o,mode):
    lay=t.Layout(t.schema(o));views=t.bind(o,lay)
    if mode in ('Hand','Logged'):
        rule=('NotEq',(0,1),(('errors',2),('seen',2)))
        def hand(obj,args,layout):
            lo,hi=args[3:]
            p=[]
            for name in ('templates','labels'):
                width=getattr(obj,name).strides[0]
                base=layout.bases[name]
                p.extend(range(base+lo*width//4096,base+1+(hi*width-1)//4096))
            p.extend([layout.bases['errors'],layout.bases['seen']])
            return p,[(field,args[2]) for field in F]
        return lay,views,hand,rule,F
    # The trusted kernel fits the neighbor index to exactly templates[start:stop].
    # Returns are in [0, stop-start). Validate the package-level binding via the manifest.
    a=t.Analyzer(j.Triage.query);guard=t.DirectGuard(j.Triage.query,a)
    pattern="_R.ps(_R.pa(_ROOT, 'labels'), start + nearest)"
    assert a.plan_src.count(pattern)==1 and a.write_fields==set(F) and not guard.fallback
    # Only the recorder expression changes. The actual classifier stays untouched.
    expanded=a.plan_src.replace(pattern,pattern.replace('start + nearest','slice(start, stop, None)'))
    proxy=types.SimpleNamespace(fallback=False,analyzer=types.SimpleNamespace(plan_src=expanded))
    selector=t.PageSelector(o,proxy,lay)
    return lay,views,selector,j.callback(j.Triage.notify,a.write_fields),j.resets(j.Triage.reset,a.write_fields)
def mismatch(o,events):
    lay,_,fn,_,_=original(o,'Hand')
    missing=bad=extra=0
    for _,_,args,_ in events:
        lo,hi=args[3:]
        p,_=fn(o,args,lay)
        req=set()
        for f in ['labels','templates']:
            w=getattr(o,f).strides[0];base=lay.bases[f]
            req.update(range(base+lo*w//4096,base+1+(hi*w-1)//4096))
        missing+=int(bool(req-set(p)))
        bad+=int(max(p)>=len(lay.keys))
        extra+=int(any(q<len(lay.keys) and q not in req and lay.keys[q][0] not in F for q in p))
    return missing,bad,extra
def run():
    j.init=plan
    t.pin(12)
    token=secrets.token_bytes(32)
    with j.threadpool_limits(limits=1),socket.socket() as listener:
        j.hot()
        listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(180)
        proc=mp.Process(target=j.remote,args=(listener.getsockname()[1],token));proc.start()
        try:
            s,_=listener.accept()
            with s,(D/'pen.csv').open('w',newline='') as stream,(D/'layout.csv').open('w',newline='') as layout:
                s.settimeout(180);s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert t.read_exact(s,len(token))==token
                v=csv.writer(layout);v.writerow(['seed','noncoverage','bad_id','extra'])
                w=None
                for seed in range(3301,3321):
                    o,events=make_pen(seed)
                    v.writerow([seed,*mismatch(o,events)])
                    ref=j.golden(o,events)
                    for rep in range(3):
                        arms=[(arm,h) for arm in ['Hybrid','Joint','Hand','Logged','Local'] for h in (0,1)]
                        random.Random(seed*123+rep).shuffle(arms)
                        for order,(arm,h) in enumerate(arms):
                            rows=run_one(s,seed,rep,order,arm,h,o,events,ref)
                            if w is None:w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader()
                            w.writerows(rows);stream.flush()
                    print(seed,flush=True)
                t.send_frame(s,None)
        finally:
            proc.join(5)
            if proc.is_alive():proc.terminate();proc.join()
        assert proc.exitcode==0
if __name__=='__main__':run()

