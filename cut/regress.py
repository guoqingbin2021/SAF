"""Compare all four independent public entry points on the same installed sources."""
from pathlib import Path
import ast,linecache,sys,textwrap,copy,csv,random,types,inspect
D=Path(__file__).resolve().parent;E=D.parent
for p in ['traceplan','proof','proof/route']:sys.path.insert(0,str(E/p))
sys.path.insert(0,str(D))
import core,binding,effects
sys.path.insert(0,str(E/'proof'))
import third,link_proof,reuse_proof,effects_proof,third_proof
import types
link=binding
reuse=types.SimpleNamespace(summarize=core.summarize)
third.link=binding
from core import Index
def build(i,src):
    filename='<fixture'+str(i)+'>'
    src='class X:\n'+textwrap.indent(src,'    ')
    linecache.cache[filename]=(len(src),None,src.splitlines(True),filename)
    d={'__name__':'fixture'};exec(compile(src,filename,'exec'),d)
    return d['X']
def variants():
    pre='def write(self,obj,value):\n    if obj is not None: obj.flag=value\ndef forward(self,alias,v):\n    self.write(alias,v)\n'
    for i,(label,body) in enumerate([
        ('side','temp=self if value else None\nself.write(temp,value)'),
        ('direct','temp=self\ntemp.flag=value'),
        ('typed','temp:object=self\ntemp.flag=value'),
        ('chain','a=self\nb=a if value else None\nself.forward(b,value)'),
        ('branch','if value:\n    a=self\nelse:\n    a=None\nself.write(a,value)'),
        ('inline','self.forward(self if value else None,value)'),
        ('keyword','t=self if value else None\nself.write(obj=t,value=value)'),
        ('late','a=None\nb=self\na=b\nself.write(a,value)'),
        ('container','box=[self]\nself.write(box[0],value)'),
        ('mapping','box={"x":self}\nbox["x"].flag=value'),
        ('escape','setattr(self,"flag",value)'),
        ('tuple','u,v=(self,None)\nu.flag=value'),
        ('lambda','a=(lambda: self)()\na.flag=value'),
        ('loop','for a in [self]:\n    a.flag=value'),
        ('method','f=self.write\nf(self,value)'),
        ('unreachable','if value<0:\n    self.flag=value'),
        ('read','self.keep=self.flag'),
        ('boolean','a=value and self\nif value: a.flag=value'),
    ]):
        src=pre+'def update(self,value):\n    self.keep=value\n'+textwrap.indent(body,'    ')+'\n'
        c=build(i,src)
        yield c,label,{n:textwrap.dedent(inspect.getsource(getattr(c,n))) for n in ['update','write','forward']}
def get(c,src,mod,j):
    if j==0:
        try:return mod.infer(src,{})[0]
        except mod.Decline:return None
    if j==3:return mod.analyze(c,'update')['mask']
    f,_,b,_=mod.summarize(c,'update');return None if b else f
def execute(c,raw,mask,v):
    o=c();o.__dict__.update({k:n for k,n in raw.items() if mask is None or k in mask})
    r=o.update(v);a=raw.copy()
    a.update({k:n for k,n in vars(o).items() if mask is None or k in mask})
    return (r,a['flag'],list(a.items()))
def main(file):
    with file.open('w',newline='') as f:
        w=csv.writer(f);w.writerow('label seed path kept wide exact historical_fail ok'.split())
        for c,label,src in variants():
            sets=[get(c,src,m,j) for j,m in enumerate((effects,link,reuse,third))]
            before=[get(c,src,m,j) for j,m in enumerate((effects_proof,link_proof,reuse_proof,third_proof))]
            assert all(a==sets[0] for a in sets),(label,sets)
            for seed in range(19001,19021):
                x=random.Random(seed).randrange(1,1000000)
                for j,(a,b) in enumerate(zip(sets,before)):
                    raw=dict(keep=1,flag=-x,pad=seed)
                    for v in [x,0]:
                        truth=execute(c,raw,None,v)
                        assert execute(c,raw,a,v)==truth,(label,a)
                    try:bad=execute(c,raw,b,x)!=execute(c,raw,None,x)
                    except Exception:bad=True
                    if label=='side':assert bad
                    w.writerow([label,seed,j,len(raw if a is None else a),int(a is None),int(a==(['keep'] if label=='unreachable' else ['flag','keep'])),int(bad),1])
    g=Index()
    p={'run':'def run(self): return self.n()+self.z()','n':'def n(self): return self.a','z':'def z(self): return self.b'}
    assert g.install(p,'run')==['a','b']
    assert g.install(dict(p,n='def n(self): return self.c'),'run')==['b','c'] and (g.hits,g.visits)==(1,2)
    assert g.install(dict(p,n='def n(self): return vars(self)'),'run') is None
    assert g.install(p,'run')==['a','b']
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else D/'regression.csv')



