"""Closed basic blocks with explicit observation barriers. Five held map APIs.
Every execution runs the original installed lookup and assignment operations."""
from channel import *
import inspect,textwrap,ast,hashlib,importlib,csv,random,os,collections
from functools import lru_cache
SPECS=['bidict.bidict','munch.Munch','addict.Dict','dotmap.DotMap','box.Box']
@lru_cache(None)
def lookup(spec):
    module,name=spec.split('.')
    return getattr(importlib.import_module(module),name)
def step(state,key,delta):
    value=state[key]
    state[key]=value+delta
    return value
class Observe(dict):
    def __getitem__(self,k):
        self.log.append(('read',k));return super().__getitem__(k)
    def __setitem__(self,k,v):
        self.log.append(('write',k));super().__setitem__(k,v)
def compiler(fn):
    # Restricted three-statement, one-key, integer effect recognizer.
    f=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    params=[a.arg for a in f.args.args]
    assert len(params)==3 and len(f.body)==3 and not f.decorator_list and not f.args.defaults
    read,store,ret=f.body
    assert isinstance(read,ast.Assign) and len(read.targets)==1 and isinstance(read.targets[0],ast.Name)
    var=read.targets[0].id
    assert var not in params and isinstance(read.value,ast.Subscript)
    state=params[0];key=ast.unparse(read.value.slice)
    assert key in params[1:] and ast.unparse(read.value.value)==state
    idx=params.index(key)-1
    update=params[2-idx]
    assert ast.unparse(store)==f'{state}[{key}] = {var} + {update}' and ast.unparse(ret)=='return '+var
    o=Observe(a=41);o.log=[];args=('a',2)[::1 if idx==0 else -1]
    assert fn(o,*args)==41 and o.log==[('read','a'),('write','a')]
    return idx
@lru_cache(None)
def cached(fn):return compiler(fn)
def partition(n,obs,edits):
    # Observations after i and local edits before j are separate barriers.
    return {n-1}|set(obs)|{j-1 for j in edits if j>0}
def blockify(ops,boundaries,cap):
    groups=[];batch=[]
    for i,v in enumerate(ops):
        batch.append(v)
        if i in boundaries or len(batch)==cap or i+1==len(ops):
            groups.append(tuple(batch));batch=[]
    return groups
def make(cls,items):
    o=cls()
    for k,v in items.items():o[k]=v
    return o
def serve(s):
    while True:
        msg,_=recv(s)
        if msg is None:break
        spec,seg,changes,obs,killed=msg
        if spec:
            cls=lookup(spec);state=cls();dirty=set()
        t=ns()
        dirty.difference_update(killed)
        for k,v in changes.items():state[k]=v;dirty.discard(k)
        ans=[]
        for k,dx in seg:ans.append(step(state,k,dx));dirty.add(k)
        which=dirty if obs is None else dirty.intersection(obs)
        patch={k:state[k] for k in which}
        dirty.difference_update(patch)
        send(s,(ans,patch,ns()-t))
