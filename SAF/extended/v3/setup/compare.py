"""Compare zero-analysis controls against one checked compiled plan per fixed layout."""
from pathlib import Path
import sys,copy,random,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'live'))
import measure as m
import numpy as np
from time import perf_counter_ns as now
from lower import PageSelector
SCAN='HandScan';EXPERT='HandPages';CHECKED='Checked';BASE='Compiled'
ROUTES=[SCAN,EXPERT,CHECKED,BASE]
REUSE={}
old=m.hashes
def hashes():
    return dict(old(),setup_experiment=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
def scan(obj,args,layout):
    h=int(args[2])
    return range(len(layout.keys)),[('errors',h),('seen',h)]
def expert(obj,args,layout):
    base=layout.bases;h=int(args[2])
    if len(args)==5:
        # 64 bytes per image, 64 images per page and one page per small array.
        a,b=args[3:]
        pages=list(range(base['templates']+a//64,base['templates']+(b-1)//64+1))
        pages.extend([base['labels'],base['recent_images'],base['recent_labels']])
    else:
        # Valid nonnegative lag positions, eight bytes each.
        pages=sorted({base['counts']+i//512 for i in args[0].tolist()})
    pages.extend([base['errors'],base['seen']])
    return pages,[('errors',h),('seen',h)]
class Checked:
    def __init__(self,plan):
        self.plan=plan
        self.rows=[(left,n) for op,b,left,_,stride,n in plan.ops if op=='rows']
    def __call__(self,obj,args,layout):
        for pos,n in self.rows:
            a=args[pos]
            if isinstance(a,np.ndarray):
                if a.dtype.kind not in 'iu' or a.ndim!=1:raise ValueError('invalid gather type')
                v=a.tolist()
                if v and (min(v)<-n or max(v)>=n):raise IndexError('invalid gather range')
        return self.plan(obj,args,layout)
def run(conn,ds,seed,length,rep):
    m.send_frame(conn,('session',ds))
    cpu,_=m.receive_frame(conn)
    ref,events=m.make_session(ds,seed,length)
    obs=copy.deepcopy(ref);read={}
    layout=m.Layout(m.schema(ref))
    for f,a in vars(obs).items():setattr(obs,f,m.ReadLog(a,layout.bases[f],read))
    clients={p:copy.deepcopy(ref) for p in ROUTES}
    states={p:{} for p in ROUTES}
    t=now()
    key=(type(ref),tuple(layout.shape.items()))
    created=key not in REUSE
    if created:
        guard=m.DirectGuard(type(ref).query,m.Analyzer(type(ref).query))
        sel=PageSelector(ref,guard,layout)
        t1=now()
        REUSE[key]=(sel,Checked(sel))
    sel,checked=REUSE[key]
    end=now()
    setup=end-t;simple=(t1-t if created else setup)
    if created and ds=='bikeshare':
        x=list(events[0][2])
        for val in (-len(ref.counts)-1,len(ref.counts)):
            a=x[0].copy();a[0]=val
            try:checked(ref,[a,*x[1:]],layout)
            except IndexError:pass
            else:raise AssertionError
    funcs={SCAN:scan,EXPERT:expert,CHECKED:checked,BASE:sel}
    rows=[]
    for i,(source,edits,args) in enumerate(events):
        m.apply_edits(ref,edits);m.apply_edits(obs,edits);read.clear()
        expected=ref.query(*args);digest=m.runtime.digest(ref)
        assert obs.query(*args)==expected
        order=ROUTES[:];random.Random(f'zero/{ds}/{rep}/{i}/{seed}').shuffle(order)
        pairs=[]
        for rank,p in enumerate(order):
            obj=clients[p];m.apply_edits(obj,edits)
            value,metrics=m.invoke(conn,p,obj,args,None,layout,states[p],i,i*len(order)+rank,funcs[p])
            ok=value==expected and m.runtime.digest(obj)==digest
            ids=sorted(metrics['planned_page_ids'])
            assert ok and set(read)<=set(ids)
            if p!=SCAN:pairs.append((ids,sorted(metrics['wire_request_page_ids'])))
            rows.append(dict(protocol=p,call=i,source=source,order=rank,ok=ok,ns=metrics['ns'],prepare_ns=metrics['client_prepare_ns'],up_bytes=metrics['up_bytes'],down_bytes=metrics['down_bytes'],worker_kernel_ns=metrics['worker_kernel_ns'],worker_prepare_ns=metrics['worker_prepare_ns'],selected=len(ids),sent=len(metrics['wire_request_page_ids'])))
        assert pairs[0]==pairs[1]==pairs[2],(ds,i,pairs)
    return dict(dataset=ds,seed=seed,rep=rep,calls=length,worker_cpu=cpu,first_layout=created,
                rows=rows,compiler_ns=simple,checked_setup_ns=setup)
def summary(ss,routes):
    return {ds:{p:dict(mean_ms=np.mean([r['ns'] for s in ss if s['dataset']==ds for r in s['rows'] if r['protocol']==p])/1e6) for p in routes} for ds in m.DATASETS}
if __name__=='__main__':
    m.PROTOCOLS=ROUTES
    m.run_session=run
    m.legacy.summary=summary
    m.hashes=hashes
    m.main()
