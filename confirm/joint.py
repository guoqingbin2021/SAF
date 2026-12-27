"""Trusted local TCP only. Time paired sessions and separately inject transfer faults."""
from pathlib import Path
import sys
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parent/'SAF/extended/v6/joint'))
from application import *
import workloads

import ast,copy,csv,hashlib,json,multiprocessing as mp,operator,platform,random,secrets,socket
import threadpoolctl,scipy
from threadpoolctl import threadpool_limits
sys.path.insert(0,str(HERE.parents[1]/'v5'))
import caps

def triage(raw):
    # Retain the original two auxiliary buffers unused by Triage.query.
    obj=Triage()
    vars(obj).update(vars(raw))
    return obj

def make_session(dataset, seed, calls=80):
    """Return the entry state and an ordered list of (source key, local edits, call args)."""
    rng = np.random.default_rng(seed)
    obj = workloads.CLASSES[dataset]()
    if dataset == "optdigits":
        train, test, edges, breaks = data(dataset)
        low = 0
        size = len(test)
    else:
        slots, values, rows = data(dataset)
        low = int(np.searchsorted(slots, 365 * 24))
        size = len(slots) - low
    begin, end = low + (seed-2001) * size // 20, low + (seed-2000) * size // 20
    start = int(rng.integers(begin, end - calls + 1))
    events = []
    if dataset == "optdigits":
        obj.templates = np.ascontiguousarray(train[:, :64])
        obj.labels = np.ascontiguousarray(train[:, 64])
        centers = (breaks[:-1] + breaks[1:]) // 2
        obj.recent_images = obj.templates[centers].copy()
        obj.recent_labels = obj.labels[centers].copy()
        groups = len(centers)
        for idx in range(start, start + calls):
            pixels = test[idx, :64].astype(np.int32)
            group = int(np.searchsorted(edges, pixels.sum(), side="right"))
            prev = test[idx - 1] if idx else None
            edits = []
            if prev is not None:
                previous_group = int(np.searchsorted(edges, prev[:64].sum(), side="right"))
                edits = [
                    ("recent_images", previous_group, prev[:64].copy()),
                    ("recent_labels", previous_group, prev[64]),
                ]
            args = (pixels, int(test[idx, 64]), group, int(breaks[group]), int(breaks[group + 1]))
            events.append((f"optdigits.tes:{idx+1}", edits, args))
    else:
        groups = 24
        obj.counts = np.full(slots[-1] + 1, np.nan, dtype=np.float64)
        obj.counts[slots[:start]] = values[:start]
        offsets = np.array([1, 24, 48, 72, 96, 120, 144, 168, 336, 504, 672, 840, 1008, 1176, 1344])
        for idx in range(start, start + calls):
            slot = int(slots[idx])
            args = (slot - offsets, int(values[idx]), slot % 24)
            edits = [("counts", int(slots[idx - 1]), int(values[idx - 1]))]
            events.append((rows[idx]["dteday"] + f"T{slot%24:02d}:00", edits, args))
    obj.errors = np.zeros(groups, dtype=np.float64)
    obj.seen = np.zeros(groups, dtype=np.int64)
    return obj, events

def session(seed):
    obj,events=make_session('optdigits',seed,80)
    _,_,edges,breaks=data('optdigits')
    changes=[]
    cursor=breaks[:-1].copy()
    for i,(source,_,args) in enumerate(events):
        edits=[]
        if i:
            pixels,target,g,lo,hi=events[i-1][2]
            pos=int(cursor[g])
            edits=[('templates',pos,pixels.astype(np.uint8)),('labels',pos,target)]
            cursor[g]=lo+(pos-lo+1)%(hi-lo)
        # Rotating reset in the benchmark application. No look-ahead.
        reset=events[i-2][2][2] if i and i%13==0 else None
        changes.append((source,edits,args,reset))
    return triage(obj),changes


TIMED=['Fields','PageSync','Warm','Local','Joint','Repeat','FullCache','NoCache','Eager','WholeStats','Hand','Logged']
FAULTS=['Clobber','NoNotify','Stale']
F=('errors','seen')
OPS={'Eq':operator.eq,'NotEq':operator.ne,'Lt':operator.lt,'GtE':operator.ge}

def stats(o):
    return o.errors.tobytes()+o.seen.tobytes()

def full(o):
    b=hashlib.sha256()
    for field in sorted(vars(o)):b.update(getattr(o,field).tobytes())
    return b.hexdigest()

def activate(obj,changes):
    _,edits,args,reset=changes
    t.apply_edits(obj,edits)
    if reset is not None:obj.reset(reset)
    return args

def golden(initial,events):
    o=copy.deepcopy(initial);out=[]
    for e in events:
        args=activate(o,e)
        y=o.query(*args)
        obs=o.notify(y,args[1],args[2])
        out.append((y,obs,stats(o),full(o)))
    return out

