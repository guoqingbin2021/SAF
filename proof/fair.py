"""Validate predecessors before scoring a frozen rule. Original native objects.
Transport test uses one trusted socket pair, never an exposed pickle listener."""
from pathlib import Path
import sys,os,inspect,csv,json,pickle,random,subprocess,types,time,socket,struct,threading
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'traceplan'))
import link,native as n
jobs=n.jobs
def manual(r):
    c=r['cls']
    fields={'Retry':'retry_after_max','Headers':'_list','Choice':'case_sensitive choices','Result':'_result _traceback _exception','HTTPHeaders':'_as_list _combined_cache','Specifier':'_canonical_spec_cache _spec _spec_version'}
    if c in fields:return fields[c].split()
    if c=='Option' and r['fn']=='get_default':return 'default is_flag name flag_value is_bool_flag'.split()
    return None
def put(s,v):
    b=pickle.dumps(v,5)
    s.sendall(struct.pack('!I',len(b))+b)
    return len(b)+4
def take(s,measure=False):
    def get(k):
        v=bytearray()
        while len(v)<k:
            z=s.recv(k-len(v))
            if not z:raise EOFError()
            v.extend(z)
        return v
    k=struct.unpack('!I',get(4))[0];v=pickle.loads(get(k))
    return (v,k+4) if measure else v
def worker(s,c,f):
    last={}
    while True:
        try:x=take(s)
        except EOFError:return
        try:
            prefix,raw,kw=x
            if prefix:raw={**last,**raw}
            o=object.__new__(c)
            for k,v in raw.items():object.__setattr__(o,k,v)
            fn=getattr(o,f)
            val=fn if isinstance(inspect.getattr_static(c,f),property) else fn(**kw)
            last=n.contents(o)
            put(s,(True,val,last))
        except Exception as e:put(s,(False,type(e).__name__,{}))
def wire(r,j,mask,sock,prior=None):
    o,kw,views=n.fixture(r,j)
    if views:raise ValueError('external observer')
    f=r['fn'];c=type(o)
    if not isinstance(inspect.getattr_static(c,f),property):
        sig=inspect.signature(getattr(o,f))
        kw={k:v for k,v in kw.items() if k in sig.parameters}
    else:kw={}
    raw=n.contents(o)
    a=time.perf_counter_ns()
    x={k:v for k,v in raw.items() if mask is None or k in mask}
    partial=prior is not None and list(prior)==list(x)
    if partial:x={k:v for k,v in x.items() if n.token(prior[k])!=n.token(v)}
    up=put(sock,(partial,x,kw))
    (ok,v,z),down=take(sock,True)
    if not ok:raise ValueError(v)
    data=dict(raw)
    if mask is not None:
        for key in list(data):
            if key in mask and key not in z:del data[key]
        data.update(z)
    else:data=z
    dt=time.perf_counter_ns()-a
    return (n.token(v),n.token([]),n.token((v,[],data))),dt,up,down,z
def endpoint(ids,j,path,prev):
    if jobs[ids[0]]['project']=='urllib3':
        m=types.ModuleType('urllib3._version');m.__version__='0+source';sys.modules[m.__name__]=m
    old=json.loads(Path(prev).read_text()) if j else {}
    z={}
    for key in ids:
        r=jobs[key];rows=[];d=z[key]={'rows':rows}
        try:
            c=type(n.fixture(r,'771')[0]);f=r['fn']
            fields,cache,wide,_=link.summarize(c,f)
            initial=n.plan(c,f)[0]
            d.update(cache=cache,mask=None if wide else fields,direct=initial)
            origin=old[key] if j else d
            arrays={'Frozen':origin['mask'],'DirectOld':origin['direct'],'Fresh':d['mask'],'Repair':d['mask'],'Hand':manual(r) if j else d['mask'],'Full':None,'Closure':d['mask']}
            for seed in range(14401,14421):
                s=str(random.Random(seed).randrange(10000,90000))
                truth=n.call(r,s,None)
                raw=n.contents(n.fixture(r,s)[0])
                arms=list(arrays);random.Random(seed).shuffle(arms)
                for arm in arms:
                    mask=arrays[arm]
                    start=time.perf_counter_ns()
                    if arm in ('Fresh','Repair'):
                        new,_,b,_=link.summarize(c,f,origin['cache'] if arm=='Repair' else None)
                        assert (new,b)==(fields,wide)
                    plan=time.perf_counter_ns()-start
                    try:ok='match' if n.call(r,s,mask)==truth else 'wrong'
                    except Exception as ex:ok=type(ex).__name__
                    taken=raw if mask is None else {k:v for k,v in raw.items() if k in mask}
                    rows.append([key,j,seed,arm,ok,len(raw),len(taken),plan,int(mask is None),n.hashval(truth[2])])
        except Exception as ex:d['error']=type(ex).__name__
        if not j or len(rows)!=140:continue
        # Fresh receiver and same-input warm repeat are separate execution controls.
        out=d['wire']=[]
        a,b=socket.socketpair();t=threading.Thread(target=worker,args=(b,c,f),daemon=True);t.start()
        try:
            for seed in range(14401,14421):
                s=str(random.Random(seed).randrange(10000,90000));truth=n.call(r,s,None)
                arms=['Full','Closure','Repair','Fresh','Hand'];random.Random(seed).shuffle(arms)
                for arm in arms:
                    mask=arrays[arm];prior=None
                    for repeat in range(2):
                        try:
                            start=time.perf_counter_ns()
                            if arm in ('Fresh','Repair'):
                                link.summarize(c,f,origin['cache'] if arm=='Repair' else None)
                            elapsed=time.perf_counter_ns()-start
                            v,dt,up,down,state=wire(r,s,mask,a,prior)
                            if arm=='Closure':prior=state
                            out.append([key,seed,arm,repeat,'match' if v==truth else 'wrong',dt+elapsed,elapsed,up,down])
                        except Exception as e:out.append([key,seed,arm,repeat,type(e).__name__,0,0,0,0])
        finally:a.close();t.join(2);b.close()
    Path(path).write_text(json.dumps(z))
def main(root,tmp,out):
    tmp.mkdir(exist_ok=True,parents=True)
    def run(rev):
        ids=[i for i,x in jobs.items() if x['rev']==rev];r=jobs[ids[0]];p=[]
        for j,k in enumerate(['parent','rev']):
            folder=root/(r['project']+'_'+r[k][:12]);file=tmp/(rev+str(j)+'.json')
            env=dict(os.environ,PYTHONHASHSEED='21',PYTHONPATH=os.pathsep.join([str(folder/'src'),str(folder)]))
            subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'one',','.join(ids),str(j),str(file),str(tmp/(rev+'0.json'))],cwd=folder,check=True,env=env,timeout=160)
            p.extend(json.loads(file.read_text()).items())
        return p
    with ThreadPoolExecutor(4) as pool:items=[x for p in pool.map(run,sorted({x['rev'] for x in jobs.values()})) for x in p]
    for name,key,head in [('fair','rows','id endpoint seed arm status fields kept ns wide digest'),('wire','wire','id seed arm repeat status ns ns_plan up down')]:
        with (out/(name+'.csv')).open('w',newline='') as f:
            w=csv.writer(f);w.writerow(head.split())
            for _,x in items:w.writerows(x.get(key,[]))
if __name__=='__main__':
    if sys.argv[1]=='one':endpoint(sys.argv[2].split(','),int(sys.argv[3]),*sys.argv[4:])
    else:main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]) if len(sys.argv)>3 else D)

