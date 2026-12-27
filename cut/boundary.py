from pathlib import Path
import core as fixed,engine as second,random,csv,pandas as pd,importlib.util,sys
D=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent
p=Path(__file__).resolve().parents[1]/'span/core.py'
spec=importlib.util.spec_from_file_location('priorcore',p)
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)
patched=fixed
def check(fixed):
    patterns=[]
    for seed in range(20601,20621):
        value=random.Random(seed).randrange(100,2**30)
        for n in ['type','isinstance','id']:
            for form in ('local','argument'):
                body='def run(self,cb):\n    '+n+'=cb\n' if form=='local' else 'def run(self,'+n+'):\n'
                src={'run':body+'    '+n+'(self)\n    return self.keep\n'}
                env={};exec(src['run'],env)
                def invoke(mask):
                    raw={'flag':0,'keep':1}
                    x=type('Receiver',(),{})()
                    vars(x).update({k:v for k,v in raw.items() if mask is None or k in mask})
                    r=env['run'](x,lambda o:setattr(o,'flag',value))
                    raw.update({k:v for k,v in vars(x).items() if mask is None or k in mask})
                    return r,raw
                p=core.Index().install(src,'run');q=fixed.Index().install(src,'run')
                assert invoke(None)!=invoke(p) and q is None and invoke(q)==invoke(None)
                patterns.append((seed,form,n,0,1))
        for depth in [30,31,32,33,34,35,40]:
            src={'f'+str(j):'def f%d(self):return self.f%d()'%(j,j+1) for j in range(depth-1)}
            src['f'+str(depth-1)]='def f%d(self):return self.field%d'%(depth-1,value)
            old={**src,'f0':'def f0(self):return self.f%d()'%max(2,depth-30)}
            row=[]
            for m in [core,fixed]:
                g=m.Index();assert g.install(old,'f0') is not None
                a=g.install(src,'f0');b=m.Index().install(src,'f0')
                assert b==(['field'+str(value)] if depth<=32 else None)
                row.append(int(a==b))
            assert row==[int(depth<=32),1],row
            patterns.append((seed,'depth',str(depth),*row))
    pd.DataFrame(patterns,columns=['seed','mode','case','prior_agrees','patch_agrees']).to_csv(D/'regressions.csv',index=False)
    plans=[]
    for app in (*second.apps,*second.network):
        g=fixed.Index()
        for j in range(2):
            src,k=second.registry(app,j)
            a=core.Index().install(src,k);b=g.install(src,k)
            assert b==fixed.Index().install(src,k)==a and a is not None
            plans.append([app,j,' '.join(a),' '.join(b)])
    pd.DataFrame(plans,columns=['app','version','original','guarded']).to_csv(D/'plans.csv',index=False)
check(fixed)
data=[]
for seed in range(20701,20721):
    x=random.Random(seed).randrange(2,100000)
    for key in ('id','isinstance','type','choose','direct'):
        a='store(self)' if key=='direct' else f'{key}=store\n    {key}(self)'
        src={'store':'def store(obj):obj.flag=obj.keep','update':'def update(self,value):\n    self.keep=value\n    '+a}
        env={};exec(src['store']+'\n'+src['update'],env)
        def run(m):
            o=type('Fixture',(),{})()
            o.keep=0;o.flag=0;env['update'](o,x)
            return o.flag if m is None or 'flag' in m else 0
        old,new=[z.Index().install(src,'update',['store']) for z in (core,patched)]
        assert (old==['keep'])==(key in ('type','id','isinstance'))
        assert new==(['flag','keep'] if key=='direct' else None)
        assert run(new)==x
        data.append([seed,key,run(old)==x,True])
    for n in [29,30,31,32]:
        src={'run':'def run(self):return self.f1()+self.z()', 'z':f'def z(self):return self.flag+{x}'}
        for i in range(1,n):src['f'+str(i)]=f'def f{i}(self):return self.f{i+1}()'
        k='f'+str(n)
        src[k]=f'def f{n}(self):return self.keep'
        fresh=dict(src,**{k:f'def f{n}(self):return self.z()'})
        row=[]
        for mod in [core,patched]:
            g=mod.Index();g.install(src,'run')
            a=g.install(fresh,'run');b=mod.Index().install(fresh,'run')
            row.append(a==b)
        assert row==[n!=31,True]
        data.append([seed,'chain'+str(n),*row])
with (D/'side_cases.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['seed','case','prior_ok','patch_ok']);w.writerows(data)
print('Exact forms passed',len(data),'prior discrepancies',sum(not r[2] for r in data))
# Keep the external name fixed while changing local bindings and the call graph.
with (D/'shadows.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow('seed variant projected ok'.split())
    for seed in range(23401,23421):
        name='store'+str(random.Random(seed).randrange(1000000))
        helper='def '+name+'(obj):obj.flag=obj.keep'
        def unit(body):return {'run':body,name:helper}
        direct=unit(f'def run(self):{name}(self)')
        want=['flag','keep']
        g=fixed.Index()
        for label,src,ext,expected in [
            ('valid',direct,[name],want),
            ('formal',unit(f'def run(self,{name}):{name}(self)'),[name],None),
            ('assignment',unit(f'def run(self,cb):{name}=cb;{name}(self)'),[name],None),
            ('keyword',unit(f'def run(self):{name}(obj=self)'),[name],want),
            ('missing',{'run':direct['run']},[name],None),
            ('revoked',direct,[],None),
            ('cycle',{'run':'def run(self):self.left()','left':'def left(self):self.run()'},[],None),
            ('restored',direct,[name],want),
            ('cached',direct,[name],want)]:
            x=g.install(src,'run',ext)
            h=fixed.Index()
            assert x==h.install(src,'run',ext)==expected and h.writes==g.writes
            w.writerow([seed,label,int(x is not None),1])
