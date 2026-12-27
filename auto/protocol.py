"""Timed application of the recognized summaries. All clocks are local nanoseconds."""
import lower as l
from pathlib import Path
import sys,os,csv,random,collections,hashlib,pickle,functools
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent/'flow'),str(D.parent/'SAF/extended/realworld/workloads')]
import fusion as f
from channel import channel,send,recv,ns
ops=[l.add,l.sub,l.high,l.low];consumers=[l.all_values,l.each_eighth,l.last,l.gone]
def manual(w,c):
    return [tuple(range(w)),tuple(range(0,w,8)),(w-1,),()][c]
def instance(vals,seed,regime,width=32):
    rng=random.Random(str((seed,regime,width)))
    seq=[];watch={};reset={};ends=set();blocks=[]
    pool=rng.sample(list(vals),width*8)
    types=[(True,c) for c in (0,1,2,3,0,1,2,3)]
    if regime=='mixed':types=[(hot,c) for hot in [True,False] for c in range(4)]
    rng.shuffle(types)
    for i,(hot,c) in enumerate(types):
        end=(i+1)*width-1
        if i in (2,4,6):reset[len(seq)]=seq[-2][0]
        candidates=pool[i*width:(i+1)*width]
        keys=[rng.choice(candidates[:4]) for j in range(width)] if hot else candidates
        op=(seed+i)%4
        for k in keys:
            delta=rng.randint(1,31)
            if op>1:delta=vals[k]+rng.randint(-2048,2048)
            seq.append((k,delta))
        watch[end]=tuple(keys[-2:]);ends.add(end)
        blocks.append((op,c,hot))
    return vals,seq,ends,watch,reset,blocks
def ref(spec,work):
    vals,seq,ends,watch,resets,blocks=work;o=f.make(f.lookup(spec),vals)
    ans=[];inter={};i=0
    for j,b in enumerate(f.blockify(seq,ends,len(seq))):
        op,c,_=blocks[j]
        if i in resets:o[resets[i]]=vals[resets[i]]+1234
        y=[ops[op](o,k,d) for k,d in b]
        z=consumers[c](y)
        ans.append(list(z) if isinstance(z,(tuple,list)) else [] if z is None else [z])
        i+=len(b);inter[i-1]=[o[k] for k in watch[i-1]]
    return ans,inter,dict(o.items())
def serve(s):
    while True:
        m,_=recv(s)
        if m is None:break
        spec,op,mode,x,pay,patch,kill,obs=m
        if spec:state=f.lookup(spec)();dirty=set()
        t=ns()
        if kill is not None:dirty.discard(kill)
        for k,v in patch.items():state[k]=v;dirty.discard(k)
        ans=[]
        if mode==0:
            # The manual baseline coalesces actual stores and filters output.
            tmp={};want=set(pay);slots={}
            for j,(k,d) in enumerate(x):
                old=tmp[k] if k in tmp else state[k]
                if j in want:slots[j]=old
                tmp[k]=l.apply(op,old,d)
            ans=[slots[j] for j in pay]
            for k,v in tmp.items():state[k]=v
            dirty.update(tmp)
        else:
            # The ordered key list suffices to reconstruct the demanded results.
            ans=[state[k] for k in pay]
            for k,d in x.items():state[k]=l.apply(op,state[k],d)
            dirty.update(x)
        keys=dirty if obs is None else dirty.intersection(obs)
        reply={k:state[k] for k in keys};dirty.difference_update(reply)
        send(s,(ans,reply,ns()-t))
