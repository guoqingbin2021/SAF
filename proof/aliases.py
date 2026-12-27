"""Regressions, independent reference and post-call observations."""
import copy,csv,random,sys,types,pickle
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'traceplan'))
import effects_proof as a,effects_trace as old,native
from effects import e
def store(obj,v):obj.flag=v
def share(obj):obj.b=obj.a
def forward(z,v):
    q=z
    q.flag=v
def item(table,k,v):
    alias=table
    alias[k]=v
def hide(z,v):setattr(z,'flag',v)
def main(out):
    with open(out,'w',newline='') as f:
        w=csv.writer(f);w.writerow('seed group trial pattern status reference stale'.split())
        for seed in range(16701,16721):
            n=random.Random(seed).randrange(100000)
            raw={'a':{n},'b':{n}}
            src='def change(self):\n    t=self\n    share(t)\n    return len(self.a)'
            T=make(src,share)
            legacy=old.infer({'change':src},raw,{'share':share})[0]
            plan=a.infer({'change':src},raw,{'share':share})[0]
            truth=e.local(T,'change',copy.deepcopy(raw),())[0]
            assert legacy==['a'] and plan==['a','b']
            assert e.projected(T,'change',copy.deepcopy(raw),(),legacy)[0]!=truth
            assert e.projected(T,'change',copy.deepcopy(raw),(),plan)[0]==truth
            assert native.token(raw)!=native.token({'a':raw['a'],'b':raw['a']})
            w.writerow([seed,'original',0,'assign','pass',1,1])
        for seed in range(17101,17121):
            rng=random.Random(seed)
            for j in range(500):
                mode=j%10;n=rng.getrandbits(41);k='key'+str(n)
                raw={'a':{n},'b':{n},'d':{k:0},'flag':0,'noise':n+2}
                rows=[];ref='self'
                for q in range(rng.randint(1,6)):
                    z='local'+str(q);rows.append(z+rng.choice([': object = ','='])+ref);ref=z
                op=[store,store,forward,share,item,store,store,store,hide,store][mode]
                expr=[f'store({ref},v)',f'{ref}.flag=v',f'forward({ref},v)',f'share({ref})',f'item({ref}.d,k,v)',f'if v: maybe={ref}\n    store(maybe,v)',f'{ref}=other\n    store({ref},v)',f'store({ref},v)',f'hide({ref},v)',f'store({ref},v)'][mode]
                rows.append(expr);rows.append('return len(self.a)')
                src='def change(self,k,v,other):\n    '+'\n    '.join(rows)
                T=make(src,op);args=(k,n,{})
                ok='pass';bad=0
                try:
                    fields=a.infer({'change':src},raw,{op.__name__:op})[0]
                    assert mode not in (5,6,8)
                    truth=e.local(T,'change',copy.deepcopy(raw),args)[0]
                    assert e.projected(T,'change',copy.deepcopy(raw),args,fields)[0]==truth,(src,fields)
                    try:
                        desc=old.infer({'change':src},raw,{op.__name__:op})[0]
                        bad=int(e.projected(T,'change',copy.deepcopy(raw),args,desc)[0]!=truth)
                    except (old.Decline,AttributeError,KeyError):pass
                except a.Decline:
                    assert mode in (5,6,8);ok='refuse'
                w.writerow([seed,'alias',j,mode,ok,int(ok=='pass'),bad])
                if j>=250:continue
                # Inter-root sharing, interior sharing, argument aliases and cycles.
                obj=[{n},[n],{'value':n},[set([n])]][j%4];state={'a':obj,'b':obj}
                inputs=()
                if j%3==1:state['b']=[obj]
                if j%3==2:state['b']=0;inputs=(obj,)
                try:e.disjoint(state,inputs)
                except e.Refusal:pass
                else:raise AssertionError('shared')
                other=copy.deepcopy((state,inputs))
                if j%3==2:other=(state,copy.deepcopy(inputs))
                else:other[0]['b']=copy.deepcopy(state['b'])
                assert e.freeze((state,inputs))!=e.freeze(other) and native.token((state,inputs))!=native.token(other)
                w.writerow([seed,'shared',j,j%12,'refuse',1,0])
                # A projected step creates a fresh alias. Drain before direct continuation.
                s={'a':{n},'b':{n},'aux':n};x=types.SimpleNamespace(**copy.deepcopy(s))
                y=types.SimpleNamespace(**copy.deepcopy(s))
                pending={}
                for i in range(6):
                    if i==0:
                        share(x)
                        q=types.SimpleNamespace(**pickle.loads(pickle.dumps({k:v for k,v in vars(y).items() if k in ('a','b')})))
                        share(q);pending=pickle.loads(pickle.dumps(vars(q)))
                    else:
                        if pending:vars(y).update(pending);pending.clear()
                        try:e.disjoint(vars(y),())
                        except e.Refusal:pass
                        else:raise AssertionError()
                        value=-rng.randrange(1,9999999)
                        for target in (x,y):getattr(target,'a' if i%2 else 'b').add(value)
                        assert x.a==y.a and x.b==y.b and e.freeze(vars(x))==e.freeze(vars(y))
                w.writerow([seed,'continuation',j,6,'drain',1,0])
def make(src,fn):
    env={fn.__name__:fn}
    exec(src,env)
    return type('Sample',(),{'change':env['change']})
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else D/'aliases.csv')
