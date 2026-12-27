"""MNIST sweep on a trusted two-process TCP connection. No synthetic link delay."""
import os,sys,csv,random,hashlib,itertools,platform
from pathlib import Path
D=Path(__file__).resolve().parent
E=D.parent
sys.path.insert(0,str(E/'flow'))
from channel import channel,send,recv,ns
sys.path.insert(0,str(E/'cloud/runtime'))
os.environ['NUMBA_NUM_THREADS']='1'
import cpu, numpy as np, numba
def warm():
    cpu.set_num_threads(1)
    cpu.solve(np.ones(784*64,'f4'),2,'native')
def server(s):
    warm()
    while True:
        m,_=recv(s)
        if m is None:return
        start,upload,k,n,due=m
        if start:w=cpu.Inpaint(np.full((16,64*784),np.nan,'f4'));valid=set()
        for j,b in upload:
            assert j not in valid
            w.images[j]=np.frombuffer(b,'f4');valid.add(j)
        assert k in valid
        t=ns();v=w.update(k,n,'native');calc=ns()-t
        send(s,(v,[(j,w.images[j].tobytes()) for j in due],calc))
def trial(s,a,keys,n,per,arm,expected=None):
    obj=cpu.Inpaint(a.copy())
    st=ns();p=cpu.Planner(obj) if arm in ('SAF','Now') else None
    seen=set();pending=set();up=down=compute=reads=writes=0;answers=[]
    planning=ns()-st
    for t,k in enumerate(keys):
        if arm=='Local':v=obj.update(k,n,'native')
        else:
            ts=ns()
            if p:rd,wr,watch=p.choose(k,t,per,n,'native')
            else:rd,wr,watch={k},{k},({k} if (t+1)%per==0 else set())
            if not t and arm in ('Full','Field'):rd=set(range(16))
            need=sorted(rd-seen);seen.update(need);pending.update(wr)
            # The sole relevant field is a complete array, dirty after each update.
            if arm=='Field':due=list(range(16))
            else:due=sorted(pending if arm=='Now' or t==15 else pending&watch)
            pending.difference_update(due)
            planning+=ns()-ts
            up+=send(s,(t==0,[(j,obj.images[j].tobytes()) for j in need],k,n,due))
            (v,changes,c),u=recv(s);down+=u;compute+=c
            reads+=len(need);writes+=len(changes)
            for j,b in changes:obj.images[j]=np.frombuffer(b,'f4')
        answers.append((v,obj.preview(k,t,per)))
    elapsed=ns()-st
    result=(answers,hashlib.sha256(obj.images).hexdigest())
    if expected is None:return result
    assert not pending and result==expected,(arm,keys,n,per)
    return elapsed,up,down,planning,compute,reads,writes,result[1]
def run(path,part,total):
    import psutil
    assert __debug__
    a=np.load(path,allow_pickle=False)['x_train']
    assert hashlib.sha256(a.tobytes()).hexdigest()=='741c988805d008ac6e4c904b69001ba184c24b2c540a4ef403f4c71b676cf757'
    cpus=(2+part*4,4+part*4)
    print(platform.platform(),sys.version,np.__version__,numba.__version__,cpus,flush=True)
    with channel(server,cores=cpus) as s,(D/('images%d.csv'%part)).open('w',newline='') as fp:
        warm()
        w=csv.writer(fp);w.writerow('seed rows pattern period sweeps rep position arm ns up down plan worker inrows outrows digest'.split())
        for seed in range(8200,8221):
            a0=a[np.random.default_rng(seed).permutation(len(a))[:1024]].astype('f4')
            a0[:,6:22,6:22]=0;a0=a0.reshape(16,-1)
            ids=np.random.default_rng(seed+710).permutation(16).tolist()
            grid=list(itertools.product([2,4,8,12,16],['grouped','shuffle'],[1,4,16],[4,48]))
            random.Random(seed).shuffle(grid)
            for j,(cnt,pat,per,n) in enumerate(grid):
                if seed>8200 and j%total!=part:continue
                if seed==8200 and j>=2:break
                keys=sorted([ids[i%cnt] for i in range(16)],key=ids.index)
                if pat=='shuffle':random.Random(seed*100+cnt).shuffle(keys)
                base=trial(s,a0,keys,n,per,'Local')
                for rep in range(1 if seed==8200 else 3):
                    arms=['Local','SAF','Now','Hand','Full','Field']
                    random.Random(str((seed,j,rep))).shuffle(arms)
                    for i,arm in enumerate(arms):
                        met=trial(s,a0,keys,n,per,arm,base)
                        if seed>8200:w.writerow([seed,cnt,pat,per,n,rep,i,arm,*met])
                fp.flush()
            print(part,seed,flush=True)
if __name__=='__main__':
    if len(sys.argv)==2:
        import subprocess
        jobs=[subprocess.Popen([sys.executable,'-B',__file__,sys.argv[1],str(i),'4']) for i in range(4)]
        assert [x.wait() for x in jobs]==[0]*4
    else:run(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
