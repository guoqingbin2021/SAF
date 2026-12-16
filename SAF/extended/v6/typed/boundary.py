"""Positive mixed-representative tests, after-merge cases and admission denials."""
from codec import *
import json

def exercise(H,p,check_plan,before,replay,Local):
    pos=[]
    for name,xs in [
        ('int first',[1,1.0,np.int32(1),np.float64(1)]),
        ('NumPy double first',[np.float64(1),np.int32(1),1,1.0]),
        ('negative zero first',[np.float64(-0.),np.int32(0),0.0,-0.,0]),
        ('positive zero first',[np.float64(0.),-0.,0,np.float64(-0.)]),
        ('tuple',[(np.int32(1),np.float64(-0.)),(1.,0),(1,0.)]),
        ('string and null',[None,'None','',('Å',None),('A\u030a',None),None]),
        ('finite edges',[np.int32(-2147483648),np.int32(2147483647),LIM,np.float64(LIM),-LIM,-float(LIM),np.float64(0.5),0.5]),
        ('after merge',['a','b',None,'a',np.int32(11)])
        ]:
        o=p.cls()
        for j,x in enumerate(xs):
            if name=='after merge' and j==2:
                assert o.merge('a','b')
                o['b']
            pre=before(o,x)
            ret=p.fn(o,x)
            r,b=replay(o,x,pre,ret)
            r.update(name=name,reset=pre[0].hex(),order=[key(k).hex() for k in o._indices])
            pos.append(r)
    denied=[]
    class User(int):
        def __eq__(self,other):raise AssertionError('equality hook')
        def __hash__(self):raise AssertionError('hash hook')
    class Sub(p.cls):pass
    class Holder(dict):pass
    def decline(name,o,x):
        try:check_plan(o,x)
        except Local:denied.append(name);return
        raise AssertionError(name)
    for n,x in [('nan',float('nan')),('numpy nan',np.float64('nan')),('infinity',np.float64('inf')),
                ('negative infinity',-float('inf')),('integer beyond bound',LIM+1),('double beyond bound',np.float64(-LIM-1)),
                ('user subclass',User(1)),('bool',True),('numpy int64',np.int64(1)),('numpy float32',np.float32(1)),
                ('nested tuple',((1,2),3)),('long tuple',(1,2,3)),('mutable list',[1,2]),('text limit','x'*1025),
                ('surrogate','\ud800'),('bad pair',(None,np.float64('nan')))]:
        decline(n,p.cls(),x)
    o=p.cls([1]);o._nbrs=o._parents;decline('shared maps',o,1)
    o=p.cls([1]);o._nbrs=Holder(o._nbrs);decline('mapping subclass',o,1)
    o=p.cls([1]);o._parents.clear();decline('missing value',o,1)
    o=p.cls([1]);o._parents[1]=2;decline('foreign parent',o,1)
    o=p.cls([1]);o._indices={1.0:0};decline('different representative',o,1)
    o=p.cls([1,2]);o._sizes={2:1,1:1};decline('different order',o,1)
    decline('receiver subclass',Sub(),1)
    decline('unsupported prior key',p.cls([np.int64(3)]),4)
    decline('row limit',p.cls(range(MAX)),4)
    result=dict(cases=pos,denials=denied,source=digest((H/'boundary.py').read_bytes()))
    (H/'boundary.json').write_text(json.dumps(result,separators=(',',':'))+'\n',encoding='utf8')
    print('Boundary checks',len(pos),len(denied))
