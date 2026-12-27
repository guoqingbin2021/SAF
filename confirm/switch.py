"""In-memory composition harness. The caller declares disjoint components.
A heap insertion reads the scalar index state. Always settle it before transition.
"""
from pathlib import Path
import sys,copy,random,json,hashlib
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent/'SAF/extended'/s) for s in ('v6/effects','v3/live')]
from profiles import BinaryHeap,PROFILES,image,clone,apply,patch
from summary import Local,compile_guarded
from check_indices import fixture,b,m,np
P=PROFILES['BinaryHeap.insert']
def digest(heap):
    return hashlib.sha256(repr(image(P,heap)).encode()).hexdigest()
def invoke(x,args):
    try:return ('ok',np.array(x.gather(*args),copy=True))
    except (IndexError,ValueError,TypeError) as e:return (type(e).__name__,None)
class Serial:
    def __init__(self):
        self.x,self.l,g=fixture(1024,1027)
        self.select=m.PageSelector(self.x,g,self.l)
        self.heap=BinaryHeap()
        self.effect=compile_guarded(P.fn)
        self.worker=copy.deepcopy(self.x)
        self.pages=m.bind(self.x,self.l)
        self.dest=m.bind(self.worker,self.l)
        self.pending=set()
        self.flushed=0
        self.resets=0
        self.barriers=0
    def barrier(self):
        self.barriers+=1
        self.flushed+=len(self.pending)
        for j in self.pending:self.x.tally[j]=self.worker.tally[j]
        self.pending.clear()
        # No valid-cache bit survives this transition. Exact inputs refresh below.
        self.worker.tally.fill(-99)
    def array(self,args):
        try:pages,writes=self.select(self.x,args,self.l)
        except (ValueError,TypeError,IndexError):
            self.barrier()
            return 'local',invoke(self.x,args)
        for page in pages:
            field,offset=self.l.keys[page]
            if field=='samples':self.dest[page][:]=self.pages[page]
            else:
                for j in range(offset*512,min(len(self.x.tally),(offset+1)*512)):
                    if j not in self.pending:self.worker.tally[j]=self.x.tally[j]
        ret=invoke(self.worker,args)
        assert ret[0]=='ok'
        self.pending.update(j for f,j in writes)
        return 'sparse',ret
    def helper(self,key,flag):
        self.barrier()
        args=(key,int(self.x.tally[key]),flag)
        try:records=self.effect.plan(self.heap,args)
        except Local:return 'helper_local',P.fn(self.heap,*args)
        mirror=clone(P,image(P,self.heap))
        ret=P.fn(mirror,*args)
        apply(P,self.heap,patch(P,mirror,sorted({p for p,t in records if 'w' in t})))
        assert image(P,mirror)==image(P,self.heap)
        return 'helper_full',ret
    def overwrite(self,j,value):
        self.resets+=int(j in self.pending)
        self.pending.discard(j)
        self.x.tally[j]=value
    def logical(self):
        v=self.x.tally.copy()
        for j in self.pending:v[j]=self.worker.tally[j]
        return v
def test(seed):
    rng=random.Random(seed)
    a=Serial();ref=copy.deepcopy(a.x);h=BinaryHeap();rows=[]
    for i in range(12):
        j=rng.randrange(1,500)
        cases=[(np.uint64(775),j),(np.array([1023,-1]),j+1),(0,j),
               (True,j),(1,j),(1,True),(-1,j),(np.array(7),j),
               (1,j),(np.array([0,1024]),j),(1,j),None,(np.uint32(3),j),None]
        for t,args in enumerate(cases):
            if t==2:ref.tally[j]=9;a.overwrite(j,9)
            if args is None:
                flag=True if t==11 else 1
                expected=P.fn(h,j,int(ref.tally[j]),flag)
                route,y=a.helper(j,flag)
                assert y==expected and type(y)==type(expected)
                assert route==('helper_full' if t==11 else 'helper_local')
                obs='ok'
            else:
                obs,expected=invoke(ref,args)
                route,(kind,y)=a.array(args)
                assert obs==kind and np.array_equal(expected,y)
                assert route==('local' if t in (3,5,7,9) else 'sparse')
            assert np.array_equal(ref.tally,a.logical()) and image(P,h)==image(P,a.heap)
            rows.append((route,obs,len(a.pending),a.flushed,digest(h)))
    a.barrier()
    assert np.array_equal(a.x.tally,ref.tally) and image(P,h)==image(P,a.heap)
    return dict(events=rows,settled=a.flushed,resets=a.resets,barriers=a.barriers,closed=True)
if __name__=='__main__':
    x={s:test(s) for s in range(2001,2021)}
    (D/'switch.json').write_text(json.dumps(x))
    print(len(x),len(x[2001]['events']),x[2001]['settled'])