def task(data,seed):
    g=random.Random(seed)
    vals={'r'+str(i):i*100000+int(sum(map(int,row))) for i,row in enumerate(data)}
    keys=g.sample(list(vals),38)
    ops=[(g.choice(keys[:4 if i%3 else 32]),g.randrange(1,27)) for i in range(64)]
    barriers={7,15,23,31,39,47,55,63}
    obs={i:(ops[i][0],keys[(i//8)%4]) for i in barriers}
    resets={16:ops[13][0],32:ops[31][0],48:ops[43][0]}
    return vals,ops,barriers,obs,resets
def reference(spec,work):
    raw,ops,ends,obs,resets=work;actual=make(lookup(spec),raw);ref=raw.copy()
    answers=[];seen={};snap={}
    for i,(k,x) in enumerate(ops):
        if i in resets:
            z=resets[i];ref[z]=raw[z]+1234;actual[z]=ref[z]
        r=step(actual,k,x);assert r==ref[k]
        ref[k]+=x;answers.append(r)
        if i in ends:
            seen[i]={z:actual[z] for z in obs[i]};snap[i]=ref.copy()
            assert all(seen[i][z]==ref[z] for z in obs[i])
    assert dict(actual.items())==ref
    return answers,seen,ref
def trial(s,spec,work,gold,arm):
    vals,ops,ends,obs,resets=work;cls=lookup(spec);o=make(cls,vals)
    local=arm=='Local'
    t0=ns()
    ix=compiler(step) if arm=='Cold' else cached(step) if arm in ('Flow','Single','Immediate','Cap4') else 0
    if arm in ('Cold','Flow','Single','Immediate','Cap4'):assert ix==0
    setup=ns()-t0
    if arm in ('Cold','Flow','Single','Immediate','Cap4'):
        ends=partition(len(ops),obs,resets)
    blocks=blockify(ops,ends,1 if arm=='Single' else 4 if arm=='Cap4' else 64)
    valid=set();up=down=rpc=server=0
    ans=[];observed={};i=0
    for seg in blocks:
        edit={}
        if i in resets:
            z=resets[i];o[z]=vals[z]+1234;valid.discard(z);edit[z]=o[z]
        end=i+len(seg)-1;closing=end==len(ops)-1
        if local:ans.extend(step(o,k,x) for k,x in seg)
        else:
            if arm=='Full':
                changes=dict(o.items()) if not i else edit
            else:
                if arm in ('Hand','Logged'):
                    demand={key for key,_ in seg}
                else:demand={args[ix] for args in seg}
                need=demand-valid
                if arm=='Logged':need.update(edit)
                changes={k:o[k] for k in need}
                valid.update(need)
            due=None if closing or arm=='Immediate' else obs.get(end,())
            up+=send(s,(spec if i==0 else '',seg,changes,due,tuple(edit)))
            (out,patch,ns_worker),size=recv(s);down+=size;rpc+=1;server+=ns_worker
            ans.extend(out)
            for k,v in patch.items():o[k]=v
        if end in ends:observed[end]={z:o[z] for z in obs[end]}
        i=end+1
    elapsed=ns()-t0
    answers,seen,ref=gold
    assert answers==ans and observed==seen and dict(o.items())==ref
    return elapsed,setup,up,down,rpc,server,len(ans),len(seen)
def run():
    import importlib.metadata as md
    sys.path.insert(0,str(D.parent/'SAF/extended/realworld/workloads'))
    import workloads
    data=workloads.data('optdigits')[0];versions=[];accepted=[]
    for spec in SPECS:
        module=spec.split('.')[0]
        try:
            cls=lookup(spec)
            reference(spec,task(data,5100))
            def identity(k):
                f=getattr(cls,k);return getattr(f,'__qualname__',str(type(f)))
            names=[identity(m) for m in ['__getitem__','__setitem__']]
            versions.append([spec,md.version('python-box' if module=='box' else module),*names,'ok']);accepted.append(spec)
        except Exception as e:versions.append([spec,'','','',type(e).__name__+' '+str(e)[:100]])
    print(versions,flush=True)
    with (D/'libraries.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('spec version read write result'.split());w.writerows(versions)
    cached(step)
    with channel(serve) as s,(D/'sessions.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('spec seed rep order arm trace ns setup up down rpc service calls observations'.split())
        for seed in range(5101,5121):
            t=task(data,seed);tr=hashlib.sha256(repr(t[1:]).encode()).hexdigest()
            for spec in accepted:
                g=reference(spec,t)
                trial(s,spec,t,g,'Flow') # discarded warmup per case
                for rep in range(3):
                    arms=['Cold','Single','Immediate','Hand','Logged','Full','Local','Flow','Cap4']
                    random.Random(spec+str((seed,rep))).shuffle(arms)
                    for i,arm in enumerate(arms):
                        w.writerow([spec,seed,rep,i,arm,tr,*trial(s,spec,t,g,arm)])
            f.flush();print(seed,flush=True)
if __name__=='__main__':run()

