"""Compare standalone callers with packet execution and exercise migration under pending state."""
import observer as O,regions as R,random,sys,csv
from pathlib import Path
def driver(step,batches,rows,emit):
    a=step(batches[0])
    b=step(batches[1])
    if a%2:
        p=step(batches[2])
        q=step(batches[3])
    else:
        p=step(batches[3])
        emit(rows[0]['count'])
        q=step(batches[2])
    emit((a,b,q,p))
    rows[0]['count']=5
    c=step(batches[a%2])
    try:
        d=step(batches[1])
        e=step(batches[2])
        if q%2:raise ValueError()
    except ValueError:
        emit(c)
    u=step(batches[2])
    v=step(batches[2])
    return [a,b,c,p,q,d,e,v,u]
def changed(batches,rows,step,emit):
    step(batches[0])
    step(batches[1])
    emit(rows[batches[0][-1][0]]['count'])
def bad(batches,rows,step,emit):
    step(batches[0])
    if rows[1]['count']:emit(rows[0]['count'])
def illegal(step,batches,rows,emit):
    step=emit
    x=step(batches[0])
    return x
def trial(seed,fn,n):
    b=random.Random(seed)
    init=[b.randrange(5000) for i in range(7)]
    batches=[[(b.randrange(7),b.randrange(1,256)) for j in range(4)] for i in range(n)]
    def run(transformed):
        rows={i:{'count':v} for i,v in enumerate(init)}
        emits=[];returns=[];sizes=[]
        def apply(batch):
            for key,x in batch:
                rows[key]['count']+=x
            r=rows[key]['count'];returns.append(r);return r
        def step(batch):
            sizes.append(1);return apply(batch)
        def packet(batch):
            sizes.append(len(batch));return tuple(apply(v) for v in batch)
        if fn==driver:
            reply=O.lower(fn,n)(step,batches,rows,emits.append,packet) if transformed else fn(step,batches,rows,emits.append)
        elif not transformed:reply=fn(batches,rows,step,emits.append)
        else:
            reply=None
            unmarked=[(0,b,{},None,False) for b in batches];pending=[]
            for _,batch,_,obs,_ in O.materialize(unmarked,O.compile_reads(fn,n)):
                pending.append(batch)
                if obs is not None:
                    packet(pending);pending=[];emits.append(rows[obs]['count'])
            if pending:packet(pending)
        return (reply,emits,returns,rows),sizes
    original,s=run(False);test,q=run(True)
    assert original==test
    return [seed,fn.__name__,len(s),len(q),len(test[1]),int(test[2][0]%2),1]
def transition(seed):
    r=random.Random(seed);values=dict(x=r.randrange(100000),p=(10,33))
    ins=dict(x=('int',1),p=('tuple',1))
    # Expected links specify the update policy independently of the source analyzer.
    for mode,old,new,expect in [
        ('keep','a=x+1','a=x+1',{'a':'a'}),
        ('rename','a=x+1','b=x+1',{'a':'b'}),
        ('add','a=x','a=x\nb=1',{'a':'a'}),
        ('drop','a=x\nb=1','b=1',{'b':'b'}),
        ('constant','a=x+1','a=x+2',{}),
        ('dependency','a=x+1\nb=a*2','a=x-1\nb=a*2',{}),
        ('chain','a=x+1\nb=a*2','z=x+1\nd=z*2',{'a':'z','b':'d'}),
        ('index','a=p[0]','a=p[1]',{}),
        ('epoch','a=x','a=x',{}),
        ('layout','a=x','a=x',{}),
        ('ambiguous','a=x','b=x\nc=x',{}),
        ('duplicate','a=x\nb=x','c=x',{}),
        ('unknown','a=x','b=abs(x)',{})]:
        def eval_fields(src):
            result={};exec(src,dict(values),result);return result
        base,newbase=eval_fields(old),eval_fields(new)
        typ=lambda d:{k:'i64' for k in d}
        tags=typ(newbase)
        if mode=='layout':tags['a']='i32'
        links=R.migrate(old,new,ins,ins if mode!='epoch' else {**ins,'x':('int',2)},typ(base),tags)
        assert links==expect
        local=base.copy();patch={k:r.randrange(3,100) for k in base}
        for k,v in patch.items():local[k]+=v
        correct={**newbase,**{v:local[k] for k,v in expect.items()}}
        client=base.copy();remote={k:base[k]+v for k,v in patch.items()}
        flushed=set(remote)-set(links)
        client.update({k:remote[k] for k in flushed})
        assert all(client[k]==local[k] for k in flushed)
        pending={v:remote[k] for k,v in links.items()}
        client=newbase.copy()
        for k in client:
            if k in pending:pending[k]+=1
            else:client[k]+=1
            correct[k]+=1
        key=next(iter(client))
        if key in pending:client[key]=pending.pop(key)
        assert client[key]==correct[key]
        client.update(pending);assert list(client.items())==list(correct.items())
        yield [seed,mode,len(links),len(flushed),1]
def main(out):
    for f in [lambda:O.compile_reads(bad,1),lambda:O.lower(illegal,3),lambda:R.origins('a=b\nb=a',{})]:
        try:f();assert False
        except O.Reject:pass
    assert R.box(R.repair,(28,28))==((5,16,7,18),(6,15,8,17))
    with (out/'callers.csv').open('w',newline='') as a,(out/'migration.csv').open('w',newline='') as b:
        u=csv.writer(a);v=csv.writer(b)
        u.writerow('seed caller steps packets observations parity ok'.split())
        v.writerow('seed change retained settled ok'.split())
        for i in range(23401,23421):
            for f,n in [(driver,4),(O.short,6),(O.periodic,32),(changed,2)]:u.writerow(trial(i,f,n))
            v.writerows(transition(i))
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent)
