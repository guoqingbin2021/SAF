"""Real version study. Each interpreter imports one unmodified release per distribution."""
from pathlib import Path
import os,sys,csv,hashlib,itertools,random,pickle,zipfile,collections,json,copy,inspect,subprocess
D=Path(__file__).resolve().parent;E=D.parent;T=Path(os.environ.get('SAF_VENDOR',E.parent/'vendor')).resolve()
V=[('0.20.1','5.3.3'),('0.21.2','6.2.1')]
stage=int(os.environ.get('SAF_STAGE','0'))
rv,cv=V[stage]
sys.path[:0]=[str(T/('river-'+rv)),str(T/('cachetools-'+cv)),str(E/'flow')]
from channel import ns,send,recv,channel
from river import naive_bayes as nb,feature_extraction
import river,cachetools
from upstream import compile_plan,require
assert river.__version__==rv and cachetools.__version__==cv
NAMES=['MultinomialNB','BernoulliNB','ComplementNB','GaussianNB','Cache']
def make(name):
    return cachetools.Cache(maxsize=100000) if name=='Cache' else getattr(nb,name)()
def update(obj,is_cache,x,y):
    if is_cache:return obj.__setitem__(x,y)
    return obj.learn_one(x,y)
def probe(obj,is_cache,x):
    return obj.get(x) if is_cache else obj.predict_proba_one(x)
def everyfour(obj,is_cache,x,i):
    if (i+1)%4==0:return probe(obj,is_cache,x)
    return None
def everythree(obj,is_cache,x,i):
    if (i+1)%3==0:return probe(obj,is_cache,x)
    return None
def callback(ic):return everythree if stage and ic else everyfour
def manual(name):
    # Correct release-specific hand plan. Same transfer implementation.
    ic=name=='Cache'
    fields=['_Cache__data'] if ic else ['feature_counts']
    if name=='ComplementNB':fields.append('feature_totals')
    return dict(fields=fields,returns=not ic and not stage,dense=name in ('BernoulliNB','ComplementNB'),period=3 if stage and ic else 4)
def prior(name):
    return json.loads((D/('v0_'+name+'.json')).read_text('utf8')) if stage else None
def screen():
    report=[]
    for name in NAMES:
        x=make(name);ic=name=='Cache'
        try:r,n=compile_plan(x,callback(ic),ic,prior(name) if name!='GaussianNB' else None)
        except (ValueError,AttributeError) as ex:
            print(name,'refused',ex);report.append([stage,name,'refused',0,0,0,0]);continue
        print(name, r['fields'],r['returns'],r['dense'],r['period'],len(r['graph']),n)
        assert all(r[k]==v for k,v in manual(name).items())
        (D/f'v{stage}_{name}.json').write_text(json.dumps(r,sort_keys=True,indent=1),encoding='utf8')
        report.append([stage,name,'supported',len(r['graph']),n,int(r['dense']),int(r['returns'])])
    with (D/f'screen{stage}.csv').open('w',newline='') as f:
        o=csv.writer(f);o.writerow('stage app outcome parts rebuilt dense returns'.split());o.writerows(report)
def corpus():
    z=T/'sms.zip'
    assert hashlib.sha256(z.read_bytes()).hexdigest()=='1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3'
    texts=zipfile.ZipFile(z).read('SMSSpamCollection').decode('utf8').splitlines()
    bow=feature_extraction.BagOfWords()
    data=[]
    for l in texts:
        if '\t' not in l:continue
        label,x=l.split('\t',1);d=bow.transform_one(x)
        if d:data.append((d,label=='spam'))
    random.Random(3199).shuffle(data)
    return data
def trace(data,name,seed):
    ic=name=='Cache';m=make(name)
    for x,y in data[:1000]:
        if ic:
            for key,z in x.items():m[key]=z
        else:m.learn_one(x,y)
    lower=1000+16*(seed-9101)
    work=data[lower:lower+16]
    # The cache sees the first nonempty token and its frequency in each message.
    if ic:work=[next(iter(x.items())) for x,_ in work]
    return m,work
def result_tag(r,o):
    if r is o:return True
    if r is None:return False
    raise ValueError('unrecognized return')
def state(o,fields):
    return tuple((k,tuple((z,tuple(v.items()) if isinstance(v,dict) else v) for z,v in f.items()) if isinstance(f,dict) else f) for k,f in vars(o).items())
def clean(o,fields,k):
    for f in fields:
        tab=getattr(o,f)
        tab[k]=collections.Counter() if isinstance(tab,collections.defaultdict) else 0
def touched(ic,x):return [x] if ic else list(x)
def serve(s):
    while True:
        msg,_=recv(s)
        if msg is None:return
        start,opening,x,y,patch,due,needglobal=msg
        if start:
            name,fields,other=opening;ic=name=='Cache';m=make(name)
            vars(m).update(other)
        for key,record in patch:
            for f,v in zip(fields,record):getattr(m,f)[key]=v
        t=ns();v=update(m,ic,x,y);cost=ns()-t
        tag=result_tag(v,m)
        if tag!=(not ic and stage==0):raise AssertionError('wrong upstream version')
        reply=[(k,[getattr(m,f)[k] for f in fields]) for k in due]
        small={k:z for k,z in vars(m).items() if k not in fields} if needglobal else {}
        send(s,(reply,small,cost))
