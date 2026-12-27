"""Run the shipped key protocol with overlapping pools, observed and pending resets."""
from pathlib import Path
import csv,itertools,random,sys,json,hashlib
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'auto'))
import protocol as p
def build(seed,reuse,shape,conflict,period):
    rng=random.Random(seed)
    fresh=iter(rng.sample(range(1,2000),240))
    vals={};seq=[];ends=set();watch={};reset={};blocks=[];last=[]
    pending=set();r=hits=kills=reads=touch=0;seen=set();waiting=set();readcancel=0
    positions=set(random.Random(seed+3).sample(range(1,11),conflict//10))
    for j in range(11):
        retained=rng.sample(last,reuse//25*2) if j else []
        keys=retained+[next(fresh) for _ in range(8-len(retained))]
        rng.shuffle(keys)
        vals.update({k:k*10000 for k in keys})
        if j in positions:
            target=next((k for k in keys if k in pending and k in last),next(k for k in last if k in pending))
            reset[len(seq)]=target;pending.remove(target);kills+=1;waiting.add(target)
        r+=len(set(keys)&set(last));hits+=len(set(keys)&seen);touch+=len(keys)
        reads+=len(waiting.intersection(keys));waiting.difference_update(keys)
        seen.update(keys)
        weights=[1/(i+1)**1.4 if shape=='zipf' else 1 for i in range(8)]
        order=keys+rng.choices(keys,weights=weights,k=8);rng.shuffle(order)
        op=(seed+j)%4
        for k in order:
            x=rng.randrange(1,24) if op<2 else vals[k]+rng.randrange(-130,130)
            seq.append((k,x))
        pending.update(keys)
        end=len(seq)-1;ends.add(end)
        watch[end]=tuple(keys[:2]) if (j+1)%period==0 else ()
        pending.difference_update(watch[end])
        blocks.append((op,0 if j%2 else 2,True));last=keys
    return (vals,seq,ends,watch,reset,blocks),(r,hits,kills,reads,len(pending),sum(map(len,watch.values())))
def main():
    assert __debug__
    with p.channel(p.serve,cores=(20,22)) as s,(D/'maps.csv').open('w',newline='') as fp:
        w=csv.writer(fp)
        w.writerow('seed reuse shape conflict period rep position arm ns up down service planning compact switches calls overlap hits kills reread pending probes trace'.split())
        for seed in range(8100,8121):
            grid=list(itertools.product([0,25,50,75,100],['uniform','zipf'],[0,10,30,50],[1,2,4]))
            random.Random(seed).shuffle(grid)
            for j,opt in enumerate(grid):
                if seed==8100 and j>1:break
                work,c=build(seed,*opt)
                spec='builtins.dict'
                base=p.ref(spec,work)
                digest=hashlib.sha256(json.dumps(work[1:],default=sorted).encode()).hexdigest()
                for rep in range(3):
                    arms=['Switch','ManualSwitch','Old','Auto','Hybrid','Local']
                    random.Random(str((seed,j,rep))).shuffle(arms)
                    for i,arm in enumerate(arms):
                        z,r=p.run(s,spec,work,base,arm)
                        if arm=='Hybrid':assert sum(x[4]==-1 for x in r)==2
                        if seed>8100:w.writerow([seed,*opt,rep,i,arm,*z,*c,digest])
                fp.flush()
            print(seed,flush=True)
if __name__=='__main__':main()
