"""Static and generated tests are disjoint from the native-pair census."""
from core import *
from pathlib import Path
import csv,sys,json,random,math,operator,pickle,copy
from time import perf_counter_ns as ns
D=Path(__file__).resolve().parent
def output(p,rows):
    with p.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def masks(x):
    return '*' if x is None else ' '.join(x)
def profile(db,out):
    rows=[]
    for i,d in enumerate(db):
        a,b=d['sources'];k=d['fn'];g=Index()
        e=g.install(a,k);u=g.install(b,k);h=Index();v=h.install(b,k)
        assert v==u
        def tags(src):
            items=[y for f in src.values() for y in ast.walk(ast.parse(f))]
            return [[ast.unparse(y.slice) for y in items if isinstance(y,ast.Subscript)],[ast.unparse(y.func) for y in items if isinstance(y,ast.Call)]]
        aa,bb=(tags(a),tags(b)) if e!=u else (([],[]),([],[]))
        rows.append(dict(id=i,project=d['project'],revision=d['rev'],fn=k,unchanged=int(a[k]==b[k]),old=masks(e),new=masks(u),different=int(e!=u),partial=int(e!=u and None not in (e,u)),subscript=int(aa[0]!=bb[0]),calls=int(aa[1]!=bb[1]),parsed=g.parses,total=h.parses,visited=g.visits,full=h.visits,hits=g.hits))
    output(out/'mined.csv',rows)
    return rows
def natural(e,out):
    rows=[]
    for name in ('third','holdout'):
        index=json.load((e/'proof'/name/'plans.json').open())
        for r in csv.DictReader((e/'proof/summary/paired.csv').open()):
            if r['panel']!=name or r['eligible']!='1':continue
            u,v=[a[r['method']]['mask'] for a in index[r['project']]]
            rows.append(dict(**r,orig=masks(u),current=masks(v),different=int(u!=v),partial=int(u!=v and None not in (u,v))))
    output(out/'natural.csv',rows)
if __name__=='__main__':
    data=json.load(open(sys.argv[1],encoding='utf8'));out=Path(sys.argv[2]) if len(sys.argv)>2 else D
    profile(data,out)

