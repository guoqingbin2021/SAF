"""Execute versioned receiver programs against full local reference.
The generator supplies an outer key region, a property binding and independent
state. Source-level signatures identify fields and the write footprint."""
from evolve import *
from collect import D
import random,sys,copy,csv,gc,types,psutil
import numpy as np
sys.path.insert(0,str(D.parent/'SAF/extended/realworld/workloads'))
import workloads
FEATURES=['helper','nested','branch','loop','property','write','observation','refusal','recover','schema']
def body(j,form,w,obs,bias):
    expressions=[
       'return self.a[k]',
       'return self.group[k][1]',
       'return self.b[k] if k % 2 else self.a[k]',
       't = 0\n        for i in range(k,k+3):\n            t += self.b[i]\n        return t',
       'return self.value[k]',
       'return self.b[k]',
       'return self.a[k]',
       'return getattr(self,"a")[k]',
       'return self.b[k]',
       'return self.a[k]']
    prop='    @property\n    def value(self):\n        return self.b\n'
    return f"""class Worker{j}:
{prop}    def feature(self,k):
        {expressions[form]}
    def prepare(self,k):
        return self.feature(k) + {bias}
    def compute(self,k):
        self.{w}[k] += 1
        return self.prepare(k) + self.{w}[k]
    def observe(self,k):
        return self.{obs}[k]
    def reset(self,k):
        self.{obs}[k] = 0
"""
def unit(j,spec):
    p=f'm{j//4}.py'
    source=body(j,*spec)
    defs=parse(p,source.encode())[0];g={}
    exec(compile(source,p,'exec'),g) # fixed templates only
    return defs,g['Worker'+str(j)]
def scenarios(seed):
    rng=random.Random(seed)
    data=workloads.data('optdigits')[0]
    spec={i:(0,'x','x',1) for i in range(24)}
    d={};cls={}
    for i in spec:
        part,cls[i]=unit(i,spec[i]);d.update(part)
    yield d,cls
    for it in range(30):
        j=rng.randrange(24) if it%10 not in (8,9) else previous
        kind=it%10;previous=j
        old,w,obs,v=spec[j]
        if kind==5:w='x' if w=='y' else 'y'
        if kind==6:obs='y' if obs=='x' else 'x'
        spec[j]=(kind,w,obs,v+rng.randint(1,9))
        n=641 if kind==9 else 1024
        a=data[rng.randrange(900):][:n].astype('int64')
        initial=dict(a=a[:,:16].sum(axis=1),b=a[:,16:32].sum(axis=1),group=a[:,32:36].copy(),x=np.zeros(n,dtype='i8'),y=np.zeros(n,dtype='i8'))
        keys=rng.sample(range(n-2),8)*2
        src=body(j,*spec[j])
        y={};exec(compile(src,'edit','exec'),y)
        obj=y['Worker'+str(j)]()
        vars(obj).update(copy.deepcopy(initial));gold=[]
        for t,k in enumerate(keys):
            if t==11:obj.reset(k)
            r=obj.compute(k);z=obj.observe(k) if t%3==0 else None
            gold.append((r,z,obj.x.copy(),obj.y.copy()))
        yield j,kind,src,initial,keys,gold,type(obj)
def run_session(cls,initial,keys,plans,ident,gold):
    client=cls();worker=cls()
    vars(client).update(copy.deepcopy(initial))
    vars(worker).update({k:np.full_like(v,-888) for k,v in initial.items()})
    calc,obs,reset=(plans[ident+(name,)] for name in ('compute','observe','reset'))
    local=any(t[0]!='emit' for t in [calc,obs,reset])
    pending=set();nbytes=0;errors=0;closed=False;elapsed=0
    for i,k in enumerate(keys):
        t=ns()
        if i==11:
            client.reset(k)
            for f in reset[2] if not local else ():pending.discard((f,k))
        if local:
            out=client.compute(k)
        else:
            for name in calc[1]:
                field='b' if name=='value' else name
                # The template guarantees k..k+2 contains every possible read.
                for z in range(k,k+3):
                    if (field,z) in pending:continue
                    arr=getattr(client,field)
                    getattr(worker,field)[z]=arr[z];nbytes+=arr.strides[0]
            out=worker.compute(k)
            pending.update((f,k) for f in calc[2])
            due=pending.copy() if i+1==len(keys) else {(f,k) for f in obs[1]}&pending if i%3==0 else set()
            for f,z in due:getattr(client,f)[z]=getattr(worker,f)[z];nbytes+=8
            pending-=due
        note=client.observe(k) if i%3==0 else None
        elapsed+=ns()-t
        val,notice,x,y=gold[i];ok=val==out and notice==note
        for f,truth in [('x',x),('y',y)]:
            v=getattr(client,f).copy()
            for g,z in pending:
                if f==g:v[z]=getattr(worker,f)[z]
            ok=ok and np.array_equal(v,truth)
        errors+=int(not ok)
    closed=np.array_equal(client.x,x) and np.array_equal(client.y,y)
    return elapsed,nbytes,errors,int(closed),int(local)
def process(seed):
    s=scenarios(seed);defs,classes=next(s)
    modes=['Full','File','Method','Dependency','SAF']
    state=cold(defs)
    for seq,(j,kind,src,initial,keys,gold,cls) in enumerate(s):
        p=f'm{j//4}.py';name='Worker'+str(j)
        z=ns();fresh=parse(p,src.encode())[0]
        changed={k for k,v in fresh.items() if defs[k][0]!=v[0]}
        defs.update(fresh);common=ns()-z
        rng=random.Random(seed*130+seq)
        for rep in range(3):
            order=modes.copy();rng.shuffle(order)
            samples={};timing={}
            for pos,arm in enumerate(order):
                gc.disable()
                t=ns();a,n,l=update(arm,state,defs,changed,{p});dt=ns()-t
                gc.enable()
                samples[arm]=a
                timing[arm]=(pos,dt,n,l)
            for arm in order:
                pos,dt,n,l=timing[arm];a=samples[arm]
                exact=int(a==samples['Full'])
                dur,byt,err,closed,local=run_session(cls,initial,keys,a[2],(p,name),gold)
                if arm!='Method':assert exact and not err and closed
                yield seed,seq,FEATURES[kind],rep,pos,arm,common,dt,dur,n,l,exact,err,closed,local,byt
        state=samples['Full']
if __name__=='__main__':
    psutil.Process().cpu_affinity([16])
    with (D/'app.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('seed seq change rep order arm parse_ns build_ns run_ns built linked exact errors closed local bytes'.split())
        for seed in range(4101,4121):
            w.writerows(process(seed));f.flush();print(seed,flush=True)

