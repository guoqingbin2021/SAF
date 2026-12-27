"""Diagnostic ablation. Start each candidate with a fresh supplied fixture."""
import recipe as r
from recipe import D,pack,random,csv,pickle
from panel import panel
from extend import panel as held
from collections import Counter
def check(builder,keys,op,rule,ident):
    ok=0;bad='';attempt=0;fit=0
    try:
        if len(keys)<32:raise ValueError('length')
        o=builder()
        r.admissible(o,op,keys)
        base=r.snapshot(o)
        q=[keys[i] for i in [0,2,-1,5,1,2,6]]+['No_such_kEy_999__',keys[1].swapcase()]
        ref=[r.observe(o,op,k) for k in q]
        r.need(base==r.snapshot(o))
        attempt=1
        f=r.index(o,op,rule,keys)
        def go(q,ref):
            v=r.restore(type(o),rule,pickle.loads(pack(f(q))),len(keys));t=r.snapshot(v)
            r.need([r.observe(v,op,k) for k in q]==ref)
            r.need(t==r.snapshot(v) and base==r.snapshot(o))
        go(q,ref)
        fit=1
        n=len(pack(f(keys)))
        for seed in range(6801,6821):
            z=random.Random(str((ident,seed))).sample(keys,32)
            r.need(len(pack(f(z)))<n)
            z+=[z[0].swapcase(),z[1]+'missing',z[-1]]+z[:4]
            go(z,[r.observe(o,op,k) for k in z])
            ok+=1
    except Exception as e:bad=type(e).__name__
    return attempt,fit,ok,bad
def main():
    prior=list(csv.DictReader((D/'fixed_slots.csv').open()))
    with (D/'ablate.csv').open('w',newline='') as h:
        w=csv.writer(h);w.writerow('dataset package cls op rule prior attempt fit checked failure'.split())
        for name,source in [('fixed',panel),('held',held)]:
            for pkg,cls,mk,keys in source():
                for op in ['__contains__','__getitem__']:
                    hist=Counter(v['rule'] for v in prior if v['package']!=pkg and v['op']==op and v['correct']=='20')
                    hint=hist.most_common()[0][0]
                    for rule in ['field','elements']+[a+'-'+b for a in ('empty','copy','size') for b in ('exact','lower')]:
                        w.writerow([name,pkg,cls,op,rule,hint,*check(mk,keys,op,rule,(name,pkg,cls,op))])
                h.flush();print(name,pkg,cls,flush=True)
if __name__=='__main__':main()

