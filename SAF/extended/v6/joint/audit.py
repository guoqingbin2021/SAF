"""Independent, untimed call tracing. No monkeypatches on the library or its inputs."""
from bench import init, activate, OPS, F
from application import *
import csv
from threadpoolctl import threadpool_limits

def read_all(o,prediction,target,g):
    return o.seen[g],o.errors[g]

def read_unknown(o,prediction,target,g):
    if prediction!=target:
        return o.errors[g-1],o.seen[g]

def read_side_effect(o,prediction,target,g):
    if prediction!=target:
        o.seen[g]+=1
        return o.errors[g],o.seen[g]

def reverse(o,prediction,target,g):
    if prediction==target:
        return o.seen[g],o.errors[g]

def reset_unknown(o,prior):
    o.errors[prior]+=1

def reset_alias(o,prior):
    other=o.seen
    other[prior]=0

def check_guards():
    for f in (read_all,read_unknown,read_side_effect,reset_unknown,reset_alias):
        try:(resets if f.__name__.startswith('reset') else callback)(f,F)
        except ValueError:pass
        else:raise ValueError(f)
    assert callback(reverse,F)==('Eq',(0,1),(('seen',2),('errors',2)))

METHODS=[inspect.unwrap(getattr(NearestNeighbors,n)).__code__ for n in ('fit','kneighbors')]
def count(f,*args):
    n=[0,0]
    def trace(frame,event,other):
        if event=='call':
            if frame.f_code is METHODS[0]:n[0]+=1
            if frame.f_code is METHODS[1]:n[1]+=1
    sys.setprofile(trace)
    try:result=f(*args)
    finally:sys.setprofile(None)
    return result,n

def audit():
    t.pin(12)
    check_guards()
    with threadpool_limits(limits=1),(HERE/'trace.csv').open('w',newline='') as stream:
        w=csv.writer(stream);w.writerow('seed,i,source,old_fit,old_search,lower_fit,lower_search,body_fit,body_search,first_pid,last_pid,expected_reads,expected_writes,expected_obs,prediction'.split(','))
        for seed in range(5):
            obj,events=session(seed)
            layout,_,lower,rule,killed=init(obj,'Joint')
            orig=t.DirectGuard(Triage.query,t.Analyzer(Triage.query))
            assert killed==F
            for i,e in enumerate(events):
                pixels,target,g,start,stop=args=activate(obj,e)
                a,b=layout.bases['templates']+start//64,layout.bases['templates']+(stop-1)//64
                pages=set(range(a,b+1))|{layout.bases[f] for f in ('labels',*F)}
                writes=set((f,g) for f in F)
                exact,n0=count(t.ordered_plan,obj,orig,args,layout)
                new,n1=count(lower,obj,args,layout)
                y,n2=count(obj.query,*args)
                for selected,touches in (exact,new):
                    assert set(selected)==pages and set(touches)==writes
                assert n0==[1,1] and n1==[0,0] and n2==[1,1],(n0,n1,n2)
                kind,sides,slots=rule
                vals=(y,target,g)
                expected=obj.notify(*vals)
                observed=(tuple(getattr(obj,f)[vals[k]] for f,k in slots)
                          if OPS[kind](vals[sides[0]],vals[sides[1]]) else None)
                assert observed==expected
                w.writerow([seed,i,e[0],*n0,*n1,*n2,a,b,len(pages),len(writes),int(expected is not None),y])
    print('Checked 480 access traces and six callback probes')
if __name__=='__main__':audit()

