"""At a block boundary check a changed operator before executing any of its calls."""
from pathlib import Path
import sys,csv
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent/'epoch'),str(D.parent/'flow')]
import channel,stream,packed,keys2 as k
from channel import send,recv
def twice(s,k,d):
    v=s[k];s[k]=v+d;s[k]=v+d;return v
def alias(s,k,d):
    t=s;v=t[k];t[k]=v+d;return v
def raw(s,k,d):
    s[k]=s[k]+d;v=s[k];return v
def extra(s,k,d):
    v=s[k];s[k]=s[k]+d;return v
def diff(s,k,d):
    v=s[k];s[d]=v+d;return v
def rotate(s,k,d):
    v=s[k];s[k]=d-v;return v
def known(s,k,d):
    v=s[k];s[k]=v+d;return v
def invalid(x):return x[::0]
def settle(s,obj):
    send(s,('',0,0,(),(),{},None,None))
    (reply,patch,_),_=recv(s)
    assert not reply
    obj.update(patch)
    return patch
def transition(s,obj,cache,fn,ops,args):
    # A fixed, unconditional effect fallback. The incoming plan is cold or
    # bound to the preceding operator. No call is issued before this check.
    try:
        k.p.ops[0]=fn
        rules=k.bind(cache,*ops)
    except ValueError:
        assert cache.value is None and cache.key is None
        patch=settle(s,obj)
        return [fn(obj,key,d) for key,d in args],len(patch)
    raise AssertionError(('admitted unsupported change',rules))
def main():
    assert __debug__
    bad=[k.l.reject1,k.l.reject2,k.l.reject3,twice,alias,raw,extra,diff,rotate]
    rows=[]
    with k.p.channel(k.p.serve,cores=(20,22)) as s:
        orig=k.p.ops[0]
        oldconsumer=k.p.consumers[2]
        for mode in ('stream','packed'):
            if mode=='packed':packed.enable()
            assert stream.operation(k.l.reordered)==(0,1)
            for seed in range(9601,9621):
                work,_=k.build(seed,75,'zipf',50,2)
                params=[work[i] for i in (1,3,4,5)]
                cache=k.Binding()
                for old in ['empty','ready']:
                    k.p.ops[0]=orig
                    if old=='ready':
                        b=k.p.ref('builtins.dict',work)
                        for n in (1,0):assert k.run(s,work,b,None,cache)[-1]==n
                    for f in bad:
                        if old=='ready':
                            k.p.ops[0]=orig;k.bind(cache,*params)
                        k.p.ops[0]=f
                        # A poison socket cannot send a frame. A valid refusal must happen first.
                        try:k.run(None,work,None,None,cache)
                        except ValueError:pass
                        else:raise AssertionError(f)
                        assert cache.value is None and cache.key is None
                        rows.append([mode,seed,old,f.__name__,1,0])
                k.p.ops[0]=orig
                for cb in (k.l.reject4,invalid):
                    k.p.consumers[2]=cb
                    try:k.run(None,work,None,None,cache)
                    except ValueError:pass
                    else:raise AssertionError(cb)
                    assert cache.value is None
                    rows.append([mode,seed,'consumer',cb.__name__,1,0])
                k.p.consumers[2]=oldconsumer
                for form in [0,1]:
                    k.p.ops[0]=orig;k.bind(cache,*params)
                    obj={'x':seed,'y':seed*2}
                    seq=(('x',3),('y',2),('x',4))
                    send(s,('builtins.dict',0,form,{'x':7,'y':2} if form else seq,('x',) if form else (2,0),obj,None,('y',)))
                    (v,patch,_),_=recv(s);obj.update(patch)
                    assert v==([seed] if form else [seed+3,seed]) and patch=={'y':2*seed+2}
                    z,n=transition(s,obj,cache,k.l.reject3,params,[('x',3),('x',1)])
                    assert (n,z,obj)==(1,[seed+10,seed+11],{'x':seed+11,'y':seed*2+2})
                    rows.append([mode,seed,'pending'+str(form),'reject3',1,n])
                    k.p.ops[0]=orig
                    assert k.run(s,work,k.p.ref('builtins.dict',work),None,cache)[-1]==1
                    cache=k.Binding()
    with open(sys.argv[1] if len(sys.argv)>1 else D/'cutover.csv','w',newline='') as h:
        w=csv.writer(h);w.writerow('decoder seed scenario case ok settled'.split());w.writerows(rows)
    print(len(rows),'checks of refusal and settlement passed')
if __name__=='__main__':main()
