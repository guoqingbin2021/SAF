"""Post hoc experiment on revalidation after a binding changes. Closed sessions only."""
from certificate import *
from concurrent.futures import ProcessPoolExecutor
def change(fn,case,names,i):
    src=inspect.getsource(fn)
    if case=='args':src=src.replace(','.join(names),','.join(names[1:]+names[:1]))
    elif case=='effect':src=src.replace('tally[k]', 'tally[0]')
    elif case=='scalar':src=src.replace('+= '+str(i+1),'*= 2')
    elif case=='constant':src=src.replace('+= '+str(i+1),'+= '+str(i%1000+1+(-1 if i==999 else 1)))
    path='<edited_'+str(i)+'_'+case+'>'
    linecache.cache[path]=(len(src),None,src.splitlines(True),path)
    fn2={};exec(compile(src,path,'exec'),fn2)
    return fn2[fn.__name__]
def identity(fn,o,layout):
    return (ast.dump(ast.parse(inspect.getsource(fn))),repr(layout.shape),tuple(sorted(layout.bases.items())),
        tuple((v.shape,v.strides,v.dtype.str) for v in (o.samples,o.tally)))
def tests(seed):
    rows=[]
    for j in range(50):
        i=(seed-4101)*50+j
        fn,o,names,l=fixture(seed,j)
        old=generate(fn,o,l)
        key=identity(fn,o,l)
        for case in ('same','layout','args','constant','effect','scalar'):
            fn2=change(fn,case,names,i)
            obj=copy.deepcopy(o)
            if case=='layout':obj.samples=obj.samples[:-1].copy()
            lay=m.Layout(m.schema(obj))
            hit=identity(fn2,obj,lay)==key
            assert hit==(case=='same')
            status=prove(fn2,obj,lay,old)[0]
            if case in ('effect','scalar'):
                assert status=='refused'
                path='local';plan=None
            else:
                plan=old if hit else generate(fn2,obj,lay)
                assert prove(fn2,obj,lay,plan)[0]=='proved'
                path='hit' if hit else 'rebuild'
            args={'r':17,'k':620,'u':23}
            inp=tuple(args[a] for a in inspect.signature(fn2).parameters if a!='self')
            ref=copy.deepcopy(obj);v=fn2(ref,*inp)
            if plan is None:
                y=fn2(obj,*inp);assert np.array_equal(y,v) and np.array_equal(obj.tally,ref.tally)
            else:
                pages,writes=plan(obj,inp,lay)
                worker=copy.deepcopy(obj);worker.tally.fill(-1);worker.samples.fill(-1)
                for field in ['samples','tally']:
                    x=getattr(obj,field).reshape(-1);out=getattr(worker,field).reshape(-1)
                    for p in pages:
                        a=(p-lay.bases[field])*512
                        if 0<=a<len(x):out[a:a+512]=x[a:a+512]
                y=fn2(worker,*inp)
                for f,k in writes:getattr(obj,f)[k]=getattr(worker,f)[k]
                assert np.array_equal(y,v) and np.array_equal(obj.tally,ref.tally)
            rows.append([seed,j,case,status,path,1])
    return rows
if __name__=='__main__':
    with ProcessPoolExecutor(5) as pool:r=list(pool.map(tests,range(4101,4121)))
    write('rebind','seed j edit old_verdict path passed',[a for b in r for a in b])

