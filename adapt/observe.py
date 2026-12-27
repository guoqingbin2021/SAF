"""Same process pair, live setters, fallback even between two pending writes."""
from plans import D,Plan
import random,csv,sys,types,importlib.util
import independent as api
import native
from channel import channel,send,recv
from observation import parse
def changed(o,k,i):
    if (i+1)%3==0:return o['k0']
def also(o,k,i):
    if (i+1)%3==0:return o['k1']
def outside(o,k,i):
    if (i+1)%3==0:return o['absent']
def hidden(o,k,i):
    if (i+1)%3==0:return o[hiddenkey]
hiddenkey='k0'
def other(o,k,i):
    if (i+1)%3==0:return unrelated[k]
unrelated={'k0':'none'}
def effect(o,k,i):
    if (i+1)%3==0:
        o['k2']='bad'
        return o[k]
def branch(o,k,i):
    if (i+1)%3==0:return o[k] if i==2 else o['k0']
def wrong(o,k,i):
    if (i+1)%3==0 and i>1:return o[k]
def helper(o,k,i):
    if (i+1)%3==0:return read(o,k)
def read(o,k):return o[k]
def wrong_probe(o,ic,x):
    return o.get('never') if ic else o.predict_proba_one({})
def bad_service(o,ic,x,i):
    if (i+1)%4==0:return probe(o,ic,'k0')
def module(n):
    spec=importlib.util.spec_from_file_location('prior_'+n,D/'archive'/(n+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def worker(s):
    while True:
        msg,_=recv(s)
        if msg is None:return
        opening,op,due=msg
        if opening is not None:o=api.make('LocaleDataDict');o._data.update(opening)
        out=None
        if op:
            lk,k,v,reset=op
            if reset:o[reset[0]]=reset[1]
            out=o[lk],o.__setitem__(k,v)
        send(s,(out,[(a,o[a]) for a in due]))
def work(seed):
    r=random.Random(seed)
    blocks=[]
    for j in range(8):
        b=[]
        for i in range(16):
            k='k0' if i==0 else 'k'+str(r.randint(1,1000))
            b.append(('k1',k,str(r.randrange(10000,99999)),(b[-1][1],'reset') if i==5 else None))
        blocks.append(b)
    return blocks
def fresh():
    o=api.make('LocaleDataDict');o._data.update({'k'+str(i):str(i) for i in range(1024)})
    return o
def run(s,blocks,scenario,local=False):
    o=fresh();plan=Plan();pending={};opening=o._data
    obs=[];answers=[];close=[];drained=reject=remote=0
    def merge(pairs):
        for key,val in pairs:o._data[key]=val;pending.pop(key)
    for j,b in enumerate(blocks):
        cb=api.old if j<4 else changed
        for i,op in enumerate(b):
            lk,k,v,reset=op
            if scenario!='target' and j==4 and i==2:cb=globals()[scenario]
            if j==4 and i==3:cb=changed
            ok=not local
            if ok:
                try:field,d,kind=plan(o,cb)
                except ValueError:
                    assert plan.token is plan.field is None
                    reject+=1;ok=False
                    if pending:
                        drained+=len(pending)
                        send(s,(None,None,list(pending)));merge(recv(s)[0][1])
                    assert not pending
                    opening=o._data
            if reset:o[reset[0]]=reset[1];pending.pop(reset[0],None)
            if ok:
                pending[k]=1
                key=d.key(k)
                due=list(pending) if i==15 else [key] if (i+1)%d.period==0 and key in pending else []
                send(s,(opening,op,due));remote+=1;opening=None
                (res,delta),_=recv(s);merge(delta)
            else:res=o[lk],o.__setitem__(k,v)
            answers.append(res);obs.append(cb(o,k,i))
        assert not pending
        close.append(tuple(o._data.items()))
    return (answers,obs,close),[reject,drained,remote]
def must_fail(f,*args):
    try:f(*args)
    except (TypeError,ValueError,AttributeError,KeyError):return
    raise AssertionError(f)
def boundaries():
    o=fresh();p=Plan()
    for f in (changed,also,hidden,other,effect,branch,wrong,helper):
        for b in (api.compile_new,native.strict):must_fail(b,o,f)
    for f in (hidden,other,effect,branch,wrong,helper,outside):
        p(o,api.edited);must_fail(p,o,f);assert p.token is None
    f=types.FunctionType(api.edited.__code__,globals())
    for g,v in [(api.edited,None),(changed,'k0'),(also,'k1')]:
        f.__code__=g.__code__
        assert p(o,f)[1].target==v and p(o,f)[2]=='hit'
    f.__code__=effect.__code__;must_fail(p,o,f);assert p.cls is None
    f.__code__=api.old.__code__;p(o,f);f.__defaults__=(1,);must_fail(p,o,f);assert p.cls is None
def services():
    import os
    os.environ['SAF_STAGE']='1'
    import linked
    l=linked.l
    for name in ('Cache','MultinomialNB'):
        ic=name=='Cache';obj=l.make(name)
        for old in (True,False):
            def fresh_link():
                a=linked.Link() if old else Plan(True)
                def call(cb):
                    return a(obj,cb,ic,None) if old else a(obj,cb,ic)
                return a,call
            for test in ('code','method','dependency','branch','defaults','same'):
                a,call=fresh_link()
                probe=types.FunctionType(l.probe.__code__,l.__dict__)
                f=types.FunctionType(l.everyfour.__code__,dict(probe=probe))
                call(f);call(f);fn=type(obj).__setitem__ if ic else type(obj).learn_one
                saved=fn.__code__
                try:
                    if test=='code':f.__code__=bad_service.__code__
                    if test=='method':fn.__code__=wrong_probe.__code__
                    if test=='dependency':f.__globals__['probe']=wrong_probe
                    if test=='same':probe.__code__=wrong_probe.__code__
                    if test=='branch':f.__code__=branch.__code__
                    if test=='defaults':f.__defaults__=(1,)
                    must_fail(call,f)
                    assert (a.key is None if old else a.cls is None)
                finally:fn.__code__=saved
                call(l.everythree)
    print('service observer/dependency invalidations passed')
def main(path):
    boundaries()
    prior=module('independent');prior.phase=module('upstream').phase
    prior.edited=changed
    assert prior.compile_new(fresh(),changed)==prior.compile_new(fresh(),api.edited)==('_data',3)
    with channel(api.server,cores=(10,12)) as t,channel(worker,cores=(10,14)) as s,open(path,'w',newline='') as f:
        out=csv.writer(f);out.writerow('seed scenario returns observations close rejects drained calls'.split())
        for seed in range(11101,11121):
            b=work(seed)
            base=prior.run(t,'LocaleDataDict',fresh(),b,'Local')
            try:prior.run(t,'LocaleDataDict',fresh(),b,'Auto',base)
            except AssertionError as e:
                assert e.args[0][-1]==[True,False,True]
            else:raise AssertionError()
            out.writerow([seed,'Prior',1,0,1,0,0,128])
            for scenario in ('target','also','hidden','effect','branch','wrong','helper'):
                ref,_=run(s,b,scenario,True)
                z,m=run(s,b,scenario)
                assert ref==z
                if scenario not in ('target','also'):assert m[0]==1 and m[1]>0 and m[2]==127
                out.writerow([seed,scenario,1,1,1,*m])
    print('20 archived failures reproduced, 140 guarded streams matched')
if __name__=='__main__':
    assert __debug__
    if '--services' in sys.argv:services()
    else:main(sys.argv[1] if len(sys.argv)>1 else D/'observations.csv')
