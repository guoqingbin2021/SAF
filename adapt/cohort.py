"""Two-process trace harness. No labels or look-ahead in the policy."""
from plans import Plan,D
from policy import Controller
from cohort_policy import Gate
import pickle,sys,csv,random,hashlib,subprocess
import resident as r
from resident import linked,l,ns,channel,send,recv
arms=['Adaptive','Gate','Keys','Prior','Closure','Hand','Local','Eager']
scenes=['keep','hot','reload','cap','small','dense','drift','reverse','edit','churn']
def inputs(data,seed,scene,ic):
    rng=random.Random(seed);ix=rng.sample(range(1000,len(data)),512)
    hot=rng.sample(ix,12)
    out=[];records=[]
    for i,z in enumerate(ix):
        j=i//16
        shifted=(scene=='drift' and j>=16) or (scene=='reverse' and j<16)
        narrow=scene=='hot' or shifted
        burst=scene in ('reload','churn') or shifted
        if narrow and i%5:z=rng.choice(hot)
        if scene=='dense':z=rng.randrange(0,12)
        x,y=data[z]
        if ic:x,y=next(iter(x.items()))
        change=rng.random()<(0.75 if scene=='churn' else .25 if narrow or scene=='edit' else 0.)
        records.append(z)
        out.append(((x,y),change,burst and j>0 and j%8==0,scene=='cap',3 if (scene=='edit' and j>=12) or shifted else 4))
    digest=hashlib.sha256(pickle.dumps(out,5)).hexdigest()
    return out,digest,records
def profile(s,app,obj,work,arm,base=None,bank=None):
    ic=app=='Cache';spec=l.manual(app);f=spec['fields'][0]
    valid=set();stale=set();dirty={};recent={};first=True;full=False;last=None;prior=None
    out=[];ref=[];link=None;ctrl=None
    for j in range(32):
        group=work[j*16:j*16+16]
        _,_,loss,limited,freq=group[0]
        cb=l.everyfour if freq==4 else l.everythree
        tags=[];probes=[];up=down=reads=checks=transit=visited=missing=resets=carry=0
        start=ns()
        if j==0:
            if arm=='Prior':link=bank.get(arm) or linked.Link()
            if arm in ('Keys','Eager','Adaptive','Gate'):link=bank.get(arm) or Plan(True)
            if link:bank[arm]=link
            if arm=='Adaptive':ctrl=Controller()
            if arm=='Gate':ctrl=Gate()
        kind='given'
        if arm=='Prior':
            rule,built=link(obj,cb,ic,None);kind='build' if built and j==0 and not bank.get('started') else 'edit' if built else 'hit'
            bank['started']=1
            f,period=rule['fields'][0],rule['period']
            assert not rule['dense'] and spec['returns']==rule['returns']
        elif link:
            f,d,kind=link(obj,cb,ic);period=d.period
            assert spec['returns']==link.rule['returns']
        else:period=freq
        table=vars(obj)[f]
        if ic:assert len(obj)+16<obj.maxsize
        bound=ns();setup=bound-start
        assert not dirty
        if loss:first=True;valid.clear();stale.clear();recent.clear();full=False
        split=ns()
        if arm=='Gate':
            use=ctrl.choose_table(table,len(valid),full,first,1 if ic else len(group[0][0][0]),limited,loss)
        elif ctrl:
            use=ctrl.choose(len(table),len(valid),full,first,1 if ic else len(group[0][0][0]),limited,loss,arm=='Static')
        else:use=arm=='Closure' and (first or full)
        decision=ns()-split
        # All unresolved values were returned at the preceding barrier.
        promote=use and not full and not first and len(valid)<len(table)
        if promote:first=True
        if use and not full:valid.clear();stale.clear()
        full=use;switch=int(prior is not None and prior!=use);prior=use
        opening=None;opened=int(first and arm!='Local')
        if opened:
            glob={k:v for k,v in vars(obj).items() if k!=f}
            if full:glob[f]=table
            opening=(app,f,glob)
        ready=ns()
        for i,((x,y),edit,*_) in enumerate(group):
            keys=l.touched(ic,x)
            if edit and last is not None:
                l.clean(obj,[f],last);resets+=int(last in dirty)
                if full:stale.add(last)
                else:valid.discard(last)
                dirty.pop(last,None);recent.pop(last,None)
            last=keys[0]
            if arm=='Local':
                tag=l.result_tag(l.update(obj,ic,x,y),obj)
            else:
                if dirty:carry+=1
                tick=ns()
                visited+=len(keys)
                if full:
                    part=[(k,table[k]) for k in keys if k in stale] if stale else []
                    if stale:stale.difference_update(keys)
                else:
                    part=[(k,table[k]) for k in keys if k not in valid and k in table]
                    valid.update(keys)
                missing+=len(part)
                for k in keys:
                    dirty[k]=None
                    if limited:recent.pop(k,None);recent[k]=None
                flush=i==15;read=(i+1)%period==0;reads+=int(read)
                due=list(dirty) if flush or arm=='Eager' else keys if read else []
                retain=None
                if limited and flush:
                    retain=tuple(recent)[-256:];recent=dict.fromkeys(retain);valid=set(recent)
                    full=False;stale.clear()
                wire=ns();checks+=wire-tick
                up+=send(s,(opening,x,y,part,due,flush or read or arm=='Eager',retain))
                opening=None;first=False
                for k in keys:
                    if k not in table:l.clean(obj,[f],k)
                (change,small,tag),count=recv(s);down+=count;transit+=ns()-wire
                for k,v in change:table[k]=v;dirty.pop(k)
                vars(obj).update(small)
                assert tag==spec['returns']
            tags.append(tag);probes.append(cb(obj,ic,x,i))
        if ctrl:ctrl.learn(visited,checks,reads,transit,up+down)
        elapsed=ns()-start
        assert not dirty
        z=(tags,probes,r.state(obj,f))
        if base is None:ref.append(z)
        else:
            assert z==base[j],(arm,app,j,[a==b for a,b in zip(z,base[j])])
            out.append([j+1,elapsed,up,down,setup,kind,decision,ready-bound-decision,checks,transit,int(use),switch,int(promote),opened,int(loss),visited,missing,reads,resets,carry,1,1,1])
    return ref if base is None else out
