"""Exploratory matched-control sensitivity, specified after launch but before reading contrasts."""
from math import comb
from pathlib import Path
import statistics,sys
from compare import analyze,output

def tail(k,n):
    return sum(comb(n,i) for i in range(k,n+1))/(2**n)

def check(root):
    _,data,_=analyze(root)
    out=[]
    for g,a,b in [('repeat','Auto','Same'),('mixed','Switch','ManualSwitch'),('images','SAF','Hand')]:
        for site in ['near','far']:
            def take(arm):
                return {r['seed']:r['ns'] for r in data if r['site']==site and r['regime']==g and r['arm']==arm}
            x=take(a);y=take(b)
            assert x.keys()==y.keys() and len(x)==20
            z=[(x[j],y[j]) for j in sorted(x)]
            # Boundary ties count against each strict alternative.
            left=sum(100*s>95*t for s,t in z)
            right=sum(100*s<105*t for s,t in z)
            out.append(dict(site=site,regime=g,candidate=a,manual=b,
               median_ratio=statistics.median(s/t for s,t in z),
               over_lower=left,under_upper=right,both=sum(95*t<100*s<105*t for s,t in z),
               lower_p=tail(left,20),upper_p=tail(right,20),iut_p=max(tail(left,20),tail(right,20))))
    last=0
    for j,r in enumerate(sorted(out,key=lambda a:a['iut_p'])):
        last=min(1.,max(last,(6-j)*r['iut_p']))
        r['holm']=last
    return out

if __name__=='__main__':
    assert __debug__ and tail(20,20)==2**-20
    root=Path(sys.argv[1])
    results=check(root)
    output(root,'margin',results)
    for r in results:print(r['site'],r['regime'],r['median_ratio'],r['both'],r['holm'])