def session(s,name,o,work,arm,history,forced=False):
    ic=name=='Cache';cb=callback(ic);given=manual(name)
    init=ns();rebuilt=0
    if arm in ('Hand','Local'):spec=given
    elif arm=='Stale':spec=history
    else:spec,rebuilt=compile_plan(o,cb,ic,history if arm!='Fresh' else None)
    fields=spec['fields']
    if ic:require(len(o)+len(work)<o.maxsize)
    seen=set();dirty={};answers=[];inter=[];up=down=worker=conflicts=carry=flushes=0
    setup=ns()-init;plan=setup;first=True;allglobal={};local=arm=='Local'
    for i,(x,y) in enumerate(work):
        begin=ns()
        if i==6:
            k=touched(ic,work[i-1][0])[0];clean(o,fields,k)
            conflicts+=int(k in dirty);dirty.pop(k,None);seen.discard(k)
        if local or (forced and i==7):
            assert not dirty
            v=update(o,ic,x,y);tag=result_tag(v,o)
            first=True;seen.clear()
        else:
            keys=touched(ic,x);table=getattr(o,fields[0])
            if dirty:carry+=1
            if first:
                allglobal={k:z for k,z in vars(o).items() if k not in fields}
                if arm=='Closure':
                    allglobal.update({f:getattr(o,f) for f in fields});seen.update(table)
                opening=(name,fields,allglobal)
            else:opening=None
            check=(i+1)%spec['period']==0
            need=keys
            patch=[(k,tuple(getattr(o,f)[k] for f in fields)) for k in need if k not in seen and k in table]
            seen.update(k for k,_ in patch)
            for k in keys:
                seen.add(k);dirty[k]=None
            end=(i==len(work)-1 or (forced and i==6))
            due=list(dirty) if end or arm=='Eager' or (check and spec['dense']) else [k for k in keys if k in dirty] if check else []
            needglobal=end or check or arm=='Eager'
            plan+=ns()-begin
            up+=send(s,(first,opening,x,y,patch,due,needglobal))
            # The first whole-field payload may reference the same mapping.
            # Add local observation slots only AFTER send has serialized the old state.
            mark=ns()
            for k in keys:
                # Preserve insertion order on the client, even for unseen terms.
                if k not in table:
                    for f in fields:
                        a=getattr(o,f);a[k]=collections.Counter() if isinstance(a,collections.defaultdict) else 0
            plan+=ns()-mark
            (reply,small,c),v=recv(s);down+=v;worker+=c
            first=False
            for k,record in reply:
                for f,value in zip(fields,record):getattr(o,f)[k]=value
                dirty.pop(k)
            vars(o).update(small);flushes+=int(end)
            tag=spec['returns']
        answers.append(tag)
        inter.append(cb(o,ic,x,i))
    elapsed=ns()-init
    assert not dirty
    return (tuple(answers),tuple(inter),state(o,fields)),[elapsed,up,down,setup,plan,worker,rebuilt,conflicts,carry,flushes]
if __name__=='__main__' and '--screen' in sys.argv:screen()

def compare(out,base):
    return [int(o==b) for o,b in zip(out,base)]
def drive(name,probe_only=False):
    assert __debug__ and name in NAMES and name!='GaussianNB'
    data=corpus();history=prior(name)
    slot=['MultinomialNB','Cache','BernoulliNB','ComplementNB'].index(name)
    cores=(2+4*slot,4+4*slot)
    arms0=['Local','Closure','Hand','Eager','Fresh','Reuse']
    out=D/f'live{stage}_{name}.csv'
    if probe_only:out=D/f'smoke{stage}_{name}.csv'
    with channel(serve,cores=cores) as s,out.open('w',newline='') as fp:
        writer=csv.writer(fp);writer.writerow('stage app seed rep position arm ns up down setup plan service rebuilt conflicts carried flushes returns observed final'.split())
        initial=None
        for seed in ([9130] if probe_only else [9130]+list(range(9101,9121))):
            if initial is None:initial,work=trace(data,name,seed)
            else:
                lo=1000+16*(seed-9101);work=data[lo:lo+16]
                if name=='Cache':work=[next(iter(x.items())) for x,_ in work]
            assert len(work)==16
            def clone():return pickle.loads(pickle.dumps(initial,5))
            base,_=session(s,name,clone(),work,'Local',None)
            for rep in range(1 if seed==9130 else 3):
                arms=arms0.copy()
                if rep==0:
                    arms+=['Barrier']
                    if stage:arms+=['Stale']
                random.Random(str((name,stage,seed,rep))).shuffle(arms)
                for i,arm in enumerate(arms):
                    result,metrics=session(s,name,clone(),work,arm,history,arm=='Barrier')
                    ok=compare(result,base)
                    if arm!='Stale':assert min(ok)==1,(name,stage,seed,rep,arm,ok)
                    if arm=='Reuse':assert metrics[6]==(1 if stage else len(json.loads((D/f'v0_{name}.json').read_text())['graph']))
                    if seed!=9130 or probe_only:writer.writerow([stage,name,seed,rep,i,arm,*metrics,*ok])
            fp.flush();print(stage,name,seed,flush=True)
if __name__=='__main__' and '--screen' not in sys.argv:
    if len(sys.argv)>1:drive(sys.argv[1],'--smoke' in sys.argv)
    else:
        for k in range(2):
            e=dict(os.environ,SAF_STAGE=str(k),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
            subprocess.run([sys.executable,'-B',__file__,'--screen'],env=e,check=True)
            jobs=[subprocess.Popen([sys.executable,'-B',__file__,app],env=e) for app in NAMES if app!='GaussianNB']
            assert [j.wait() for j in jobs]==[0]*4
