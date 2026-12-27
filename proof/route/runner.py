"""Use a private verified SSH channel or this program's local child only."""
from pathlib import Path
import os,sys,platform,pickle,time,subprocess,random,gzip,csv,hashlib,struct,collections,statistics,inspect,ast,textwrap,json
from types import SimpleNamespace as NS
from time import perf_counter_ns as ns
import numpy as np
import cases,link
D=Path(__file__).resolve().parent
SRC=json.loads((D/'jobs.json').read_text())
pixels=np.frombuffer((D/'images.dat').read_bytes(),dtype=np.uint8).reshape(-1,28,28)
arms='Local Full Closure Dirty Keys Immediate Free FreeReply HandFree SAF'.split()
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
    k=struct.unpack('!I',n)[0];assert 0<k<8000000
    b=inp.read(k);assert len(b)==k
    return b,k+4
def api(app,j):return getattr(cases,app+str(j))
def manual(app,j):
    return {'Retry':['retry_after_max'] if j else [],'Specifier':['_spec','_spec_version']+(['_canonical_spec_cache'] if j else []),'Choice':['choices']+(['case_sensitive'] if j else [])}.get(app,['data'])
def keys(calls):
    return tuple(dict.fromkeys(k for k,x in calls))
def program(app,j,old):
    # Input is the ordered list emitted by the trusted outer driver.
    if app in roots:
        fields,cache,wide,hits=link.summarize(api(app,j),roots[app],old)
        assert not wide and set(fields)==set(manual(app,j))
        return sorted(fields),cache,hits
    fn=cases.NB.learn_one if app=='River' else array_op
    t=ast.parse(textwrap.dedent(inspect.getsource(fn)))
    if app=='River':
        loops=[i for i in ast.walk(t) if type(i)==ast.For]
        assert len(loops)==1 and ast.unparse(loops[0].iter)=='x.items()'
        assert {ast.unparse(i) for i in ast.walk(t) if type(i)==ast.Subscript}=={'self.feature_counts[f]'}
    else:assert any(isinstance(i,ast.Name) and i.id=='data' for i in ast.walk(t))
    return ['data'],{},0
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
    return tuple((k,tuple((n,(v.shape,v.tobytes()) if isinstance(v,np.ndarray) else repr(v)) for n,v in row.items())) for k,row in d.items())
def worker():
    table={}
    while True:
        try:data,_=read(sys.stdin.buffer)
        except EOFError:return
        t=ns();msg=pickle.loads(data)
        if msg is None:return
        if isinstance(msg,bytes):write(sys.stdout.buffer,len(msg));continue
        if msg=='machine':write(sys.stdout.buffer,calibrate());continue
        app,j,reset,parts,batch,due=msg
        if reset:table={}
        for k,row in parts.items():table.setdefault(k,{}).update(row)
        h=ns();out=compute(app,j,table,batch);end=ns()
        delta={k:table[k] for k in due}
        p=pickle.dumps((out,delta),5)
        c=ns()-end+h-t
        write(sys.stdout.buffer,(p,c,end-h,peak()))
