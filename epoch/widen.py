"""Paired shadow replay on the original test census. Use only locally produced trusted captures."""
import sys,os,ast,inspect,textwrap,csv,random,hashlib,subprocess,pickle,json,warnings,collections
from pathlib import Path
D=Path(__file__).resolve().parent;E=D.parent
sys.path.insert(0,str(E/'auto'))
import wire as w,observer as ob
import numpy as np
from channel import ns
def shrink(before,after):
    delta={};partial={}
    for k,v in after.items():
        b=before.get(k)
        if k in before and ob.same(b,v):continue
        if type(b)==type(v)==np.ndarray and b.dtype==v.dtype and b.flags.c_contiguous and v.flags.c_contiguous and b.shape==v.shape and b.nbytes>=512:
            x,y=b.tobytes(),v.tobytes()
            blocks=[(j,y[j:j+128]) for j in range(0,len(y),128) if x[j:j+128]!=y[j:j+128]]
            if len(blocks)*145<len(y):partial[k]=blocks;continue
        delta[k]=v
    return delta,partial
def worker(s):
    while True:
        msg,_=w.recv(s)
        if msg is None:return
        if msg[0]==0:
            try:cls,name,slots=pickle.loads(msg[1]);fn=getattr(cls,name);w.send(s,True)
            except Exception:w.send(s,False)
            continue
        if msg[0]==2:
            assert backup
            q,args=pickle.loads(backup);q.update(msg[1]);meta={};backup=None
        else:
            _,q,args,meta=msg
            backup=pickle.dumps((q,args),5)
        try:
            for k,(dt,shape) in meta.items():q[k]=np.zeros(shape,dtype=dt)
            old=pickle.loads(pickle.dumps(q,5))
            obj=ob.create(cls,q,slots);y=fn(obj,*args);post=ob.state(obj,slots)
            ob.data(y);ob.data(post)
            if any(k not in post or not ob.same(post[k],old[k]) for k in meta):raise ValueError('metadata write')
            delta,part=shrink(old,post)
            w.send(s,('ok',y,delta,tuple(old.keys()-post.keys()),part))
        except Exception:w.send(s,('trap',None,{},(),{}))
def att(x):
    return x.attr if isinstance(x,ast.Attribute) and isinstance(x.value,ast.Name) and x.value.id=='self' else None
def inspect_rule(fn):
    try:t=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    except Exception:return (),(),{}
    if not isinstance(t,ast.FunctionDef):return (),(),{}
    parent={n:p for p in ast.walk(t) for n in ast.iter_child_nodes(p)}
    # Upper bound on incoming reads. Stop at the first possible indirect observation.
    seen=set();kill=set();sites=collections.defaultdict(list);opaque=False;keys={}
    for n in ast.walk(t):
        if isinstance(n,ast.Name) and n.id=='self' and not att(parent.get(n)):opaque=True
        a=att(n)
        if not a:continue
        p=parent[n];sites[a].append((n,p))
        if isinstance(p,ast.Call) and p.func==n:opaque=True
    for s in t.body:
        if isinstance(s,ast.Expr) and isinstance(s.value,ast.Constant):continue
        if not isinstance(s,ast.Assign) or len(s.targets)!=1:break
        if any(isinstance(x,ast.Name) and x.id=='self' for x in ast.walk(s.value)):break
        f=att(s.targets[0])
        if f is None:break
        kill.add(f)
    if opaque:return tuple(kill),(),{}
    metadata=set()
    args=[a.arg for a in t.args.args[1:]]
    for a,lst in sites.items():
        if all(isinstance(p,ast.Attribute) and p.attr in ('shape','dtype','ndim','size') and isinstance(p.ctx,ast.Load) for n,p in lst):metadata.add(a)
        paths=[]
        for n,p in lst:
            if isinstance(p,ast.Subscript) and p.value==n and isinstance(p.slice,ast.Name) and p.slice.id in args:
                paths.append(args.index(p.slice.id))
            else:break
        else:keys[a]=paths
    return tuple(kill),tuple(metadata),keys
def refined(d,q,args,rule):
    kill,metadata,keys=rule;meta={};deleted=pruned=0
    for k in kill:
        if k in q:del q[k];deleted+=1
    for k in metadata:
        v=q.get(k)
        if type(v)==np.ndarray and v.nbytes>128 and v.dtype.kind in 'ifubc' and v.flags.c_contiguous:
            meta[k]=(v.dtype.str,v.shape);del q[k]
    for k,positions in keys.items():
        if type(q.get(k))==dict and all(i<len(args) and ob.atom(args[i]) for i in positions):
            allowed={args[i] for i in positions}
            v={i:z for i,z in q[k].items() if i in allowed}
            pruned+=len(v)<len(q[k]);q[k]=v
    return meta,deleted,pruned
