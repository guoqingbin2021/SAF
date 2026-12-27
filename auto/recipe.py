"""Finite candidate generation over installed fixtures. No package dispatch."""
from pathlib import Path
import sys,inspect,pickle,random,hashlib,csv,collections,time
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent/'delta'),str(D.parent/'flow')]
from bindings import compile_plan,project
from channel import send,recv,channel,ns
def need(x):
    if not x:raise ValueError('domain')
def atom(x):return type(x) in (str,bytes,bool,int,float,type(None))
def pack(x):return pickle.dumps(x,5)
def attr(o,method):return getattr(o,method)
def snapshot(o):
    # Opaque pickle state when available. For cyclic public mappings compare
    # their complete ordered public representation. Neither proves purity.
    try:return hashlib.sha256(pack(o)).digest()
    except (RecursionError,TypeError,AttributeError,pickle.PicklingError):
        if isinstance(o,dict):return hashlib.sha256(pack(list(o.items()))).digest()
        return hashlib.sha256(pack(vars(o))).digest()
def observe(o,op,k):
    try:
        r=attr(o,op)(k);need(atom(r))
        return type(r).__name__,r
    except (KeyError,IndexError) as e:return type(e).__name__,None
def restore(cls,r,values,n):
    if r=='field':
        v=object.__new__(cls);vars(v).update(values);return v
    if r=='elements':return cls(values)
    policy=r.split('-')[0]
    if policy=='copy':return cls(dict(values))
    v=cls() if policy=='empty' else cls(n+1)
    for k,val in values:v[k]=val
    return v
def index(o,op,r,keys):
    if r=='field':
        plan=compile_plan(type(o),op);need(type(o).__new__ is object.__new__)
        def select(q):
            rec={};seen=set()
            for k in q:
                for name,trans,mode in plan[0]:
                    u=k if trans=='arg' else k.lower()
                    table=vars(o)[name]
                    need(type(table) in (set,dict,collections.OrderedDict))
                    target=rec.setdefault(name,type(table)())
                    if u in table:
                        if type(table)==set:target.add(u)
                        else:target[u]=table[u]
            return rec
        return select
    if r=='elements':
        need(op=='__contains__' and not hasattr(o,'items'))
        vals=set(o);need(len(vals)==len(o) and all(type(v)==str for v in vals))
        return lambda q:[k for k in q if k in vals]
    raw=list(o.items());need(len(raw)==len(keys) and all(isinstance(k,str) and atom(v) for k,v in raw))
    raw=[(str(k),v) for k,v in raw]
    idx=(lambda x:x) if r.endswith('exact') else str.lower
    remap={idx(k):(k,v) for k,v in raw}
    need(len(remap)==len(raw) and all(idx(k) in remap for k in keys))
    return lambda q:[remap[k] for k in dict.fromkeys(map(idx,q)) if k in remap]
def admissible(o,op,keys):
    need(len(keys)>=32 and len(set(keys))==len(keys))
    # Explicit expiry attributes and time-based lookups are outside scope.
    if any(w in k.lower() for k in getattr(o,'__dict__',{}) for w in ['timer','expires','clock']):raise ValueError('time')
    fn=getattr(type(o),op)
    return fn
def calibrate(o,op,keys,prior=None,checked=True,stress=True):
    typ=type(o);admissible(o,op,keys)
    test=[keys[i] for i in [0,2,-1,5,1,2,6]]
    if stress:test+=['No_such_kEy_999__',keys[1].swapcase()]
    orig=snapshot(o)
    ans=[observe(o,op,k) for k in test]
    if orig!=snapshot(o):raise ValueError('effect')
    allr=['field','elements']+[a+'-'+b for a in ('empty','copy','size') for b in ('exact','lower')]
    trials=0;errors=[]
    for r in ([prior] if prior else [])+[v for v in allr if v!=prior]:
        trials+=1
        try:
            f=index(o,op,r,keys);buf=f(test)
            clone=restore(typ,r,pickle.loads(pack(buf)),len(keys))
            sig=snapshot(clone)
            ys=[observe(clone,op,k) for k in test]
            if ys!=ans:errors.append(r+':answer');continue
            if sig!=snapshot(clone):errors.append(r+':effect');continue
            if orig!=snapshot(o):raise RuntimeError('inspector changed source')
            return (r,f),trials,errors
        except Exception as e:errors.append(r+':'+type(e).__name__)
    if snapshot(o)!=orig:errors.append("inspector-effect")
    return None,trials,errors