def operate(s,app,arm,state,work):
    valid={};dirty={};book={};obs=[];vals=[];dur=[];wide=False
    plan=up=down=codec=comp=worker_ns=client_ns=prep=hits=peak_w=carry=0;mask=None
    for b,batch in enumerate(work):
        t=ns();j=int(b>=3);observed=b in (1,2,3,5);deadline=b in (2,5)
        touched=keys(batch)
        local=arm=='Local'
        if local:
            t0=ns();out=compute(app,j,state,batch);comp+=ns()-t0
        else:
            if b in (0,3):
                if b==3:assert not dirty
                if arm=='HandFree':mask=manual(app,j)
                elif arm in ('Full','Dirty'):mask=manual(app,j)
                else:
                    mask,book,h=program(app,j,book if arm=='SAF' else {})
                    hits+=h
                if arm=='SAF' and j:assert set(mask)==set(manual(app,1))
                if b==3:wide=False
            if arm in ('Full','Dirty','Closure'):mask=None
            plan+=ns()-t
            first=b==0 or arm=='Full';parts={}
            if first:valid.clear()
            names=list(next(iter(state.values()))) if mask is None else [*mask,'count']
            visible=state if arm in ('Full','Closure','Dirty') else touched
            if not wide and arm in ('Free','FreeReply','HandFree','SAF') and len(valid)==len(state) and all(set(names)<=x for x in valid.values()):wide=True
            if not wide:
                for k in visible:
                    known=valid.setdefault(k,set())
                    add={n:state[k][n] for n in names if n not in known}
                    if add:parts[k]=add;known.update(add)
            carry+=sum(k in dirty for k in touched)
            dirty.update(dict.fromkeys(touched))
            if arm=='Full':due=list(state)
            elif arm=='Dirty':due=list(state)
            elif deadline or arm in ('Closure','Immediate'):due=list(dirty)
            else:due=[touched[-1]] if observed else []
            if arm=='FreeReply' and len(dirty)==len(state) and due:due=list(dirty)
            q=ns();prep+=q-t
            msg=pickle.dumps((app,j,first,parts,batch,due),5);h=ns()
            s.stdin.write(struct.pack('!I',len(msg))+msg);s.stdin.flush()
            data,k=read(s.stdout);r=ns()
            p,c,run,pw=pickle.loads(data);out,rows=pickle.loads(p)
            for key,row in rows.items():
                state[key].update(row);dirty.pop(key,None)
            z=ns();up+=4+len(msg);down+=k;worker_ns+=c+run
            codec+=h-q+z-r+c;comp+=run;client_ns+=h-q+z-r;peak_w=max(peak_w,pw)
        vals.extend(out)
        if observed:obs.append(state[touched[-1]]['count'])
        dur.append(ns()-t)
    assert not dirty
    return (vals,obs,snapshot(state)),[sum(dur),up,down,plan,prep,codec,comp,max(0,sum(dur)-worker_ns-client_ns-prep) if not local else 0,max(dur),peak(),peak_w,carry,hits]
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
def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--peer',default='loop');p.add_argument('--out',required=True);p.add_argument('--pilot',action='store_true')
    a=p.parse_args();out=Path(a.out);out.mkdir(exist_ok=True)
    cmd=[sys.executable,'-B',__file__,'worker'] if a.peer=='loop' else ['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-F','../.ssh/bench',a.peer]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as s:
        t=[]
        for z in [1]*13+[131072]*3:
            x=bytes(z);q=ns();write(s.stdin,x);b,_=read(s.stdout);assert pickle.loads(b)==z;t.append(ns()-q)
        write(s.stdin,'machine');remote=pickle.loads(read(s.stdout)[0])
        meta=dict(host=calibrate(),worker=remote,peer=a.peer,rtt=t[1:13],transfer=t[-3:],complete=False)
        (out/'run.json').write_text(json.dumps(meta))
        with (out/'sessions.csv').open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow('app seed trial rank arm ns up down plan prep codec compute residual tail peak worker_peak carried reused returns observe state'.split())
            for seed in ([17000] if a.pilot else range(17701,17721)):
                for app in apps:
                    obj,work=make(app,seed)
                    blob=pickle.dumps(obj,5);ref=operate(s,app,'Local',pickle.loads(blob),work)[0]
                    if app in roots:
                        old,_,_=program(app,0,{})
                        try:
                            v={k:{z:r[z] for z in [*old,'count']} for k,r in obj.items()}
                            compute(app,1,v,work[3])
                        except (AttributeError,KeyError):pass
                        else:raise AssertionError('stale plan unexpectedly valid')
                    for rep in range(2):
                        order=arms.copy();random.Random(str((seed,app,rep))).shuffle(order)
                        for rank,arm in enumerate(order):
                            observed,res=operate(s,app,arm,pickle.loads(blob),work)
                            assert observed==ref,(app,arm,seed,rep,[x==y for x,y in zip(observed,ref)])
                            w.writerow([app,seed,rep,rank,arm,*res,1,1,1])
                fp.flush();print(a.peer,seed,flush=True)
        write(s.stdin,None)
        assert s.wait(10)==0
    meta.update(complete=True);(out/'run.json').write_text(json.dumps(meta))
if __name__=='__main__':
    if sys.argv[1]=='worker':worker()
    else:main()