def replay(s,d,args,y,after,co,closure,tag,rule,arm):
    start=ns()
    q=w.project(d,args,tag if arm in ('Prior','Refine') else 'closure' if arm=='Closure' else 'full',co,closure)
    meta,deleted,pruned=refined(d,q,args,rule) if arm=='Refine' else ({},0,0)
    planned=ns()-start
    up=w.send(s,(1,q,args,meta))
    (status,val,patch,delete,part),down=w.recv(s)
    retry=0
    if arm in ('Refine','Closure') and status=='trap' and not meta:
        missing={k:v for k,v in d.items() if k in closure and k not in q}
        if missing:
            retry=1
            up+=w.send(s,(2,missing))
            (status,val,patch,delete,part),more=w.recv(s);down+=more
            q.update(missing)
    post=d.copy()
    if status=='ok':
        for k in delete:post.pop(k,None)
        for k,blocks in part.items():
            v=q[k].copy();b=v.view('u1').reshape(-1)
            for j,z in blocks:b[j:j+len(z)]=np.frombuffer(z,'u1')
            post[k]=v
        for k,v in patch.items():
            if k in q and type(q[k])==dict and len(q[k])<len(d[k]) and type(v)==dict:
                merged=d[k].copy()
                for i in q[k]:
                    if i not in v:merged.pop(i,None)
                merged.update(v);post[k]=merged
            else:post[k]=v
    elapsed=ns()-start
    if status=='ok' and not (ob.same(y,val) and ob.same(after,post)):status='wrong'
    return status,up,down,elapsed,planned,deleted,len(meta),pruned,len(part),int(not q and not meta),retry
def trial(pkg):
    T=Path(os.environ.get('SAF_CAPTURE',E.parent/'local_only'))
    ctl=json.loads((E/'auto/census'/(pkg+'_control.json')).read_text())['outcomes']
    good=json.loads((E/'auto/census'/(pkg+'_observed.json')).read_text())
    actual=json.loads((T/(pkg+'_observed.json')).read_text())
    audit={(r['file'],r['method'],int(r['line']),r['pre']):r['result'] for r in csv.DictReader((E/'auto/wire_audit.csv').open()) if r['package']==pkg}
    warnings.filterwarnings('ignore')
    items=[];by=collections.defaultdict(list)
    with (T/(pkg+'.local')).open('rb') as fp:
        while True:
            try:item=pickle.load(fp)
            except EOFError:break
            sig,test,h,cls,name,co,closure,slots,pre,y,after,tag=item
            if not good.get(test)==ctl.get(test)==actual.get(test)=='passed' or audit[(*sig,h)]=='skip':continue
            by[tuple(sig)].append(len(items));items.append(item)
    cases=collections.defaultdict(list)
    for seed in range(9301,9321):
        rng=random.Random(f'{pkg}_{seed}')
        for ids in by.values():cases[rng.choice(ids)].append(seed)
    cache={}
    with w.channel(worker,cores=(24,26)) as s,(D/('supplement_'+pkg+'.csv')).open('w',newline='',encoding='utf8') as out:
        writer=csv.writer(out)
        for i,item in enumerate(items):
            sig,test,h,cls,name,co,closure,slots,pre,y,after,tag=item
            d,args=pickle.loads(pre);w.send(s,(0,pickle.dumps((cls,name,slots),5)))
            if not w.recv(s)[0]:raise ValueError('binding')
            fn=getattr(cls,name)
            if fn not in cache:cache[fn]=inspect_rule(fn)
            rule=cache[fn]
            for sid in [0]+cases[i]:
                for rep in range(3 if sid else 1):
                    arms=['Full','Closure','Prior','Refine']
                    random.Random(f'{i}_{sid}_{rep}').shuffle(arms)
                    for order,arm in enumerate(arms):
                        result=replay(s,d,args,y,after,co,closure,tag,rule,arm)
                        writer.writerow([pkg,*sig,h,sid,rep,order,arm,*result])
if __name__=='__main__':
    if len(sys.argv)>1:trial(sys.argv[1])
    else:
        with (D/'widen.csv').open('wb') as dest:
            dest.write(b'package,file,method,line,pre,seed,rep,position,arm,status,up,down,ns,plan,kill,header,key,patch,empty,retry\n')
            for pkg in json.loads((E/'auto/inventory.json').read_text()):
                T=Path(os.environ.get('SAF_CAPTURE',E.parent/'local_only'))
                if not (T/(pkg+'.local')).stat().st_size:continue
                env=dict(os.environ,PYTHONHASHSEED='6100')
                if pkg=='gensim' and env.get('SAF_GS'):env['PYTHONPATH']=env['SAF_GS']+os.pathsep+env.get('PYTHONPATH','')
                subprocess.run([sys.executable,'-B',__file__,pkg],env=env,check=True)
                t=D/('supplement_'+pkg+'.csv');dest.write(t.read_bytes());dest.flush()
                print(pkg,t.stat().st_size,flush=True)

