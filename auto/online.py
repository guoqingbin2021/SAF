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
def profile():
    # Calibration from the earlier mixed streams. Both adaptive variants get the same table.
    from statistics import median
    table=collections.defaultdict(list)
    with (D/'blocks.csv').open() as f0:
        for r in csv.DictReader(f0):
            if r['regime']=='mixed' and r['arm'] in ('Old','Auto'):
                key=r['spec'],int(r['hot']),int(r['consumer'])
                table[key,r['arm']].append(int(r['ns']))
    return {(k,i):float(median(v)) for (k,i),v in table.items()}
def run(s,spec,work,base,arm,profile=None):
    vals,seq,ends,watch,resets,blocks=work
    obj=f.make(f.lookup(spec),vals)
    code=arm in ('Fast','Online','Auto')
    if not code:
        descriptors=[(op,0,manual(len(seq)//len(blocks),c)) for op,c,_ in blocks]
    t=ns();i=0;history={};up=down=svc=plan=0;inter={};ret=[];valid=set();prev=-1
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
        if arm=='Local':
            y=[ops[op](obj,k,d) for k,d in b]
            answer=[y[idx] for idx in want]
            mode=-1
        else:
            distinct={k for k,d in b}
            mode=int(arm not in ('Old','Batch'))
            adapt=arm in ('Online','MatchedOnline')
            quick=arm in ('Fast','ExpertFast')
            if adapt:
                # Input keys and the output mask are visible before dispatch.
                ix1=(spec,int(len(distinct)*2<=len(b)),consumer)
                a0=profile[ix1,'Old'];a1=profile[ix1,'Auto']
                forward=history.get((ix1,'Old'),a0)
                compact=history.get((ix1,'Auto'),a1)
                mode=int(compact<forward)
                if prev!=-1 and abs(compact-forward)<.03*min(forward,compact):mode=prev
            if j and prev!=mode:toggles+=1
            prev=mode;chosen+=mode
            need=distinct-valid;valid.update(need)
            patch={k:obj[k] for k in need}
            notice=None if j==len(groups)-1 else watch[nxt]
            if mode:
                full=len(want)==len(b)
                if quick:
                    # One pass derives both per-key deltas and requested prefixes.
                    x={};prefixes={};starts={};mask=set(want)
                    if op<2:
                        for pos,(key,d) in enumerate(b):
                            if pos in mask:
                                prefixes[pos]=(key,x.get(key))
                                starts[key]=None
                            x[key]=x.get(key,0)+d
                    else:
                        fn=max if op==2 else min
                        for pos,(key,d) in enumerate(b):
                            if pos in mask:
                                prefixes[pos]=(key,x.get(key))
                                starts[key]=None
                            x[key]=fn(x[key],d) if key in x else d
                    offset=[prefixes[pos] for pos in want]
                    pay=tuple(k for k in starts if k not in patch)
                else:
                    x=l.combine(op,b)
                    if full:pay=tuple(x)
                    elif want:pay,offset=l.prefix(op,b,want)
                    else:pay=()
            else:x=b;pay=want if arm!='Batch' else tuple(range(len(b)))
            plan+=ns()-start
            up+=send(s,(spec if not j else '',op,mode,x,pay,patch,kill,notice))
            (ans,delta,service),size=recv(s);down+=size;svc+=service
            if mode:
                if quick:
                    starts.update(patch);starts.update(zip(pay,ans,strict=True))
                    answer=[starts[k] if d is None else l.apply(op,starts[k],d) for k,d in offset]
                elif full:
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
        elapsed_block=ns()-begin
        if arm in ('Online','MatchedOnline'):
            # Smooth the observed time for the chosen action only.
            key=ix1,'Auto' if mode else 'Old'
            history[key]=.8*history.get(key,profile[key])+.2*elapsed_block
        results.append((j,src,consumer,int(hot),mode,elapsed_block))
    elapsed=ns()-t
    assert (ret,inter,dict(obj.items()))==base,(spec,arm)
    return [elapsed,up,down,svc,plan,chosen,toggles,len(seq)],results
def main():
    import workloads
    data=workloads.data('optdigits')[0];pol=profile()
    with channel(serve,cores=(12,22)) as s,(D/'online.csv').open('w',newline='') as file,(D/'online_blocks.csv').open('w',newline='') as parts:
        w=csv.writer(file);v=csv.writer(parts)
        w.writerow('seed regime spec arm rep position ns up down service planning compact switches calls trace'.split())
        v.writerow('seed regime spec arm rep j op consumer hot mode ns'.split())
        for seed in range(6400,6421):
            vals=f.task(data,seed)[0]
            work=instance(vals,seed,'mixed')
            # Four consecutive mixed phases. Preserve observations and cuts across phases.
            vs,seq,ends,watch,resets,blocks=work
            for i in range(1,4):
                more=instance(vals,seed+i*700,'mixed')
                base=len(seq);seq.extend(more[1]);ends.update(k+base for k in more[2])
                watch.update({base+k:v for k,v in more[3].items()})
                resets.update({base+k:v for k,v in more[4].items()});blocks.extend(more[5])
            digest=hashlib.sha256(pickle.dumps(work[1:],5)).hexdigest()
            for spec in f.SPECS:
                gold=ref(spec,work)
                for rep in range(1 if seed==6400 else 3):
                    arms=['Old','Auto','Fast','ExpertFast','Online','MatchedOnline','Local']
                    random.Random(str(('future',seed,spec,rep))).shuffle(arms)
                    for j,a in enumerate(arms):
                        z,r=run(s,spec,work,gold,a,pol)
                        if seed==6400:continue
                        w.writerow([seed,'shift',spec,a,rep,j,*z,digest])
                        v.writerows([[seed,'shift',spec,a,rep,*t] for t in r])
            file.flush();parts.flush();print(seed,flush=True)
if __name__=='__main__':main()
