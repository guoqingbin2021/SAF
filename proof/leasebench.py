"""Two-process trace harness. No labels or look-ahead in the policy."""
from pathlib import Path
import sys
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'adapt'))
from plans import Plan
sys.path.insert(0,str(D.parent/'traceplan'))
from fast import Fast
sys.path.insert(0,str(D.parent/'learn'))
from budget import Budget
from meter import Meter as Scout
import newdata,os,struct
from policy import Controller
from cohort_policy import Gate
import pickle,sys,csv,random,hashlib,subprocess
import resident as r
from resident import linked,l,ns,channel,send,recv
def worker(s):
    while True:
        msg,_=recv(s)
        if msg is None:return
        opening,x,y,part,due,need,retain=msg
        if opening:
            name,f,glob=opening;ic=name=='Cache'
            obj=l.make(name);vars(obj).update(glob)
        tab=getattr(obj,f)
        for k,v in part:tab[k]=v
        v=l.update(obj,ic,x,y)
        tag=l.result_tag(v,obj)
        changes=tab if due is None else [(k,tab[k]) for k in due]
        more={k:v for k,v in vars(obj).items() if k!=f} if need else {}
        if retain is not None:
            new=type(tab)() if ic else type(tab)(tab.default_factory)
            for k in retain:new[k]=tab[k]
            setattr(obj,f,new)
        send(s,(changes,more,tag))
def typed(x):
    if isinstance(x,dict):return (type(x),getattr(x,'default_factory',None),tuple((type(k),k,typed(v)) for k,v in x.items()))
    if type(x) in (list,tuple):return (type(x),tuple(map(typed,x)))
    if type(x) is float:return (float,struct.pack('!d',x))
    if type(x) not in (bool,int,str,bytes,type(None)):raise ValueError(type(x))
    return (type(x),x)
def snapshot(o):
    # Match native insertion order, including inner counts. Construct outside the timer.
    return tuple((k,type(v),getattr(v,'default_factory',None), tuple((type(a),a,type(b),tuple((type(z),z,type(t),t) for z,t in b.items()) if isinstance(b,dict) else b) for a,b in v.items()) if isinstance(v,dict) else typed(v)) for k,v in vars(o).items())
