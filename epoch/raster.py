"""Code-only reuse with independent data ownership on every session."""
import sys,os,csv,random,hashlib,itertools,platform,ast
from pathlib import Path
from binding import Binding,signature,layout
D=Path(__file__).resolve().parent;E=D.parent
sys.path.insert(0,str(E/'validation'))
from images import cpu,np,numba,warm,server,channel,ns,send,recv
NORMAL=cpu.Inpaint.preview
def earlier(self,k,t,period):
    if t%period==0:
        return int(np.count_nonzero(self.images[k]>127))
    return None
def build(obj):
    p=cpu.Planner(obj)
    # Specialize only one row, same read and write key, one modular observation.
    if not all(i==0 for i,m in p.ops) or not {'r','w'}<=set(''.join(m for i,m in p.ops)):raise ValueError('row')
    expr=p.guard
    if not (isinstance(expr,ast.BinOp) and isinstance(expr.op,ast.Mod) and ast.unparse(expr.right)=='period' and ast.unparse(p.index)=='k'):raise ValueError('unsupported observer')
    if ast.unparse(expr.left)=='t':return 0
    if ast.unparse(expr.left)=='t + 1':return 1
    raise ValueError('phase')
def bind(cache,o):
    a=o.images
    if type(o)!=cpu.Inpaint or set(vars(o))!={'images'} or type(a)!=np.ndarray or not a.flags.writeable:raise ValueError('layout')
    k=(signature(type(o).update),signature(type(o).preview),signature(cpu.solve),id(cpu.native),id(np.count_nonzero),layout(a))
    return cache.get(k,lambda:build(o))
def trial(s,a,keys,n,per,arm,phase,cache,expected):
    obj=cpu.Inpaint(a.copy())
    old=cache.misses
    st=ns();p=None
    if arm=='Prior':p=cpu.Planner(obj)
    if arm=='Reuse':phase=bind(cache,obj)
    seen=set();pending=set();up=down=service=0;answers=[]
    setup=ns()-st
    plan=setup
    if not per>0:raise ValueError
    for t,k in enumerate(keys):
        if arm=='Local':v=obj.update(k,n,'native')
        else:
            ts=ns()
            if p:
                rd,wr,watch=p.choose(k,t,per,n,'native')
                need=sorted(rd-seen);seen.update(need);pending.update(wr)
                due=sorted(pending if t==15 else pending&watch)
                pending.difference_update(due)
            else:
                if type(k)!=int or not 0<=k<len(obj.images):raise ValueError
                if not t and arm=='Full':need=list(range(len(obj.images)));seen.update(need)
                elif k in seen:need=[]
                else:seen.add(k);need=[k]
                pending.add(k)
                if t==15:due=sorted(pending);pending.clear()
                elif (t+phase)%per==0:due=[k];pending.remove(k)
                else:due=[]
            plan+=ns()-ts
            up+=send(s,(t==0,[(j,obj.images[j].tobytes()) for j in need],k,n,due))
            (v,changes,c),u=recv(s);down+=u;service+=c
            for j,b in changes:obj.images[j]=np.frombuffer(b,'f4')
        answers.append((v,obj.preview(k,t,per)))
    elapsed=ns()-st
    result=(answers,hashlib.sha256(obj.images).hexdigest())
    if expected is None:return result
    assert not pending and result==expected
    return elapsed,up,down,setup,plan,service,cache.misses-old,result[1]
def run(path,part,total):
    a=np.load(path,allow_pickle=False)['x_train']
    assert hashlib.sha256(a.tobytes()).hexdigest()=='741c988805d008ac6e4c904b69001ba184c24b2c540a4ef403f4c71b676cf757'
    with channel(server,cores=(2+part*4,4+part*4)) as s,(D/('raster%d.csv'%part)).open('w',newline='') as fp:
        warm()
        w=csv.writer(fp);w.writerow('seed rows pattern period sweeps cycle position arm ns up down setup plan service built digest'.split())
        for seed in range(8200,8221):
            a0=a[np.random.default_rng(seed).permutation(len(a))[:1024]].astype('f4')
            a0[:,6:22,6:22]=0;a0=a0.reshape(16,-1)
            ids=np.random.default_rng(seed+710).permutation(16).tolist()
            grid=list(itertools.product([2,4,8,12,16],['grouped','shuffle'],[1,4,16],[4,48]))
            random.Random(seed).shuffle(grid)
            for j,(cnt,pat,per,n) in enumerate(grid):
                if seed>8200 and j%total!=part:continue
                if seed==8200 and j>=1:break
                keys=sorted([ids[i%cnt] for i in range(16)],key=ids.index)
                if pat=='shuffle':random.Random(seed*100+cnt).shuffle(keys)
                cache=Binding()
                for cycle in range(5):
                    phase=int(cycle!=4);cpu.Inpaint.preview=NORMAL if phase else earlier
                    base=trial(s,a0,keys,n,per,'Local',phase,cache,None)
                    arms=['Local','Reuse','Prior','Hand','Full']
                    random.Random(str((seed,j,cycle))).shuffle(arms)
                    for i,arm in enumerate(arms):
                        met=trial(s,a0,keys,n,per,arm,phase,cache,base)
                        if arm=='Reuse':assert met[-2]==int(cycle in [0,4])
                        if seed>8200:w.writerow([seed,cnt,pat,per,n,cycle,i,arm,*met])
                fp.flush()
            print(part,seed,flush=True)
if __name__=='__main__':
    assert __debug__
    if len(sys.argv)==2:
        import subprocess
        jobs=[subprocess.Popen([sys.executable,'-B',__file__,sys.argv[1],str(i),'4']) for i in range(4)]
        assert [x.wait() for x in jobs]==[0]*4
    else:run(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