def init(o,mode):
    layout=t.Layout(t.schema(o));views=t.bind(o,layout)
    if mode in ('Hand','Logged'):
        rule=('NotEq',(0,1),(('errors',2),('seen',2)))
        def select(obj,args,lay):
            start,stop=args[3:]
            pid=lay.bases['templates']
            pages=list(range(pid+start//64,pid+(stop-1)//64+1))
            pages.extend((lay.bases['labels'],lay.bases['errors'],lay.bases['seen']))
            return pages,[(field,args[2]) for field in F]
        return layout,views,select,rule,F
    an=t.Analyzer(Triage.query)
    guard=t.DirectGuard(Triage.query,an)
    require(not guard.fallback and an.write_fields==set(F))
    selector=t.PageSelector(o,guard,layout)
    require(selector.elided==[('labels','start + nearest')])
    rule=callback(Triage.notify,an.write_fields)
    killed=resets(Triage.reset,an.write_fields)
    if mode in ('FullCache','Fields'):
        fixed=layout.ids_for(an.read_fields|an.write_fields) if mode=='Fields' else list(range(len(views)))
        def select(obj,args,lay):
            return fixed,[(field,int(args[pos])%size) for field,pos,size in selector.writes]
    elif mode=='Repeat':
        # Replay the unlowered original recorder before identical page selection.
        # Check its actual label row is on the same transferred page.
        def select(obj,args,lay):
            paths=guard.plan(obj,args)
            require(len(paths)==4 and paths[1][0][0][1]=='labels')
            label=int(paths[1][0][-1][1])
            require(args[3]<=label<args[4])
            pages,writes=selector(obj,args,lay)
            require(lay.bases['labels']+label//4096 in pages)
            return pages,writes
    else:select=selector
    return layout,views,select,rule,killed

def hot():
    x=Triage()
    x.templates=np.arange(128*64,dtype=np.uint8).reshape(128,64)
    x.labels=np.zeros(128,dtype=np.uint8)
    x.errors=np.zeros(32);x.seen=np.zeros(32,dtype=np.int64)
    for i in range(5):x.query(x.templates[0].astype(np.int32),0,0,0,128)

def remote(port,token):
    t.pin(14)
    with threadpool_limits(limits=1),socket.create_connection(('127.0.0.1',port),timeout=180) as s:
        hot();s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        s.sendall(token)
        while True:
            req,_=t.receive_frame(s)
            if req is None:return
            if req[0]=='audit':
                t.send_frame(s,audit)
                continue
            i,header,args,upload,writes,patches,policy,last=req
            if header is not None:
                desc,rule=header
                obj=triage(t.skeleton('optdigits',desc))
                memory=t.bind(obj,t.Layout(desc))
                pending=set();audit=[]
            for pid,blob in upload:memory[pid][:]=blob
            for field,pos,val in patches:
                getattr(obj,field)[pos]=val
                pending.discard((field,pos))
            kt=ns();y=obj.query(*args);kernel=ns()-kt
            pending.update(writes)
            cmp,sides,slots=rule
            vals=(y,args[1],args[2])
            read=OPS[cmp](vals[sides[0]],vals[sides[1]])
            if last or policy in (1,5):
                due=pending.copy()
            elif read and policy in (2,4):
                due=pending.copy()
            elif read and policy!=3:
                due=pending.intersection((f,vals[j]) for f,j in slots)
            else:due=set()
            out=([(f,None,getattr(obj,f).copy()) for f in F] if policy in (4,5) and due
                 else [(f,z,int(getattr(obj,f)[z])) for f,z in sorted(due)])
            pending.difference_update(due)
            t.send_frame(s,(i,y,out,kernel))
            # Independent side channel, read after the entire timed session.
            audit.append(stats(obj))

def observe(x):
    return '' if x is None else '{},{}'.format(int(x[0]),int(x[1]))

def one(s,seed,rep,order,mode,initial,events,ref):
    obj=copy.deepcopy(initial)
    rows=[]
    # Warm binding pays for concrete page views each session, reusing only schema plans.
    cached=init(obj,'Joint') if mode=='Warm' else None
    start=ns()
    local=(mode=='Local')
    if not local:
        if cached:
            lay=t.Layout(t.schema(obj));views=t.bind(obj,lay)
            select,rule,killed=cached[2:]
        else:lay,views,select,rule,killed=init(obj,mode)
        first=list(range(len(views)))
        mutable=frozenset(lay.bases[f] for f in F)
        # Identical names should have identical pickle memoization on all arms.
        rule=(rule[0],rule[1],tuple((sys.intern(f),j) for f,j in rule[2]))
        killed=tuple(sys.intern(f) for f in killed)
        policy={'Eager':1,'WholeStats':2,'NoNotify':3}.get(mode,0)
    pending=set();cache={}
    setup=0 if local else ns()-start
    for i,e in enumerate(events):
        source,_,args,reset=e
        truth,true_obs,bits,truth_end=ref[i]
        last=i==len(events)-1
        activate(obj,e)
        up=down=sent=read_pages=hits=dirty=written=overwrites=conflict=0
        start=ns()
        if local:
            planned=start
            y=obj.query(*args)
        else:
            if mode=='Logged':
                pages=(first if not i else [lay.bases[f]+z*getattr(obj,f).strides[0]//4096 for f,z,v in e[1]])
                writes=[(f,args[2]) for f in F]
            else:pages,writes=select(obj,args,lay)
            writes=[(sys.intern(f),z) for f,z in writes]
            planned=ns()
            changes=[];patches=[]
            for pid in pages:
                if i and pid in mutable:continue
                read_pages+=1
                blob=views[pid].tobytes()
                if pid in cache and mode!='NoCache':
                    if cache[pid]==blob or mode=='Stale':
                        hits+=1;continue
                    dirty+=1
                changes.append((pid,blob))
                if mode!='NoCache':cache[pid]=blob
            if reset is not None:
                conflict=int(any(f in killed and z!=reset for f,z in pending))
                for field in killed:
                    overwrites+=int((field,reset) in pending)
                    pending.discard((field,reset))
                    if mode in ('Clobber','PageSync'):
                        if mode=='PageSync':assert not pending
                        pid=lay.bases[field]
                        changes.append((pid,views[pid].tobytes()))
                    else:patches.append((field,reset,int(getattr(obj,field)[reset])))
            if mode=='PageSync':policy=5 if (i+1)%13==0 else 4
            pending.update(writes)
            header=(lay.shape,rule) if i==0 else None
            up=t.send_frame(s,(i,header,args,changes,writes,patches,policy,last))
            (idx,y,out,kernel),down=t.receive_frame(s)
            assert idx==i
            for f,z,v in out:
                if z is None:
                    getattr(obj,f)[:]=v
                    pending={p for p in pending if p[0]!=f}
                else:
                    getattr(obj,f)[z]=v
                    pending.discard((f,z))
            written=len(out)
            sent=len(changes)
        seen=obj.notify(y,args[1],args[2])
        elapsed=ns()-start
        # Check the client's complete local observations outside the timer.
        current=stats(obj)
        rows.append(dict(seed=seed,rep=rep,order=order,mode=mode,i=i,source=source,
            target=args[1],group=args[2],start=args[3],stop=args[4],pred=y,expected=truth,
            notice=observe(seen),expect_notice=observe(true_obs),
            reset=reset if reset is not None else -1,overwritten=overwrites,
            conflict=conflict,examined=read_pages,hit=hits,stale=dirty,sent=sent,
            returned=written,pending=len(pending),upload=up,download=down,
            kernel_ns=0 if local else kernel,plan_ns=planned-start,elapsed_ns=elapsed,setup_ns=setup if not i else 0,
            expect_stats=hashlib.sha256(bits).hexdigest(),
            client_stats=hashlib.sha256(current).hexdigest(),
            end=full(obj) if last else '',expected_end=truth_end if last else ''))
    if local:worker=[item[2] for item in ref]
    else:
        t.send_frame(s,('audit',));worker,_=t.receive_frame(s)
    for row,actual in zip(rows,worker,strict=True):
        row['worker_stats']=hashlib.sha256(actual).hexdigest() if not local else ''
        row['ok']=int((local or row['worker_stats']==row['expect_stats']) and
             row['pred']==row['expected'] and row['notice']==row['expect_notice'] and
             row['end']==row['expected_end'])
        if mode in TIMED and not row['ok']: raise AssertionError(row)
    return rows

def run(limited=False):
    name='joint'
    metadata='limited' if limited else 'meta'
    t.pin(12)
    token=secrets.token_bytes(32)
    with threadpool_limits(limits=1),socket.socket() as listener:
        hot()
        listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(180)
        p=mp.Process(target=remote,args=(listener.getsockname()[1],token));p.start()
        try:
            s,_=listener.accept()
            with s, (OUT/(name+'.csv')).open('w',newline='') as stream:
                s.settimeout(180);s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert t.read_exact(s,len(token))==token
                assert caps.bind_cap(12,39 if limited else 0)==(39 if limited else 0)
                assert t.psutil.Process(p.pid).cpu_affinity()==[14]
                before=caps.calibrate(3)
                writer=None
                for seed in range(2001,2021):
                    obj,events=session(seed)
                    ref=golden(obj,events)
                    for rep in range(3):
                        modes=(TIMED if rep<3 else FAULTS).copy()
                        if limited:modes=['Local','Joint']
                        random.Random(f'joint-{seed}-{rep}').shuffle(modes)
                        for order,mode in enumerate(modes):
                            rows=one(s,seed,rep,order,mode,obj,events,ref)
                            if writer is None:
                                writer=csv.DictWriter(stream,fieldnames=rows[0])
                                writer.writeheader()
                            writer.writerows(rows)
                            stream.flush()
                        print(seed,rep,flush=True)
                after=caps.calibrate(3)
                t.send_frame(s,None)
        finally:
            p.join(8)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0

if __name__=='__main__':run()
