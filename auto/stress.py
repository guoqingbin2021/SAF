"""Effects, demand, stale code and coalescing counterchecks on generated inputs."""
import lower as l, random,csv,hashlib,sys
from pathlib import Path
D=Path(__file__).resolve().parent
def test(s):
    rng=random.Random(s)
    trials=0
    for j in range(64):
        n=rng.randint(1,100);init=dict.fromkeys(range(8),0)
        for k in init:init[k]=rng.randrange(-10000,10000)
        b=[(rng.randrange(8),rng.randint(-200,200)) for _ in range(n)]
        for fn in (l.add,l.sub,l.high,l.low,l.reordered):
            for consumer in (l.all_values,l.each_eighth,l.last,l.gone):
                op,ix,want=l.plan(fn,consumer,n)
                ref=init.copy()
                yy=[fn(ref,*((k,d) if ix==0 else (d,k))) for k,d in b]
                gold=consumer(yy);group=l.combine(op,b)
                actual=init.copy()
                for k,d in group.items():actual[k]=l.apply(op,actual[k],d)
                keys,offsets=l.prefix(op,b,want)
                ans=l.expand(op,[init[k] for k in keys],offsets)
                if consumer==l.gone:assert gold==None and ans==[]
                elif consumer==l.last:assert ans==[gold]
                else:assert ans==gold
                assert ref==actual
                trials+=1
    bad=0
    for fn in [l.reject1,l.reject2,l.reject3]:
        try:l.lower(fn)
        except ValueError:bad+=1
    try:l.demand(l.reject4,8)
    except ValueError:bad+=1
    assert bad==4
    # Same function object, revised code. Preserve the old result explicitly as a negative control.
    old=l.add.__code__;d=rng.randrange(1,1024)
    try:
        before=l.plan(l.add,l.last,8)
        l.add.__code__=l.sub.__code__
        nxt=l.plan(l.add,l.last,8)
        assert before[0]!=nxt[0]
        obj={0:0};l.add(obj,0,d)
        assert l.apply(before[0],0,d)!=obj[0]==l.apply(nxt[0],0,d)
    finally:l.add.__code__=old
    return [s,trials,bad,1,1]
if __name__=='__main__':
    with (D/'stress.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('seed cases rejected stale repaired'.split())
        for i in range(6301,6321):w.writerow(test(i))