def run(s,spec,work,base,arm,feedback=True):
    vals,seq,ends,watch,resets,blocks=work
    obj=f.make(f.lookup(spec),vals)
    code=arm in ('Auto','All','Switch','Cold','Feedback','Hybrid')
    if not code:
        descriptors=[(op,0,manual(len(seq)//len(blocks),c)) for op,c,_ in blocks]
    t=ns();i=0;up=down=svc=plan=0;inter={};ret=[];valid=set();prev=-1
    results=[];toggles=0;chosen=0
    if code:
        ends=f.partition(len(seq),watch,resets)
    groups=f.blockify(seq,ends,len(seq))
    if code:
        # Reject unsupported observations before any remote state can change.
        if len(groups)!=len(blocks):raise ValueError('mismatched block schedule')
        checked=[]
        for batch,(src,consumer,_) in zip(groups,blocks):
            fn,cb=ops[src],consumers[consumer]
            checked.append((*l.lower(fn),l.demand(cb,len(batch))) if arm=='Cold'
                           else l.plan(fn,cb,len(batch)))
    # A one-block delay is used only in the secondary feedback arm.
    for j,b in enumerate(groups):
        begin=ns();start=begin
        src,consumer,hot=blocks[j]
        if code:
            op,ix,want=checked[j]
            b=l.canonical(b,ix)
        else:op,ix,want=descriptors[j]
        nxt=i+len(b)-1
        kill=resets.get(i)
        if kill is not None:
            obj[kill]=vals[kill]+1234;valid.discard(kill)
        if arm=='Local' or (arm=='Hybrid' and j in (3,7)):
            # The preceding block flushes all pending writes. Reopen cold.
            valid.clear()
            y=[ops[op](obj,k,d) for k,d in b]
            answer=[y[idx] for idx in want]
            mode=-1
        else:
            distinct={k for k,d in b}
            mode=int(arm not in ('Old','Batch'))
            if arm in ('Switch','ManualSwitch','Hybrid'):
                mode=int(2*len(distinct)<=len(b) and len(want)<len(b))
            if arm=='Feedback':
                mode=int(2*len(distinct)<=len(b) and len(want)<len(b))
                if prev!=-1 and abs(2*len(distinct)-len(b))<len(b)*.15:mode=prev
            if j and prev!=mode:toggles+=1
            prev=mode;chosen+=mode
            need=distinct-valid;valid.update(need)
            patch={k:obj[k] for k in need}
            notice=None if j==len(groups)-1 or (arm=='Hybrid' and j+1 in (3,7)) else watch[nxt]
            if mode:
                x=l.combine(op,b)
                full=arm=='All' or len(want)==len(b)
                if full:pay=tuple(x)
                elif want:pay,offset=l.prefix(op,b,want)
                else:pay=()
            else:x=b;pay=want if arm!='Batch' else tuple(range(len(b)))
            plan+=ns()-start
            up+=send(s,(spec if not j else '',op,mode,x,pay,patch,kill,notice))
            (ans,delta,service),size=recv(s);down+=size;svc+=service
            if mode:
                if full:
                    cur=dict(zip(pay,ans,strict=True));arr=[]
                    for k,d in b:
                        old=cur[k];arr.append(old);cur[k]=l.apply(op,old,d)
                    answer=[arr[p] for p in want]
                elif want:answer=l.expand(op,ans,offset)
                else:answer=[]
            elif arm=='Batch':answer=[ans[p] for p in want]
            else:answer=ans
            for k,v in delta.items():obj[k]=v
        i=nxt+1;inter[nxt]=[obj[k] for k in watch[nxt]];ret.append(answer)
        results.append((j,src,consumer,int(hot),mode,ns()-begin))
    elapsed=ns()-t
    assert (ret,inter,dict(obj.items()))==base,(spec,arm)
    return [elapsed,up,down,svc,plan,chosen,toggles,len(seq)],results
def main():
    import workloads
    data=workloads.data('optdigits')[0]
    with channel(serve,cores=(14,24)) as s,(D/'runs.csv').open('w',newline='') as file,(D/'blocks.csv').open('w',newline='') as parts:
        w=csv.writer(file);v=csv.writer(parts)
        w.writerow('seed regime spec arm rep position ns up down service planning compact switches calls trace'.split())
        v.writerow('seed regime spec arm rep j op consumer hot mode ns'.split())
        for regime,first in [('repeat',6101),('mixed',6201)]:
            for seed in range(first-1,first+20):
                vals=f.task(data,seed)[0]
                work=instance(vals,seed,regime)
                digest=hashlib.sha256(pickle.dumps(work[1:],5)).hexdigest()
                for spec in f.SPECS:
                    base=ref(spec,work)
                    for rep in range(1 if seed<first else 3):
                        arms=['Old','Auto','Same','Local']
                        if regime=='repeat':arms+=['All','Batch','Cold']
                        else:arms+=['Switch','ManualSwitch']
                        random.Random(str((regime,seed,spec,rep))).shuffle(arms)
                        for j,a in enumerate(arms):
                            z,r=run(s,spec,work,base,a)
                            if seed<first:continue
                            w.writerow([seed,regime,spec,a,rep,j,*z,digest])
                            v.writerows([[seed,regime,spec,a,rep,*t] for t in r])
                file.flush();parts.flush();print(regime,seed,flush=True)
if __name__=='__main__':main()

