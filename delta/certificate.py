"""Translation validation on a small integer kernel language. Trusted boundary:
the two-statement AST grammar, the fixed NumPy layouts and the concrete interpreter
of the validated instructions. Unknown or unsupported cases are refusals."""
from pathlib import Path
import sys,ast,inspect,linecache,hashlib,math,copy,itertools,random,csv,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'SAF/extended/v3/live'))
import boundary as b,numpy as np
m=b.m
from time import perf_counter_ns as ns
def fixture(seed,j):
    i=(seed-4101)*50+j
    a=690+i%77;t=1026+i%163;cols=1+(i*5)%11
    seq=list(['r','k'] if j%2==0 else ['r','u','k'])
    random.Random(seed*800+j).shuffle(seq)
    s='r' if j%2==0 else 'r:u'
    src=f'def trial_{i}(self,{",".join(seq)}):\n    self.tally[k] += {i+1}\n    return self.samples[{s}]\n'
    path=f'<candidate_{i}>'
    linecache.cache[path]=(len(src),None,src.splitlines(True),path)
    g={}
    # Only fixed templates created above. No third-party input is evaluated.
    exec(compile(src,path,'exec'),g)
    fn=g['trial_'+str(i)]
    o=b.Fixture()
    o.samples=np.arange(a*cols,dtype='i8').reshape((a,cols))
    o.tally=np.arange(t,dtype='i8')
    return fn,o,seq,m.Layout(m.schema(o))
def generate(fn,o,lay):
    guard=b.guard_for(fn)
    return m.PageSelector(o,guard,lay)
def require(q):
    if not q:raise ValueError('unsupported')
def recognize(fn):
    # Independent of the recorder. Check the source grammar and argument permutation.
    tree=ast.parse(inspect.getsource(fn))
    require(len(tree.body)==1)
    fun=tree.body[0]
    require(isinstance(fun,ast.FunctionDef) and not fun.decorator_list)
    a=fun.args
    require(not (a.kwonlyargs or a.posonlyargs or a.vararg or a.kwarg or a.defaults))
    names=[n.arg for n in a.args];require(names[0]=='self')
    names=names[1:];require(len(fun.body)==2)
    inc,ret=fun.body
    require(isinstance(inc,ast.AugAssign) and isinstance(inc.op,ast.Add) and isinstance(inc.value,ast.Constant) and type(inc.value.value)==int and 0<inc.value.value<=1000)
    require(ast.unparse(inc.target)=='self.tally[k]' and isinstance(ret,ast.Return))
    a=ast.unparse(ret.value)
    require(a in ('self.samples[r]','self.samples[r:u]'))
    upper=':' in a
    require(sorted(names)==(['k','r','u'] if upper else ['k','r']))
    return names,upper
def prove(fn,o,layout,plan):
    import z3 as z
    try:
        names,interval=recognize(fn)
        require(type(o.samples)==type(o.tally)==np.ndarray and o.samples.ndim==2 and o.tally.ndim==1)
        require(o.tally.dtype==o.samples.dtype==np.dtype('int64') and o.samples.flags.c_contiguous and o.tally.flags.c_contiguous and not np.shares_memory(o.samples,o.tally))
        N=len(o.samples);T=len(o.tally);W=o.samples.shape[1]*8
        require(N*W>4096 and T*8>4096 and not plan.elided and not plan.small)
        require(layout.bases['samples']==0 and layout.bases['tally']==math.ceil(N*W/4096))
        require(plan.shape==layout.shape and len(plan.ops)<=4)
        args=[z.Int(n) for n in names];l=args[names.index('r')];k=args[names.index('k')]
        cons=[k>=-T,k<T,l>=-N,l<N]
        def norm(x,n):return z.If(x<0,x+n,x)
        if interval:
            h=args[names.index('u')]
            cons.extend([l>=0,h>l,h<=N])
        # A byte witness covers any element, including a row split across pages.
        byte=z.Int('byte');p=byte/4096
        lo=l if interval else norm(l,N);hi=h if interval else lo+1
        cell=norm(k,T);base=(N*W+4095)//4096
        need=z.Or(z.And(byte>=lo*W,byte<hi*W),z.And(byte>=base*4096+cell*8,byte<base*4096+cell*8+8))
        sent=[]
        for op,offset,u,v,width,n in plan.ops:
            require(op in ('rows','range') and type(u)==int and 0<=u<len(args) and n>0 and width>0)
            if op=='range':
                require(type(v)==int and 0<=v<len(args) and interval and names[u]=='r' and names[v]=='u' and n==N)
                x,y=args[u],args[v]
            else:
                require(names[u]=='k' and n==T or not interval and names[u]=='r' and n==N)
                x=norm(args[u],n);y=x+1
            sent.append(z.And(p>=offset+(x*width)/4096,p<=offset+(y*width-1)/4096))
        rights=[]
        for field,idx,size in plan.writes:
            require(field=='tally' and size==T and type(idx)==int and 0<=idx<len(names))
            rights.append(z.And(args[idx]>=-T,args[idx]<T,norm(args[idx],T)==cell))
        wrong=z.Or(z.And(need,z.Not(z.Or(*sent))),z.Not(z.And(*rights)),z.BoolVal(len(rights)!=1))
        solver=z.Solver();solver.set(timeout=1500)
        solver.add(*cons,wrong)
        a=solver.check()
        if a==z.unsat:return 'proved',''
        if a==z.unknown:return 'unknown',''
        model=solver.model()
        return 'counterexample','|'.join(str(model.eval(x,model_completion=True)) for x in args+[byte])
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):return 'refused',''
def admissible(names,o,a):
    if len(a)!=len(names) or any(type(x)!=int for x in a):return False
    q=dict(zip(names,a));n=len(o.samples)
    return -len(o.tally)<=q['k']<len(o.tally) and (0<=q['r']<q['u']<=n if 'u' in q else -n<=q['r']<n)
