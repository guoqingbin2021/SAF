"""Within-process dependency check over the actual functions and property accessors."""
from pathlib import Path
import sys,os,csv,pickle,random,inspect,subprocess
import live as l
from upstream import compile_plan
from channel import channel
D=l.D
def stamp(o,cb,spec):
    from observation import service_stamp
    cls=type(o);z=[cls,service_stamp(cb)]
    for name in spec['graph']:
        if name=='@':continue
        f=inspect.getattr_static(cls,name)
        if isinstance(f,property):f=f.fget
        if isinstance(f,staticmethod):f=f.__func__
        z.extend((f,id(f.__code__),f.__code__,f.__defaults__,f.__kwdefaults__))
    for f in spec['fields']:
        x=vars(o)[f]
        z.extend((type(x),getattr(x,'default_factory',None)))
    if isinstance(o,l.cachetools.Cache) and o.getsizeof is not cls.getsizeof:raise ValueError('instance override')
    if any(n in vars(o) for n in spec['graph']):raise ValueError('shadowed method')
    return tuple(z)
class Link:
    def __init__(self):self.key=None;self.spec=None
    def __call__(self,o,cb,ic,prior):
        try:return self.bind(o,cb,ic,prior)
        except Exception:
            self.spec=self.key=None
            raise
    def bind(self,o,cb,ic,prior):
        if self.spec is not None:
            current=stamp(o,cb,self.spec)
            if self.key==current:return self.spec,0
            # The approved release is immutable. Only an observer may be rebound in place.
            if self.key[2:]!=current[2:]:raise ValueError("changed release")
        self.spec=None;self.key=None
        rule,n=compile_plan(o,cb,ic,prior)
        self.key=stamp(o,cb,rule);self.spec=rule
        return rule,n
def run(name):
    assert __debug__
    data=l.corpus();history=l.prior(name)
    obj,_=l.trace(data,name,9101)
    blob=pickle.dumps(obj,5)
    assert len(data)>3720
    cpus=(24,26) if name=='Cache' else (28,30)
    with channel(l.serve,cores=cpus) as s,(D/f'bound{l.stage}_{name}.csv').open('w',newline='') as fp:
        w=csv.writer(fp)
        w.writerow('stage app seed rep cycle position arm ns up down setup plan service rebuilt conflicts carried flushes returns observed final'.split())
        for seed in [9421]+list(range(9401,9421)):
            for rep in range(1 if seed==9421 else 3):
                link=Link()
                for j in range(4):
                    start=2000+64*(seed-9401)+16*j
                    work=data[start:start+16]
                    if name=='Cache':work=[next(iter(x.items())) for x,_ in work]
                    base,_=l.session(s,name,pickle.loads(blob),work,'Local',None)
                    arms=['Reuse','Fresh','Hand','Closure']
                    random.Random(str((name,l.stage,seed,rep,j))).shuffle(arms)
                    for idx,arm in enumerate(arms):
                        # Only the selected callback differs. session() times the callback.
                        if arm=='Closure':l.compile_plan=lambda *a:(l.manual(name),0)
                        elif arm=='Reuse':l.compile_plan=link
                        else:l.compile_plan=compile_plan
                        result,met=l.session(s,name,pickle.loads(blob),work,arm,history)
                        ok=l.compare(result,base)
                        assert all(ok),(seed,rep,j,arm,ok)
                        if arm=='Reuse':assert bool(met[6])==(j==0)
                        if seed!=9421:w.writerow([l.stage,name,seed,rep,j,idx,arm,*met,*ok])
            print(name,l.stage,seed,flush=True);fp.flush()
if __name__=='__main__':
    if len(sys.argv)>1:run(sys.argv[1])
    else:
        for k in range(2):
            e=dict(os.environ,SAF_STAGE=str(k),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
            jobs=[subprocess.Popen([sys.executable,'-B',__file__,app],env=e) for app in ['MultinomialNB','Cache']]
            assert [j.wait() for j in jobs]==[0,0]
