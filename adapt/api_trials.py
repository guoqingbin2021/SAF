"""Two fresh receivers. Reuse verified code only, and charge all descriptor work."""
from plans import Plan,D,stamp
from channel import channel,ns,send,recv
import independent as api
from native import source
import random,sys,hashlib,csv,pickle,copy,io
from observation import Demand
from binding import Binding
def instantiate(name):
    if name in EXTRA:
        from extension import create
        return create(name)
    return api.make(name)
EXTRA={}
def serve(s):
    while True:
        msg,_=recv(s)
        if msg is None:return
        start,patch,lk,k,v,keys=msg
        if start:
            n,f,initial=start;o=instantiate(n);tab=vars(o)[f];tab.clear();tab.update(initial)
        tab.update(patch);answer=o[lk];ret=o.__setitem__(k,v)
        send(s,(answer,ret,[(a,tab[a]) for a in keys]))
def execute(s,label,name,arms,objects,work,base=None):
    n=name;field=EXTRA.get(n,api.FIELDS.get(n));plan=None
    out=[];truth=[];result=[]
    for j,b in enumerate(work):
        if j%4==0:
            o=objects[j//4];seen=set();pending={}
        cb=api.old if j in (0,1,6,7) else api.edited
        answers=[];obs=[];up=down=0
        t=ns()
        if arms=='Source':
            if plan is None:plan=Binding()
            typ=type(o);key=(typ,stamp(typ.__setitem__),stamp(typ.__getitem__),stamp(cb))
            prev=plan.misses
            field,p=plan.get(key,lambda:api.compile_new(o,cb))
            kind='build' if j==0 else 'edit' if plan.misses!=prev else 'hit'
        elif arms in ('Compact','Eager'):
            if plan is None:plan=Plan()
            field,d,kind=plan(o,cb);p=d.period
            assert d.target is None
        else:p=4 if j in (0,1,6,7) else 3;kind='given'
        tab=vars(o)[field]
        setup=ns()-t
        for i,(lk,k,v,reset) in enumerate(b):
            if reset:
                a,value=reset;o[a]=value;seen.discard(a);pending.pop(a,None)
            if arms=='Local':
                got=o[lk];ret=o.__setitem__(k,v)
            else:
                start=None
                if i==0 and j%4==0:
                    initial=tab if arms=='Closure' else {}
                    start=(name,field,initial);seen.update(initial)
                patch={} if lk in seen else {lk:tab[lk]}
                seen.add(lk);seen.add(k);pending[k]=None
                due=list(pending) if i==15 or arms=='Eager' else [k] if (i+1)%p==0 else []
                up+=send(s,(start,patch,lk,k,v,due))
                (got,ret,delta),count=recv(s);down+=count
                for a,value in delta:tab[a]=value;pending.pop(a)
            answers.append((got,ret));obs.append(cb(o,k,i))
        elapsed=ns()-t
        assert not pending
        state=([(api.normalize(n,a),b) for a,b in answers],[api.normalize(n,b) for b in obs],[(k,api.normalize(n,v)) for k,v in tab.items()])
        if base is None:truth.append(state)
        else:
            assert state==base[j],(name,j,arms)
            out.append([j+1,elapsed,up,down,setup,kind,1,1,1])
    return truth if base is None else out
def trial(s,label,w):
    native=label.startswith('Native')
    name=label[6:] if native else label
    f=EXTRA.get(name,api.FIELDS.get(name));font=None
    if native:values,font=source(name);initial=dict(values)
    elif name in EXTRA:initial={'k'+str(i):str(i*7) for i in range(1024)}
    else:initial=dict(api.item(name,i,i*7) for i in range(1024))
    def fresh():
        if font:return copy.deepcopy(font['kern'].kernTables[0])
        z=instantiate(name);m=vars(z)[f];m.clear();m.update(initial);return z
    for seed in range(12200,12221):
        r=random.Random(seed);hot=r.sample(list(initial),64);work=[]
        for j in range(8):
            b=[]
            for i in range(16):
                k=r.choice(hot);v=r.randrange(1,31000)
                if native:v=initial[k]+(v%25-12) if font else initial[k]+' '+str(v)
                elif name in EXTRA:v=str(v)
                else:v=api.item(name,0,v)[1]
                lk=b[-1][1] if i%3 else r.choice(hot)
                reset=(b[-1][1],initial[b[-1][1]]) if i==5 else None
                b.append((lk,k,v,reset))
            work.append(b)
        digest=hashlib.sha256(pickle.dumps(work,5)).hexdigest()
        base=execute(s,label,name,'Local',[fresh(),fresh()],work)
        arms=['Compact','Source','Closure','Hand','Eager','Local']
        random.Random(str((label,seed))).shuffle(arms)
        for pos,a in enumerate(arms):
            objects=[fresh(),fresh()]
            rows=execute(s,label,name,a,objects,work,base)
            if a=='Compact' and native:
                for ix,z in enumerate(objects):
                    desired=dict(base[3+ix*4][2])
                    if font:
                        from fontTools.ttLib import TTFont
                        tmp=copy.deepcopy(font);tmp['kern'].kernTables[0]=z
                        dest=io.BytesIO();tmp.save(dest);dest.seek(0)
                        assert TTFont(dest)['kern'].kernTables[0].kernTable==desired
                    else:assert dict(z.items())==desired
            if seed!=12200:w.writerows([[label,seed,digest,pos,a,*z] for z in rows])
def main(extra=False):
    assert __debug__
    with channel(serve,cores=(20,22)) as s,(D/('extra.csv' if extra else 'methods.csv')).open('w',newline='') as f:
        w=csv.writer(f);w.writerow('app seed digest position arm batch ns up down bind kind returns observations close'.split())
        for label in (list(EXTRA) if extra else list(api.TYPES)+['NativeLocaleDataDict','NativeKernTable_format_0']):
            trial(s,label,w);f.flush();print(label,flush=True)
if __name__=='__main__':main('--extra' in sys.argv)