def main(app,pilot=False,part=None):
    assert __debug__
    ic=app=='Cache';data=l.corpus()
    obj,_=l.trace(data,app,9101)
    small=l.make(app)
    for x,y in data[:12]:
        if ic:
            for key,z in x.items():small[key]=z
        else:small.learn_one(x,y)
    blobs=[pickle.dumps(z,5) for z in [obj,small]]
    tag='cohort_'+(str(part)+'_' if part is not None else '')
    with channel(r.worker,cores=(24,26) if ic else ((4+4*part,6+4*part) if part is not None else (28,30))) as s,(D/(tag+app+'.csv')).open('w',newline='') as fp,(D/(tag+app+'_idx.csv')).open('w',newline='') as f:
        w=csv.writer(fp);w.writerow('seed rank scene digest position arm batch ns up down bind kind decision barrier check transit full switch promote open loss keys upload reads resets carry returns observations close'.split())
        index=csv.writer(f);index.writerow(['seed','scene','indices'])
        for seed in ([12000] if pilot else range(12300,12321)):
            if part is not None and seed!=12300 and (seed-12301)%4!=part:continue
            order=scenes.copy();random.Random(seed).shuffle(order)
            bank={}
            for rank,scene in enumerate(order):
                if seed==12300 and scene!=order[0]:continue
                work,h,indices=inputs(data,seed,scene,ic)
                blob=blobs[scene in ('small','dense','drift','reverse')]
                base=profile(s,app,pickle.loads(blob),work,'Local')
                methods=arms.copy();random.Random(str((app,seed,scene))).shuffle(methods)
                if seed!=12300:index.writerow([seed,scene,' '.join(map(str,indices))])
                for pos,a in enumerate(methods):
                    rows=profile(s,app,pickle.loads(blob),work,a,base,bank)
                    if seed!=12300:w.writerows([[seed,rank,scene,h,pos,a,*q] for q in rows])
                del base
            fp.flush();print(app,seed,flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:main(sys.argv[1],'--pilot' in sys.argv,int(sys.argv[2]) if len(sys.argv)>2 and sys.argv[2].isdigit() else None)
    else:
        jobs=[subprocess.Popen([sys.executable,'-B',__file__,n]) for n in ['Cache','MultinomialNB']]
        assert [p.wait() for p in jobs]==[0,0]