def search(o,op,keys,**kw):
    try:return calibrate(o,op,keys,**kw)
    except Exception as e:return None,0,[type(e).__name__+':'+str(e)[:38]]
def worker(s):
    while True:
        msg,_=recv(s)
        if msg is None:break
        cls,r,payload,n,op,q=msg
        try:
            inst=restore(cls,r,payload,n);sig=snapshot(inst)
            v=[observe(inst,op,k) for k in q]
            out=(v,sig==snapshot(inst))
        except Exception:out=([],False)
        send(s,out)
def quick(o,op,keys,p):
    if not p:return False
    r,f=p
    q=[keys[i] for i in [9,-9,13,17,26]]
    u=restore(type(o),r,pickle.loads(pack(f(q))),len(keys))
    return all(observe(o,op,k)==observe(u,op,k) for k in q)
def test(o,keys,op,s,ident,p,seed):
    rng=random.Random(str((seed,ident)))
    q=rng.sample(keys,32)
    r,f=p;prior=snapshot(o)
    ref=[observe(o,op,k) for k in q]
    clean=prior==snapshot(o)
    payload=f(q)
    msg=(type(o),r,payload,len(keys),op,q)
    up=send(s,msg)
    (ans,stable),down=recv(s)
    full=len(pack((type(o),r,f(keys),len(keys),op,q)))+4
    passed=clean and ans==ref and stable and all(k not in ('KeyError','IndexError') for k,v in ans)
    stress=[q[0].swapcase(),q[1]+'missing',q[-1]]+q[:4]
    expected=[observe(o,op,k) for k in stress]
    send(s,(type(o),r,f(stress),len(keys),op,stress))
    (alt,good),_=recv(s)
    need(snapshot(o)==prior)
    return [seed,hashlib.sha256(pack(q)).hexdigest(),int(passed),int(good and alt==expected and prior==snapshot(o)),up,full,down]
def evaluate(panel,name,trial=True):
    summaries=[];rows=[];measures=[]
    with channel(worker,cores=(10,20)) as s:
        for pkg,cls,builder,keys in panel():
            for op in ['__contains__','__getitem__']:
                ident=(pkg,cls,op);report=[*ident]
                try:
                    o=builder();start=ns();p,n,err=search(o,op,keys);dt=ns()-start
                    good=small=stress=0
                    if p:
                        for seed in range(6101,6121):
                            a=test(o,keys,op,s,ident,p,seed);rows.append([*ident,*a])
                            good+=a[2];small+=int(a[4]<a[5]);stress+=a[3]
                    report+=[p[0] if p else 'reject',n,'|'.join(err),dt,good,small,stress]
                except Exception as e:
                    report+=['exception',0,type(e).__name__+' '+str(e)[:60],0,0,0,0]
                summaries.append(report)
                print(report[:5],report[7:],flush=True)
    for label,h,data in [('slots','package cls op rule attempts reason ns correct smaller stress',summaries),('requests','package cls op seed trace correct stress up full down',rows)]:
        with (D/(name+'_'+label+'.csv')).open('w',newline='',encoding='utf8') as f:
            w=csv.writer(f);w.writerow(h.split());w.writerows(data)
if __name__=='__main__':
    from panel import panel
    evaluate(panel,'fixed')

