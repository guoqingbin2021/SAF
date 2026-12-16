"""Positive wrapper, fail-closed guard and local/resume tests."""
import itertools
import json
import multiprocessing as mp
import random
import secrets
import socket
import sys
from study import HERE,send,receive,digest,worker,encode,writes
from profiles import BinaryHeap, DisjointSet, Contract, PROFILES, source_sha, clone, image, apply, patch
from summary import Effects, Local, compile_guarded
from _heapq import heappush

EXTRA = [101,103,107,109,113]
LEAKED = []


def inner(q,c,x):
    q1=q
    heappush(q1,(x,next(c),x))


def outer(q,c,x):
    c1=c
    return inner(q,c1,x)


def escape(q):
    LEAKED.append(q)


def recurse(q):
    return recurse(q)


def fakepush(q,payload):
    return tuple(payload)


def badpush(q,element):
    raise RuntimeError("a rejected call was executed")


class Fixture:
    def __init__(self):
        self.buffer=[]
        self.serial=itertools.count()

    def forward(self,x):
        alias=self.buffer
        q=alias
        outer(q,self.serial,x)

    def leaking(self,x):
        q=self.buffer
        escape(q)

    def expose(self,x):
        return self.buffer

    def mixed(self,x):
        q=self.buffer
        q=self.buffer
        outer(q,self.serial,x)

    def direct(self,x):
        heappush(self.buffer,(x,next(self.serial),x))

    def condition(self,x):
        if next(self.serial)<x:
            heappush(self.buffer,(x,x,x))

    def keyword(self,x):
        outer(q=self.buffer,c=self.serial,x=x)

    def hidden(self,x):
        self.buffer.reverse()

    def cycle(self,x):
        if x<0:
            recurse(self.buffer)

    def callback(self,x):
        x(self.buffer)


def contract(fn):
    return Contract(Fixture,fn,dict(buffer='heap',serial='count'),
                    lambda o,a:len(a)==1 and type(a[0]) is int,source_sha(fn))


def denial_tests():
    rows=[]
    def denied(name,plan,obj,args):
        try:
            plan.plan(obj,args)
        except Local as problem:
            rows.append(dict(case=name,reason=str(problem)))
        else:
            raise AssertionError('unexpected admission '+name)
    for name in ('leaking','expose','mixed','condition','keyword','hidden','cycle','callback'):
        fn = getattr(Fixture,name)
        o=Fixture()
        p=contract(fn)
        state=image(p,o)
        denied(name,Effects(fn,p),o,(1,))
        assert image(p,o)==state and not LEAKED
    p=contract(Fixture.direct)
    p.digest='0'*64
    denied('source drift',Effects(Fixture.direct,p),Fixture(),(1,))
    p=contract(Fixture.direct)
    e=Effects(p.fn,p)
    previous=globals()['heappush']
    try:
        globals()['heappush']=badpush
        denied('callee rebound',e,Fixture(),(1,))
    finally:
        globals()['heappush']=previous
    p=PROFILES['BinaryHeap.insert']
    e=Effects(p.fn,p)
    class CustomList(list):
        pass
    class CustomKey(int):
        pass
    class Child(BinaryHeap):
        pass
    o=BinaryHeap()
    o._heap=CustomList()
    denied('heap subclass',e,o,(1,2,False))
    o=BinaryHeap()
    o._count=iter([1,2])
    denied('different iterator',e,o,(1,2,False))
    assert next(o._count)==1
    denied('key subclass',e,BinaryHeap(),(CustomKey(1),2,False))
    denied('receiver subclass',e,Child(),(1,2,False))
    p=PROFILES['DisjointSet.add']
    o=DisjointSet()
    o._parents=o._sizes
    denied('shared containers',Effects(p.fn,p),o,(3,))
    return rows


def regression_tests():
    observed=[]
    def refuse(name,plan,o,args):
        try:
            plan.plan(o,args)
        except Local as problem:
            observed.append(dict(case=name,reason=str(problem)))
        else:
            raise AssertionError(name)
    p=PROFILES['DisjointSet.add']
    e=compile_guarded(p.fn)
    for field in ('_sizes','_parents','_nbrs','_indices'):
        o=DisjointSet([3])
        del vars(o)[field][3]
        refuse('missing '+field,e,o,(3,))
    o=DisjointSet()
    o._indices[3]=0
    refuse('index only',e,o,(3,))
    p=PROFILES['BinaryHeap.insert']
    e=compile_guarded(p.fn)
    saved=p.fn.__globals__['heappush']
    try:
        p.fn.__globals__['heappush']=fakepush
        try:
            compile_guarded(p.fn)
        except Local as problem:
            observed.append(dict(case='native rebound before compilation',reason=str(problem)))
        else:
            raise AssertionError("native substitution was admitted")
    finally:
        p.fn.__globals__['heappush']=saved
    class Masked(dict):
        def __getitem__(self,key):
            raise AssertionError('custom receiver mapping was evaluated')
    class Key(str):
        pass
    o=BinaryHeap()
    o.__dict__=Masked(vars(o))
    refuse('receiver mapping subclass',e,o,(1,2,False))
    o=BinaryHeap()
    o.__dict__={Key(k):v for k,v in vars(o).items()}
    refuse('field name subclass',e,o,(1,2,False))
    for start in (sys.maxsize-1,sys.maxsize,sys.maxsize+1,-1):
        o=BinaryHeap()
        o._count=itertools.count(start)
        refuse('counter '+str(start),e,o,(1,2,False))
        assert next(o._count)==start
    o=BinaryHeap()
    o._count=itertools.count(0,2)
    refuse('nonunit counter',e,o,(1,2,False))
    refuse('oversized key',e,BinaryHeap(),(1<<2048,2,False))
    o=BinaryHeap()
    o._count=itertools.count(sys.maxsize-2)
    b=clone(p,image(p,o))
    args=(1,2,False)
    sel=writes(e.plan(b,args))
    assert p.fn(o,*args) is True
    apply(p,b,patch(p,o,sel))
    assert image(p,b)==image(p,o) and image(p,b)['_count']==sys.maxsize-1
    refuse('next call after boundary',e,b,(3,4,False))
    return observed


