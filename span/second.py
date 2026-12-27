"""Use a private verified SSH channel or this program's local child only."""
from pathlib import Path
import os,sys,platform,pickle,time,subprocess,random,gzip,csv,hashlib,struct,collections,statistics,inspect,ast,textwrap,json
from types import SimpleNamespace as NS
from time import perf_counter_ns as ns
import numpy as np
import cases,core
D=Path(__file__).resolve().parent
SRC=json.loads((D/'jobs.json').read_text())
pixels=np.frombuffer((D/'images.dat').read_bytes(),dtype=np.uint8).reshape(-1,28,28)
arms='Local Ready Hand Span'.split()
apps='Retry Specifier Choice River MNIST Dense Graph'.split()
roots={'Retry':'get_retry_after','Specifier':'__hash__','Choice':'get_metavar'}
def peak():
    if sys.platform=='win32':
        import psutil
        return psutil.Process().memory_info().peak_wset//1024
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
def digest(x):return hashlib.sha256(pickle.dumps(x,5)).hexdigest()
def write(out,v):
    b=pickle.dumps(v,5);out.write(struct.pack('!I',len(b))+b);out.flush();return len(b)+4
def read(inp):
    n=inp.read(4)
    if not n:raise EOFError
    k=struct.unpack('!I',n)[0];assert 0<k<480000000
    b=inp.read(k);assert len(b)==k
    return b,k+4
def api(app,j):return getattr(cases,app+str(j))
def manual(app,j):
    return {'Retry':['retry_after_max'] if j else [],'Specifier':['_spec','_spec_version']+(['_canonical_spec_cache'] if j else []),'Choice':['choices']+(['case_sensitive'] if j else [])}.get(app,['data'])
def keys(calls):
    return tuple(dict.fromkeys(k for k,x in calls))
def make(app,seed):
    rng=random.Random(seed);work=[];rows={}
    n=34 if app=='Graph' else 16 if app in ('Dense','MNIST') else 96
    for k in range(n):
        if app=='Retry':v=dict(retry_after_max=rng.randint(8,120))
        elif app=='Specifier':v=dict(_spec=('===',str(rng.randint(10,999))),_spec_version=None,_canonical_spec_cache=None)
        elif app=='Choice':v=dict(choices=('K'+str(rng.randint(1,2000)),'B'),case_sensitive=False)
        elif app=='Graph':v={'data':np.array(SRC['graph'][k],np.int32)}
        elif app=='River':v={'data':dict(vars(cases.NB()))}
        else:
            a=pixels[rng.randrange(len(pixels))].astype('float32')/255.
            a[6:15,8:17]=0;v={'data':a}
        v['count']=0;rows[k]=v
    hot=rng.sample(range(n),3)
    for b in range(6):
        batch=[]
        for i in range(4):
            k=(b*4+i)%16 if app=='Dense' else rng.choice(hot)
            x=rng.randint(200,999) if app!='River' else rng.choice(SRC['rows'])
            batch.append((k,x))
        work.append(batch)
    return rows,work
def array_op(app,data,x):
    if app=='Graph':
        return int(np.sum(data*(x%7)))
    a=data
    for _ in range(32):
        a[6:15,8:17]=.25*(a[5:14,8:17]+a[7:16,8:17]+a[6:15,7:16]+a[6:15,9:18])
    return float(a[10,10])
def compute(app,j,table,batch):
    vals=[]
    for k,x in batch:
        v=table[k]
        if app in roots:
            c=api(app,j);o=c();vars(o).update(v)
            if app=='Retry':val=o.get_retry_after(NS(headers={'Retry-After':str(x)}))
            elif app=='Choice':
                p=NS(param_type_name='argument',required=True)
                val=o.get_metavar(p,None) if j else o.get_metavar(p)
            else:
                val=hash(o)
                if j:v['_canonical_spec_cache']=o._canonical_spec_cache
        elif app=='River':
            o=cases.NB();vars(o).update(v['data'])
            o.learn_one(dict(x[0]),x[1]);val=tuple(o.class_counts.items())
        else:val=array_op(app,v['data'],x)
        vals.append(val);v['count']+=1
    return vals
def snapshot(d):
    return tuple((k,tuple((n,(v.shape,v.tobytes()) if isinstance(v,np.ndarray) else v if type(v)==bytes else repr(v)) for n,v in row.items())) for k,row in d.items())