arms='Lease Free FreeReply HandFree Closure Fast'.split()
scenes=['keep','hot','reload','cap','small','dense','drift','reverse','pulse','churn','ordered','expand','contract','grow','shrink','reviews','widen','narrow']
def inputs(data,seed,scene,ic):
    rng=random.Random(seed);ix=rng.sample(range(1000,len(data)),512)
    hot=rng.sample(ix,12)
    if scene=='ordered':
        start=rng.randrange(1000,len(data)-512);ix=list(range(start,start+512))
    out=[];records=[]
    for i,z in enumerate(ix):
        j=i//16
        shifted=(scene=='drift' and j>=16) or (scene=='reverse' and j<16)
        narrow=scene=='hot'
        burst=scene in ('reload','churn') or shifted
        if narrow and i%5:z=rng.choice(hot)
        if (scene=='expand' and j<16) or (scene=='contract' and j>=16):z=rng.choice(hot)
        if scene in ('dense','drift','reverse','pulse'):
            spread=scene=='dense' or (scene=='drift' and j>=16) or (scene=='reverse' and j<16) or (scene=='pulse' and (j//4)%2==1)
            z=rng.randrange(4) if spread else hot[0]%4
            burst=False
        if scene in ('grow','shrink'):z=rng.randrange(48 if (j>=16)==(scene=='grow') else 2)
        if scene in ('widen','narrow'):z=rng.randrange(192 if (j>=16)==(scene=='widen') else 64)
        x,y=data[z]
        if ic:x,y=next(iter(x.items()))
        change=rng.random()<(0.75 if scene=='churn' else .25 if narrow or scene=='edit' else 0.)
        records.append(z)
        out.append(((x,y),change,burst and j>0 and j%8==0,scene=='cap',3 if scene=='hot' and j>=12 else 4))
    digest=hashlib.sha256(pickle.dumps(out,5)).hexdigest()
    return out,digest,records
def profile(s,app,obj,work,arm,base=None,bank=None):
    ic=app=='Cache';spec=l.manual(app);f=spec['fields'][0]
    valid=set();stale=set();dirty={};recent={};first=True;full=False;last=None;prior=None;prev_reply=False
    out=[];ref=[];link=None;ctrl=None
    for j in range(32):
        group=work[j*16:j*16+16]
        _,_,loss,limited,freq=group[0]
        cb=l.everyfour if freq==4 else l.everythree
        tags=[];probes=[];up=down=reads=checks=transit=visited=missing=resets=carry=mode_ns=reply_flip=0;wide=False
        start=ns()
        if j==0:
            if arm in ('Fast','Lease'):link=bank.get(arm) or Fast(True)
            if arm=='Prior':link=bank.get(arm) or linked.Link()
            if arm in ('Keys','Eager','Budget','Scout','Free','FreeReply','ScoutUp'):link=bank.get(arm) or Plan(True)
            if link:bank[arm]=link
            if arm in ('Budget','Up'):ctrl=Budget()
            if arm in ('Scout','ScoutUp','FreeReply'):ctrl=Scout(arm!='FreeReply')
        kind='given'
        if arm=='Prior':
            rule,built=link(obj,cb,ic,None);kind='build' if built and j==0 and not bank.get('started') else 'edit' if built else 'hit'
            bank['started']=1
            f,period=rule['fields'][0],rule['period']
            assert not rule['dense'] and spec['returns']==rule['returns']
        elif link:
            # Only the audited synchronous owner may retain a scoped lease.
            # No external dispatch, other writers, code hooks or signals may intervene.
            # Recheck on entry, callback transition, loss, or a replaced backing table.
            if arm=='Lease' and j and not loss and cb is prev_cb and vars(obj)[f] is previous:
                kind='lease'
            else:
                f,d,kind=link(obj,cb,ic);period=d.period
                prev_cb=cb;previous=vars(obj)[f]
            assert spec['returns']==link.rule['returns']
        else:period=freq
        table=vars(obj)[f]
        if ic:assert len(obj)+16<obj.maxsize
        bound=ns();setup=bound-start
        assert not dirty
        if loss:first=True;valid.clear();stale.clear();recent.clear();full=False
        split=ns()
        if arm in ('Free','HandFree','Fast','Lease'):use=full or (not limited and len(valid)==len(table))
        elif ctrl:
            use=ctrl.opening(table,len(valid),full,loss,limited)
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
                if flush and arm in ('Scout','FreeReply','Budget'):
                    mode_start=ns()
                    # Placeholder creation below will insert every genuinely new entry.
                    total=len(table)+sum(k not in table for k in keys)
                    complete=not stale if full else len(valid)==total
                    if arm in ('Scout','FreeReply','Budget'):wide=ctrl.reply(len(due),total,complete)
                    if wide:due=None
                    reply_flip=int(wide!=prev_reply and j>0)
                    prev_reply=wide
                    mode_ns=ns()-mode_start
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
                if isinstance(change,dict):
                    assert flush and wide and len(change)==len(table)
                    table.update(change);dirty.clear()
                else:
                    for k,v in change:table[k]=v;dirty.pop(k)
                vars(obj).update(small)
                assert tag==spec['returns']
            tags.append(tag);probes.append(cb(obj,ic,x,i))
        if arm in ('Scout','ScoutUp','Budget'):ctrl.observe(checks,visited,missing)
        elapsed=ns()-start
        assert not dirty
        z=(typed(tags),typed(probes),snapshot(obj))
        if base is None:ref.append(z)
        else:
            assert z==base[j],(arm,app,j,[a==b for a,b in zip(z,base[j])])
            out.append([j+1,elapsed,up,down,setup,kind,decision,ready-bound-decision,checks,transit,int(use),switch,int(promote),opened,int(loss),visited,missing,reads,resets,carry,int(wide),reply_flip,mode_ns,1,1,1])
    return ref if base is None else out
def main(app,pilot=False,part=None):
    assert __debug__
    ic=app=='Cache';data=l.corpus()
    import zipfile
    bow=l.feature_extraction.BagOfWords()
    lines=zipfile.ZipFile(l.T/'sms.zip').read('SMSSpamCollection').decode('utf8').splitlines()
    reviews=newdata.stream(Path(os.environ.get('SAF_SENTIMENT',l.T/'sentiment.zip')),bow)
    revblob=pickle.dumps(l.trace(reviews,app,9101)[0],5)
    midblob=pickle.dumps(l.trace(data[:192],app,9101)[0],5)
    orig=[]
    for line in lines:
        if '\t' in line:
            label,text=line.split('\t',1);x=bow.transform_one(text)
            if x:orig.append((x,label=='spam'))
    obj,_=l.trace(data,app,9101)
    small=l.make(app)
    for x,y in data[:4]:
        if ic:
            key,z=next(iter(x.items()));small[key]=z
        else:small.learn_one(x,y)
    medium=l.make(app)
    for x,y in data[:48]:
        if ic:
            key,z=next(iter(x.items()));medium[key]=z
        else:medium.learn_one(x,y)
    medium=pickle.dumps(medium,5)
    blobs=[pickle.dumps(z,5) for z in [obj,small]]
    tag=('pilot_' if pilot else 'lease_')+(str(part)+'_' if part is not None else '')
    with channel(worker,cores=(24,26) if ic else ((4+4*part,6+4*part) if part is not None else (28,30))) as s,(D/(tag+app+'.csv')).open('w',newline='') as fp,(D/(tag+app+'_idx.csv')).open('w',newline='') as f:
        w=csv.writer(fp);w.writerow('seed rank scene digest position arm batch ns up down bind kind decision barrier check transit full switch promote open loss keys upload reads resets carry wide reply_flip mode_ns returns observations close'.split())
        index=csv.writer(f);index.writerow(['seed','scene','indices'])
        for seed in ([17000] if pilot else range(17500,17521)):
            if part is not None and seed!=17500 and (seed-17501)%4!=part:continue
            order=scenes.copy();random.Random(seed).shuffle(order)
            bank={}
            for rank,scene in enumerate(order):
                if seed==17500 and scene!=order[0]:continue
                work,h,indices=inputs(reviews if scene=='reviews' else orig if scene=='ordered' else data,seed,scene,ic)
                blob=pickle.dumps(l.trace(orig,app,9101)[0],5) if scene=='ordered' else blobs[scene in ('small','dense','drift','reverse','pulse')]
                if scene in ("grow","shrink"):blob=medium
                if scene=='reviews':blob=revblob
                if scene in ('widen','narrow'):blob=midblob
                base=profile(s,app,pickle.loads(blob),work,'Local')
                methods=arms.copy();random.Random(str((app,seed,scene))).shuffle(methods)
                if seed!=17500:index.writerow([seed,scene,' '.join(map(str,indices))])
                for pos,a in enumerate(methods):
                    rows=profile(s,app,pickle.loads(blob),work,a,base,bank)
                    if seed!=17500:w.writerows([[seed,rank,scene,h,pos,a,*q] for q in rows])
                del base
            fp.flush();print(app,seed,flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:main(sys.argv[1],'--pilot' in sys.argv,int(sys.argv[2]) if len(sys.argv)>2 and sys.argv[2].isdigit() else None)
    else:
        jobs=[subprocess.Popen([sys.executable,'-B',__file__,n]) for n in ['Cache','MultinomialNB']]
        assert [p.wait() for p in jobs]==[0,0]
