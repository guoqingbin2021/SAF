"""A sequence owns one real receiver, one remote mirror and one code binding."""
import sys,os,random,csv,itertools,hashlib,json,pickle,subprocess
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'epoch'))
os.environ['SAF_STAGE']='1'
import linked
from linked import l
from channel import channel,ns,send,recv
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
        changes=[(k,tab[k]) for k in due]
        more={k:v for k,v in vars(obj).items() if k!=f} if need else {}
        if retain is not None:
            new=type(tab)() if ic else type(tab)(tab.default_factory)
            for k in retain:new[k]=tab[k]
            setattr(obj,f,new)
        send(s,(changes,more,tag))
def mk(data,seed,hot,ratio):
    r=random.Random(seed)
    docs=data[1000:]
    sample=r.sample(docs,512)
    if hot:
        for i in range(512):
            if i%5:sample[i]=sample[r.randrange(12)]
    chosen=set(random.Random(seed+10).sample(range(512),512*ratio//100))
    return [(sample[i],i in chosen) for i in range(512)]
def state(o,f):
    # Equality of receiver fields, table contents and outer key order.
    return tuple((k,{a:dict(b) for a,b in v.items()} if k==f and f=='feature_counts' else dict(v) if isinstance(v,dict) else v,tuple(v) if isinstance(v,dict) else ()) for k,v in vars(o).items())
def profile(s,app,obj,work,arm,policy,base=None,diagnostic=False):
    ic=app=='Cache';manual=l.manual(app);f=manual['fields'][0]
    valid=set();link=linked.Link();out=[];ref=[];first=True
    dirty={};recent={};last=None
    for j in range(32):
        group=work[j*16:j*16+16]
        cb=l.everyfour if not diagnostic or j<12 else l.everythree
        tags=[];probes=[];up=down=hit=stale=flushed=carry=opens=0
        t=ns()
        if j and policy=='reload' and j%8==0:first=True;valid.clear()
        if arm in ('Auto','Eager'):
            try:spec,built=link(obj,cb,ic,None)
            except (ValueError,TypeError,AttributeError):
                assert not dirty
                arm='Local';spec=manual;built=0
            assert spec['fields']==[f] and not spec['dense']
        else:spec=manual;built=0
        freq=spec['period'] if arm in ('Auto','Eager') else (3 if diagnostic and j>=12 else 4)
        if ic:assert len(obj)+16<obj.maxsize
        setup=ns()-t
        for i,((x,y),edit) in enumerate(group):
            keys=l.touched(ic,x)
            if edit and last is not None:
                l.clean(obj,[f],last)
                stale+=int(last in valid);valid.discard(last);dirty.pop(last,None);recent.pop(last,None)
            last=keys[0]
            if arm=='Local' or (diagnostic and i==8):
                assert not dirty
                result=l.result_tag(l.update(obj,ic,x,y),obj)
                first=True;valid.clear();recent.clear()
            else:
                table=getattr(obj,f)
                if dirty:carry+=1
                opening=None
                if first:
                    opens+=1
                    allfields={k:v for k,v in vars(obj).items() if k!=f}
                    if arm=='Closure':
                        allfields[f]=table;valid.update(table)
                    opening=(app,f,allfields)
                hit+=sum(k in valid for k in keys)
                part=[(k,table[k]) for k in keys if k not in valid and k in table]
                for k in keys:
                    valid.add(k);dirty[k]=None
                    if policy=='cap':
                        recent.pop(k,None);recent[k]=None
                flush=i==15 or (diagnostic and i==7)
                read=(i+1)%freq==0
                due=list(dirty) if flush or arm=='Eager' else list(keys) if read else []
                retain=None
                if policy=='cap' and flush:
                    retain=tuple(recent)[-256:]
                    recent=dict.fromkeys(retain);valid=set(recent)
                up+=send(s,(opening,x,y,part,due,flush or read or arm=='Eager',retain))
                first=False
                for k in keys:
                    if k not in table:l.clean(obj,[f],k)
                (change,small,actual),bytes_in=recv(s);down+=bytes_in
                for k,v in change:table[k]=v;dirty.pop(k)
                vars(obj).update(small)
                result=spec['returns']
                assert actual==result
                flushed+=int(flush)
            tags.append(result);probes.append(cb(obj,ic,x,i))
        elapsed=ns()-t
        assert not dirty
        z=(tags,probes,state(obj,f))
        if base is None:ref.append(z)
        else:
            assert z==base[j],(j,app,arm,policy,[a==b for a,b in zip(z,base[j])])
            out.append([j+1,elapsed,setup,up,down,built,opens,hit,stale,carry,flushed,1,1,1])
    return ref if base is None else out
def main(app):
    assert __debug__
    ic=app=='Cache';data=l.corpus();o,_=l.trace(data,app,9101)
    blob=pickle.dumps(o,5)
    with channel(worker,cores=(24,26) if ic else (28,30)) as s,(D/('resident_'+app+'.csv')).open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('seed hot ratio policy diagnostic position arm session ns setup up down built opens hit stale carry flush returns reads close'.split())
        for seed in [10100]+list(range(10101,10121)):
            grid=list(itertools.product((0,1),(0,25,75)))
            random.Random(seed).shuffle(grid)
            for h,r in grid:
                if seed==10100 and (h,r)!=grid[0]:continue
                raw=mk(data,seed,h,r)
                work=[(next(iter(x.items())),edit) if ic else ((x,y),edit) for (x,y),edit in raw]
                for diag in ([False,True] if (h,r)==(1,25) else [False]):
                    base=profile(s,app,pickle.loads(blob),work,'Local','keep',None,diag)
                    policies=['keep'] if diag else ['keep','reload','cap']
                    random.Random(str((seed,h,r))).shuffle(policies)
                    for policy in policies:
                        arms=['Auto','Hand','Closure','Eager','Local']
                        random.Random(str((seed,h,r,policy,diag))).shuffle(arms)
                        for idx,arm in enumerate(arms):
                            rows=profile(s,app,pickle.loads(blob),work,arm,policy,base,diag)
                            if seed!=10100:
                                w.writerows([[seed,h,r,policy,int(diag),idx,arm,*row] for row in rows])
                    del base
            fp.flush();print(seed,app,flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:main(sys.argv[1])
    else:
        jobs=[subprocess.Popen([sys.executable,'-B',__file__,app]) for app in ['MultinomialNB','Cache']]
        assert [j.wait() for j in jobs]==[0,0]
