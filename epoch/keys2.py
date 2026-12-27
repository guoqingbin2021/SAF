"""Schedule specialization for the same map streams as the FourRQ baseline."""
import sys,random,csv,itertools,builtins,hashlib,json
from pathlib import Path
import stream
from binding import Binding,signature
D=Path(__file__).resolve().parent;E=D.parent
sys.path.insert(0,str(E/'validation'))
from maps import build,p
from protocol import ns,send,recv,l
def first(x):return x[:1]
LAST=p.consumers[2]
BASEMANUAL=p.manual
def supplied_first(n,c):
    return (0,) if c==2 else BASEMANUAL(n,c)
def compile_rules(kinds):
    a={};d={}
    for op,consumer,n in kinds:
        if op not in a:a[op]=stream.operation(p.ops[op])
        if (consumer,n) not in d:d[consumer,n]=stream.demand(p.consumers[consumer],n)
    return tuple((*a[o],d[c,n]) for o,c,n in kinds)
def bind(cache,seq,watch,resets,blocks):
    try:return _bind(cache,seq,watch,resets,blocks)
    except Exception:
        cache.key=cache.value=None
        raise
def _bind(cache,seq,watch,resets,blocks):
    ends=sorted(p.f.partition(len(seq),watch,resets))
    if len(ends)!=len(blocks):raise ValueError('block count')
    size=[e-q for e,q in zip(ends,[-1]+ends)]
    kinds=tuple((o,c,n) for n,(o,c,_) in zip(size,blocks))
    for fn in p.ops:stream.checkglobals(fn,('min','max'))
    key=(kinds,tuple(map(signature,p.ops)),tuple(map(signature,p.consumers)),min,max,
         tuple(id(x.__globals__.get(name,getattr(builtins,name))) for x,name in ((p.ops[2],'max'),(p.ops[3],'min'))))
    return cache.get(key,lambda:compile_rules(kinds))
def run(s,work,base,hand,cache):
    vals,seq,ends,watch,resets,blocks=work
    obj=p.f.make(dict,vals)
    old=cache.misses
    t=ns()
    if hand is None and p.f.partition(len(seq),watch,resets)!=ends:raise ValueError("different boundaries")
    rules=hand if hand is not None else bind(cache,seq,watch,resets,blocks)
    inter={};ret=[];valid=set();i=up=down=svc=0
    stops=sorted(ends)
    setup=plan=ns()-t
    for j,(op,ix,want) in enumerate(rules):
        start=ns();nxt=stops[j]
        b=l.canonical(tuple(seq[i:nxt+1]),ix)
        kill=resets.get(i)
        if kill is not None:obj[kill]=vals[kill]+1234;valid.discard(kill)
        distinct={k for k,d in b}
        mode=int(2*len(distinct)<=len(b) and len(want)<len(b))
        need=distinct-valid;valid.update(need)
        patch={k:obj[k] for k in need}
        notice=None if j+1==len(rules) else watch[nxt]
        if mode:
            # One scan builds start-key indices and aggregate arguments, in demand order.
            x={};saved={};positions=set(want)
            for u,(k,d) in enumerate(b):
                if u in positions:saved[u]=x.get(k)
                x[k]=d if k not in x else x[k]+d if op<2 else max(x[k],d) if op==2 else min(x[k],d)
            keys={};off=[(keys.setdefault(b[u][0],len(keys)),saved[u]) for u in want]
            pay=tuple(keys)
        else:x=b;pay=want
        plan+=ns()-start
        up+=send(s,('builtins.dict' if not j else '',op,mode,x,pay,patch,kill,notice))
        (ans,delta,service),size=recv(s);down+=size;svc+=service
        answer=l.expand(op,ans,off) if mode else ans
        obj.update(delta);i=nxt+1;inter[nxt]=[obj[k] for k in watch[nxt]];ret.append(answer)
    elapsed=ns()-t
    assert (ret,inter,obj)==base
    return elapsed,up,down,setup,plan,svc,cache.misses-old
def main():
    assert __debug__
    with p.channel(p.serve,cores=(20,22)) as s,(D/'keys2.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('seed reuse shape conflict period cycle position arm ns up down setup plan service built digest'.split())
        for seed in range(8100,8121):
            grid=list(itertools.product([0,25,50,75,100],['uniform','zipf'],[0,10,30,50],[1,2,4]))
            random.Random(seed).shuffle(grid)
            for j,opt in enumerate(grid):
                if seed==8100 and j>1:break
                work,_=build(seed,*opt)
                cache=Binding();l.cached.cache_clear()
                for cycle in range(5):
                    p.consumers[2]=first if cycle==4 else LAST
                    p.manual=supplied_first if cycle==4 else BASEMANUAL
                    hand=tuple((op,0,tuple(range(16)) if cb==0 else (0,) if cycle==4 else (15,)) for op,cb,hot in work[-1])
                    base=p.ref('builtins.dict',work)
                    h=hashlib.sha256(json.dumps(base,sort_keys=True).encode()).hexdigest()
                    arms=['Hand','Reuse','Prior','Local','Worker']
                    random.Random(str(('phase2',seed,j,cycle))).shuffle(arms)
                    for i,arm in enumerate(arms):
                        if arm in ['Prior','Local','Worker']:
                            a={'Prior':'Switch','Local':'Local','Worker':'Old'}[arm]
                            z,r=p.run(s,'builtins.dict',work,base,a)
                            met=[*z[:3],None,z[4],z[3],None]
                        else:
                            met=run(s,work,base,hand if arm=='Hand' else None,cache)
                            if arm=='Reuse':assert met[-1]==int(cycle in (0,4))
                        if seed>8100:w.writerow([seed,*opt,cycle,i,arm,*met,h])
                fp.flush()
            print(seed,flush=True)
if __name__=='__main__':main()