def host():
    cpu=platform.processor()
    if Path('/proc/cpuinfo').exists():cpu=next((l.split(':')[-1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines() if 'model name' in l),cpu)
    return dict(cpu=cpu,cores=os.cpu_count(),python=platform.python_version(),numpy=np.__version__,system=platform.system())
def calibrate():
    import concurrent.futures as cf
    a=np.random.default_rng(4).random((300,300))
    def task(i):
        v=a
        for _ in range(10):v=(v@a)*.003
        return float(v[0,0])
    with cf.ThreadPoolExecutor(max_workers=min(os.cpu_count() or 1,8)) as pool:
        vals=list(pool.map(task,range(12)));r=[]
        for j in range(5):
            t=ns();x=list(pool.map(task,range(12)));r.append(ns()-t);assert x==vals
    return dict(**host(),parallel_ns=r)

# The registry is installed, immutable and versioned. A separate process
# reconstructs the published source registry from the same pinned modules.
class Samples0:
    def run(self,x):return self.scale(x)+self.base()
    def scale(self,x):return self.left[x]
    def base(self):return self.center[0]
class Samples1(Samples0):
    def scale(self,x):return self.right[x]
def event(j,row,x):
    o=Samples1() if j else Samples0()
    vars(o).update(row)
    v=int(o.run(x));row['count']+=v
    return v
def invoke(app,j,table,calls):
    if app in apps:return compute(app,j,table,calls)
    return [event(j,table[k],x) for k,x in calls]
def registry(app,j):
    if app in roots:return core.collect(api(app,j),roots[app]),roots[app]
    if app not in apps:return core.collect(Samples1 if j else Samples0,'run'),'run'
    # Opaque data row with a trusted kernel as in the previous study.
    return {'apply':'def apply(self): return self.data'},'apply'
def expert(app,j):
    if app in apps:return sorted(manual(app,j))+['count']
    return ['center','right' if j else 'left','count']
def split(work,fuse=True):
    """Lower an ordered trace of resolved calls. Last flag indicates a barrier.
    Producer marks observations, unknown dependencies and resets as boundaries.
    Work within a version must be total on the fixture domain."""
    calls=[];prev=-1
    for j,batch,edits,observe,barrier in work:
        if calls and (prev!=j or edits):
            yield prev,calls,patch,None
            calls=[]
        if not calls:patch=edits
        prev=j;calls.extend(batch)
        if not fuse or observe is not None or barrier:
            yield j,calls,patch,observe
            calls=[]
    if calls:yield prev,calls,patch,None
def compat(old,new,valid,overwritten):
    """Schema includes layout, meaning and generation. Called at installation."""
    return {n for n in valid if n in old and old.get(n)==new.get(n) and n in new and n not in overwritten}
def worker():
    table={}
    while True:
        try:data,_=read(sys.stdin.buffer)
        except EOFError:return
        t=ns();msg=pickle.loads(data)
        if msg is None:return
        if isinstance(msg,bytes):write(sys.stdout.buffer,len(msg));continue
        if msg=='machine':write(sys.stdout.buffer,calibrate());continue
        app,j,clear,parts,calls,due,evict=msg
        if clear:table={}
        for k,row in parts.items():table.setdefault(k,{}).update(row)
        h=ns();out=invoke(app,j,table,calls);end=ns()
        result={k:table[k] if cols is None else {c:table[k][c] for c in cols} for k,cols in due.items()}
        p=pickle.dumps((out,result),5)
        for k in evict:table.pop(k,None)
        c=ns()-end+h-t
        write(sys.stdout.buffer,(p,c,end-h,peak()))
columns='ns up down plan prep codec compute residual tail peak worker_peak carry reuse rounds edits retained changed parsed visited'.split()
# An immutable release id is issued by the single-writer loader. Entries cannot
# be edited in place during a lease. Distinct arms never share an analysis.
class Lease:
    def __init__(self):
        self.index=core.Index();self.table={}
    def lower(self,app,j,version,selected):
        if version in self.table:return self.table[version],1,0,0
        src,entry=registry(app,j)
        fields=self.index.install(src,entry)
        if fields is None:raise ValueError('outside installed fragment')
        names=fields+['count']
        if selected:
            # Recognize the entire tiny, pure read graph. No subscript in the
            # worker is replaced unless each access and caller is accounted for.
            dump=lambda t:ast.dump(ast.parse(textwrap.dedent(t)),include_attributes=False)
            require=lambda expr: (_ for _ in ()).throw(ValueError('unrecognized index')) if not expr else None
            require(set(src)=={'run','scale','base'})
            require(dump(src['run'])==dump('def run(self,x):return self.scale(x)+self.base()'))
            require(dump(src['base'])==dump('def base(self):return self.center[0]'))
            value=ast.parse(src['scale']).body[0].body[0].value
            target=value.value.attr
            require(dump(src['scale'])==dump('def scale(self,x):return self.'+target+'[x]'))
            require(target!='center' and target in fields)
            names=['center',target,'count']
        self.table[version]=names
        return names,self.index.hits,self.index.parses,self.index.visits
leases={}
def session(s,app,arm,state,work,cap,schemas):
    short=app in apps
    valid={};pending={};outs=[];obs=[];dur=[]
    local=arm=='Local';ready=arm=='Ready';manual_arm=arm in ('Hand','Expert');selected=arm in ('Pick','Expert')
    old=-1;plan=prep=codec=comp=client=worker_ns=peak_w=up=down=carry=reuse=changed=retained=edits=parsed=visited=0
    t=ns()
    batches=list(split(work,arm!='Separate' and not local))
    cache_key=(app,arm)
    if arm in ('Span','Separate','Flush','Pick') and cache_key not in leases:leases[cache_key]=Lease()
    cold=ns()-t
    for b,(j,calls,patch,observe) in enumerate(batches):
        t=ns();last=b==len(batches)-1
        touched=keys(calls)
        for k,z in patch.items():
            # Only read-only source columns may be overwritten here.
            assert not set(z)&set(pending.get(k,()))
            state[k].update(z)
            if k in valid:valid[k].difference_update(z)
        if local:
            h=ns();vals=invoke(app,j,state,calls);comp+=ns()-h
        else:
            changing=j!=old
            if changing:
                h=ns()
                if ready:names=list(next(iter(state.values())))
                elif manual_arm:names=expert(app,j)
                else:
                    version=(app,j,tuple(schemas[j].items()))
                    lease=Lease() if arm=='Fresh' else leases[cache_key]
                    names,r,p,v=lease.lower(app,j,version,selected)
                    reuse+=r;parsed+=p;visited+=v
                if b:
                    edits+=1
                    for k,a in (() if schemas[old] is schemas[j] else valid.items()):
                        keep=compat(schemas[old],schemas[j],a,())
                        assert set(pending.get(k,()))<=keep,'incompatible writes require commit barrier'
                        valid[k]=keep;retained+=len(keep & set(names))
                old=j;plan+=ns()-h
            clear=b==0 or (arm=='Flush' and changing)
            if clear:
                assert not pending
                valid.clear()
            parts={}
            # Ready pays once per full mirror and consumes the same input notifications.
            # Under capacity pressure it keeps hot rows and loads every column on a miss.
            if ready and cap==len(state):
                if clear:
                    parts=state
                else:
                    parts=patch
                    assert schemas[0] is schemas[1]
            else:
                for k in touched:
                    have=valid.pop(k,set())
                    miss={z:state[k][z] for z in names if z not in have}
                    if miss:parts[k]=miss;have.update(miss)
                    valid[k]=have
            if selected:
                col=names[1]
                # Overwrite the worker's read-only view as one patch. Every
                # demanded position is present, duplicates collapse by index.
                for k in touched:
                    row=parts.setdefault(k,{})
                    if 'center' in row:row['center']={0:state[k]['center'][0]}
                    row[col]={}
                for k,x in calls:
                    src=state[k][col]
                    if type(src)!=bytes or type(x)!=int or not 0<=x<len(src):raise ValueError('bad input')
                    parts[k][col][x]=src[x]
            changed+=sum(map(len,parts.values()))
            carry+=sum(k in pending for k in touched)
            writes=('count',)
            if app=='Specifier' and j:writes=('count','_canonical_spec_cache')
            if app in ('MNIST','Dense','River'):writes=('count','data')
            for k in touched:pending[k]=tuple(dict.fromkeys(pending.get(k,())+writes))
            evict=list(itertools.islice(valid,max(0,len(valid)-cap)))
            # Commit a retired field before a known incompatible version, or before
            # an explicit purge. Compatible dirty cells can survive an edit.
            due={}
            if last or (arm=='Flush' and batches[b+1][0]!=j):
                due=dict(pending)
            else:
                after=batches[b+1][0]
                if after!=j:
                    for k,cols in pending.items():
                        if len(compat(schemas[j],schemas[after],cols,()))!=len(cols):due[k]=cols
                if observe is not None and observe in pending:due[observe]=pending[observe]
                for k in evict:
                    if k in pending:due[k]=pending[k]
            for k in evict:valid.pop(k)
            q=ns();prep+=q-t
            msg=pickle.dumps((app,j,clear,parts,calls,due,evict),5);h=ns()
            s.stdin.write(struct.pack('!I',len(msg))+msg);s.stdin.flush()
            data,k=read(s.stdout);r=ns()
            p,c,run,pw=pickle.loads(data);vals,updates=pickle.loads(p)
            for key,row in updates.items():state[key].update(row);pending.pop(key)
            z=ns();up+=4+len(msg);down+=k;worker_ns+=c+run
            codec+=h-q+z-r+c;comp+=run;client+=h-q+z-r;peak_w=max(peak_w,pw)
        outs.extend(vals)
        if observe is not None:obs.append(state[observe]['count'])
        dur.append(ns()-t)
    assert not pending
    return (outs,obs,snapshot(state)),[sum(dur)+cold,up,down,plan+cold,prep+cold,codec,comp,max(0,sum(dur)-worker_ns-client-prep) if not local else 0,max(dur),peak(),peak_w,carry,reuse,0 if local else len(batches),edits,retained,changed,parsed,visited]
import itertools
# Size KiB, calls blocks, active %, overwrite %, resident row %, version changes.
network={'Sparse':(128,32,5,1,100,1),'Pressure':(128,32,20,5,25,5),'Long':(64,128,1,1,50,5)}
def sweep():
    base=(1024,32,5,1,100,1);res={'Reference':base}
    for i,(name,vals) in enumerate(zip(('KiB','Steps','Active','Dirty','Capacity','Edits'),([1024,10240,51200,102400],[6,32,128,512],[1,5,20,50,100],[0,1,5,20],[25,50,100],[0,1,5,10]))):
        for v in vals:
            if base[i]!=v:res[name+str(v)]=base[:i]+(v,)+base[i+1:]
    return res
def generate(app,seed,config):
    rng=random.Random(seed)
    if not config:
        state,tasks=make(app,seed)
        work=[(int(b>=3),batch,{},batch[-1][0] if b in (1,2,3,5) else None,False) for b,batch in enumerate(tasks)]
        cap=len(state)
    else:
        kb,n,active,dirty,cap,m=config
        count=100;cap=cap*count//100;size=kb*1024//count//3
        gen=np.random.default_rng(seed)
        def block():return gen.integers(0,255,size=size,dtype=np.uint8).tobytes()
        state={k:dict(left=block(),center=block(),right=block(),count=0) for k in range(count)}
        j=0;work=[];boundaries={t*n//(m+1) for t in range(1,m+1)}
        for b in range(n):
            if b in boundaries:j=1-j
            patch={}
            if b%8==0:
                hot=rng.sample(range(count),active)
                if b:patch={k:{rng.choice(('left','center','right')):block()} for k in rng.sample(range(count),dirty)}
            batch=[(k,rng.randrange(size)) for k in hot]
            work.append((j,batch,patch,hot[-1] if (b+1)%8==0 or b==n-1 else None,False))
    # Stable cell semantics across the two versions in measured fixtures.
    schema={k:(k,type(v).__name__,0) for k,v in state[0].items()}
    return state,work,cap,(schema,schema)


def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--peer',default='loop');p.add_argument('--out',required=True);p.add_argument('--pilot',action='store_true');p.add_argument('--sweep',action='store_true')
    a=p.parse_args();out=Path(a.out);out.mkdir(exist_ok=True)
    cmd=[sys.executable,'-B',__file__,'worker'] if a.peer=='loop' else ['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-F','../.ssh/bench',a.peer]
    panel=sweep() if a.sweep else {**dict.fromkeys(apps),**network}
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as s:
        t=[]
        for z in [1]*13+[131072]*3:
            x=bytes(z);q=ns();write(s.stdin,x);b,_=read(s.stdout);assert pickle.loads(b)==z;t.append(ns()-q)
        write(s.stdin,'machine');remote=pickle.loads(read(s.stdout)[0])
        meta=dict(host=calibrate(),worker=remote,peer=a.peer,rtt=t[1:13],transfer=t[-3:],complete=False,configs=panel)
        (out/'run.json').write_text(json.dumps(meta))
        with (out/'sessions.csv').open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow('app seed trial rank arm'.split()+columns+' returns observe state input'.split())
            for seed in ([20000] if a.pilot else range(20301,20321)):
                for app,config in panel.items():
                    obj,work,cap,layouts=generate(app,seed,config)
                    token=digest(work)[:16]
                    import copy
                    ref=session(s,app,'Local',copy.deepcopy(obj),work,cap,layouts)[0]
                    for rep in range(2):
                        order=arms+(['Pick','Expert'] if config else []);random.Random(str((seed,app,rep))).shuffle(order)
                        for rank,arm in enumerate(order):
                            observed,res=session(s,app,arm,copy.deepcopy(obj),work,cap,layouts)
                            assert observed==ref,(app,arm,seed,rep,[x==y for x,y in zip(observed,ref)])
                            w.writerow([app,seed,rep,rank,arm,*res,1,1,1,token])
                fp.flush();print(a.peer,seed,flush=True)
        write(s.stdin,None)
        assert s.wait(12)==0
    meta.update(complete=True);(out/'run.json').write_text(json.dumps(meta))
if __name__=='__main__':
    if sys.argv[1]=='worker':worker()
    else:main()