def wrapper():
    p=contract(Fixture.forward)
    e=Effects(p.fn,p)
    assert not e.fallback and e.inline==['outer','inner']
    traces=[]
    for seed in EXTRA:
        o=Fixture()
        client=Fixture()
        rng=random.Random(seed)
        for i in range(32):
            x=rng.randrange(24)
            before=image(p,o)
            assert before==image(p,client)
            w=writes(e.plan(client,(x,)))
            assert before==image(p,client)
            assert w==[(('a','buffer'),),(('a','serial'),)]
            assert p.fn(o,x) is None
            apply(p,client,patch(p,o,w))
            assert image(p,o)==image(p,client)
            traces.append(dict(seed=seed,step=i,x=x,fields=w,actual=digest(image(p,o)),client=digest(image(p,client))))
    return dict(inlined=e.inline,plan=e.plan_src,calls=traces)


def resume(s):
    p=PROFILES['BinaryHeap.insert']
    e=compile_guarded(p.fn)
    runs=[]
    for seed in EXTRA:
        a=BinaryHeap()
        b=BinaryHeap()
        rng=random.Random(seed)
        live=False
        series=[]
        for t in range(32):
            # An integer flag is legal Python but beyond the exact-bool contract.
            # The fresh key guarantees that this particular local call changes state.
            args=(24,11,1) if t==15 else (rng.randrange(24),rng.randrange(500),bool(t%2))
            old=image(p,b)
            assert image(p,a)==old
            reference=p.fn(a,*args)
            try:
                sel=writes(e.plan(b,args))
            except Local as problem:
                assert t==15 and live and image(p,b)==old
                result=p.fn(b,*args)
                send(s,['check'])
                stale=receive(s)
                assert stale==old and stale!=image(p,b)
                live=False
                arm='local'
                why=str(problem)
            else:
                assert t!=15 and image(p,b)==old
                arm='resume' if not live and t else 'open' if not live else 'remote'
                why=''
                if not live:
                    send(s,['open',p.fn.__qualname__,old])
                    assert receive(s)==digest(old)
                    live=True
                send(s,['apply',args,sel])
                result,delta,worker_hash=receive(s)
                apply(p,b,delta)
                assert digest(image(p,a))==worker_hash
            assert type(reference) is type(result) and result==reference and image(p,a)==image(p,b)
            series.append(dict(step=t,args=args,arm=arm,reason=why,result=result,reference=reference,
                                oracle=digest(image(p,a)),client=digest(image(p,b))))
        send(s,['check'])
        final=receive(s)
        assert final==image(p,a)
        runs.append(dict(seed=seed,steps=series,closing=digest(final)))
    return runs


def main():
    try:
        compile_guarded(Fixture.forward)
    except Local as problem:
        assert str(problem) == "unregistered method"
    else:
        raise AssertionError("Test-only driver must not enter the closed adapter")
    result={'denied':denial_tests(),'wrappers':wrapper(),'regressions':regression_tests()}
    with socket.socket() as srv:
        srv.bind(('127.0.0.1',0))
        srv.listen(1)
        srv.settimeout(120)
        token=secrets.token_hex(32)
        process=mp.get_context('spawn').Process(target=worker,args=(srv.getsockname()[1],token))
        process.start()
        try:
            c,_=srv.accept()
            with c:
                c.settimeout(120)
                c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert receive(c)==token
                result['fallback_runs']=resume(c)
                send(c,None)
        finally:
            process.join(8)
            if process.is_alive():
                process.terminate()
                process.join()
        assert process.exitcode==0
    (HERE/'guards.json').write_bytes(encode(result)+b'\n')
    print(len(result['denied']),'denials',len(result['wrappers']['calls']),'wrapper calls',
          len(result['fallback_runs']),'sessions with fallback and reinitialization')
    print(result['denied'])


if __name__=='__main__':
    main()
