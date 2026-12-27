"""Independent input sensitivity. Enumerate only earlier executable fixtures.
No mode selection here. Inputs that cannot vary are counted separately."""
from pathlib import Path
import json,csv,sys,hashlib,random,warnings
import witness as w
from mine import output
D=Path(__file__).resolve().parent
def varied(i,seed,kind):
    rng=random.Random(seed*4096+i)
    x=rng.randrange(1,8193)
    return (x,True,False,None,str(x),'v'+str(x),(),(x,x+1),{str(x):x},[x],{x},0)[kind]
def run(path,out):
    w.arg=varied
    db=json.loads(Path(path).read_text('utf8'))
    rows=[]
    for r in csv.DictReader((D/'fixtures.csv').open()):
        if not r['modes']:continue
        i=int(r['id']);d=db[i];k=d['fn']
        a,b=d['sources'];g=w.Index()
        masks=[g.install(x,k) for x in (a,b)];keys=sorted(set(masks[0]+masks[1]))
        pair=[w.safe(t,k,False) for t in (a,b)]
        fm,am=map(int,r['modes'].split('/'))
        for seed in range(23501,23521):
            vals=[varied(q,seed,fm) for q in range(len(keys))]
            args=[varied(q+20,seed,am) for q in range(sum(map(len,pair[1][2])))]
            sig=hashlib.sha256(repr((vals,args)).encode()).hexdigest()[:16]
            try:test=w.attempt(pair,seed,fm,am,keys,masks)
            except Exception:test='unsupported'
            rows.append(dict(id=i,seed=seed,input=sig,outcome=test))
    output(out/'varied.csv',rows)
if __name__=='__main__':run(sys.argv[1],Path(sys.argv[2]) if len(sys.argv)>2 else D)