def perturb(p,kind):
    q=copy.copy(p);q.ops=list(p.ops);q.writes=list(p.writes)
    if kind=='read':q.ops=[op for op in q.ops if op[1]!=0]
    if kind=='owner':q.writes=[]
    if kind=='offset':q.ops=[(op[0],op[1]+1,*op[2:]) if op[1]==0 else op for op in q.ops]
    if kind=='arg':
        f,k,n=q.writes[0];q.writes=[(f,(k+1)%(3 if any(r[0]=='range' for r in p.ops) else 2),n)]
    if kind=='duplicate':q.ops.append(q.ops[0])
    if kind=='foreign':q.writes=[('other',0,len(q.writes))]
    return q
def trials(fn,o,names,lay,p,seed,j):
    rng=random.Random(seed*777+j)
    keys=rng.sample(range(-len(o.tally),len(o.tally)),100)
    cnt=flushed=observations=fallback=0
    # Ten fresh traces of ten events each, one valid but out-of-contract call.
    for episode in range(10):
        ref=copy.deepcopy(o);client=copy.deepcopy(o);worker=copy.deepcopy(o)
        worker.samples.fill(-1);worker.tally.fill(-1)
        pending=set()
        for step in range(10):
            h=rng.randint(1,len(o.samples))
            l=rng.randrange(h) if 'u' in names else rng.randrange(-len(o.samples),len(o.samples))
            k=keys[cnt]
            if step==3 and pending:
                kill=min(pending)
                client.tally[kill]=ref.tally[kill]=17;pending.discard(kill)
            d=dict(r=l,u=h,k=k)
            args=tuple(d[a] for a in names)
            if step==6:args=tuple(np.int64(v) if n=='k' else v for n,v in zip(names,args))
            truth=fn(ref,*args)
            if not admissible(names,o,args):
                for z in pending:client.tally[z]=worker.tally[z]
                pending.clear();value=fn(client,*args);fallback+=1
            else:
                pages,writes=p(client,args,lay)
                assert writes==[('tally',k%len(o.tally))]
                # Copy only the selected 4096-byte pages into a poisoned mirror.
                old={z:worker.tally[z] for z in pending}
                worker.samples.fill(-1);worker.tally.fill(-1)
                for f in ('samples','tally'):
                    x=getattr(client,f).reshape(-1);y=getattr(worker,f).reshape(-1)
                    for pg in pages:
                        a=(pg-lay.bases[f])*512
                        if 0<=a<len(x):y[a:a+512]=x[a:a+512]
                for z,v in old.items():worker.tally[z]=v
                value=fn(worker,*args);pending.add(k%len(o.tally))
            assert np.array_equal(truth,value)
            if step in (2,5,9):
                due=pending.copy() if step==9 else pending&{k%len(o.tally)}
                for z in due:client.tally[z]=worker.tally[z]
                flushed+=len(due);pending-=due
                assert client.tally[k]==ref.tally[k];observations+=1
            current=client.tally.copy()
            for z in pending:current[z]=worker.tally[z]
            assert np.array_equal(current,ref.tally)
            cnt+=1
        assert not pending and np.array_equal(client.tally,ref.tally)
    return cnt,observations,fallback,flushed
def batch(seed):
    rows=[];tests=[]
    for j in range(50):
        fn,o,names,lay=fixture(seed,j)
        p=generate(fn,o,lay)
        for variant in ('clean','read','owner','offset','arg','duplicate','foreign'):
            test=p if variant=='clean' else perturb(p,variant)
            t=ns();verdict,witness=prove(fn,o,lay,test);duration=ns()-t
            rows.append([seed,j,fn.__name__,variant,verdict,witness,duration])
            if variant=='clean':accepted=verdict=='proved'
        if accepted:tests.append([seed,j,fn.__name__,*trials(fn,o,names,lay,p,seed,j)])
    return rows,tests
def cost(seed):
    import z3
    r=[];tasks=[fixture(seed,j) for j in range(0,10)]
    for rep in range(3):
        order=['Checked','Unchecked'];random.Random(seed*43+rep).shuffle(order)
        for i,arm in enumerate(order):
            start=ns()
            for fn,o,names,l in tasks:
                p=generate(fn,o,l)
                if arm=='Checked':assert prove(fn,o,l,p)[0]=='proved'
            r.append([seed,rep,i,arm,ns()-start])
    return r
def write(name,keys,rows):
    with (D/(name+'.csv')).open('w',newline='') as f:
        w=csv.writer(f);w.writerow(keys.split());w.writerows(rows)
if __name__=='__main__':
    if 'timing' in sys.argv:
        import z3
        cost(4101)
        write('validation_time','seed rep order arm ns',[row for i in range(4101,4121) for row in cost(i)])
    else:
        import concurrent.futures as cf
        with cf.ProcessPoolExecutor(6) as pool:r=list(pool.map(batch,range(4101,4121)))
        write('proofs','seed j program mutation result witness ns',[x for a,_ in r for x in a])
        write('traces','seed j program steps observations fallback returned',[x for _,a in r for x in a])


