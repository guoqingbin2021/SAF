"""Execute screened public mapping methods on adapted clients. No changes to upstream bodies."""
import os,sys,random,ast,inspect,textwrap,csv,hashlib,importlib,pickle
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parent/'flow'),str(D.parent/'epoch')]
from channel import channel,send,recv,ns
from projects import rule
from upstream import phase
from binding import Binding,signature
TYPES={'LocaleDataDict':'babel.localedata','DomainWithDefaultDict':'twisted.mail.mail','Tag':'bs4.element','TrackTableEntry':'fontTools.ttLib.tables._t_r_a_k','TrackData':'fontTools.ttLib.tables._t_r_a_k','KernTable_format_0':'fontTools.ttLib.tables._k_e_r_n','MutableSortedMap':'numba.core.utils','SchemaBase':'altair.utils.schemapi'}
FIELDS=dict(LocaleDataDict='_data',DomainWithDefaultDict='domains',Tag='attrs',TrackTableEntry='_map',TrackData='_map',KernTable_format_0='kernTable',MutableSortedMap='_dct',SchemaBase='_kwds')
def make(n):
    cls=getattr(importlib.import_module(TYPES[n]),n)
    if n=='LocaleDataDict':return cls({})
    if n=='Tag':return cls(name='span')
    if n=='DomainWithDefaultDict':return cls({},None)
    if n=='SchemaBase':
        from altair import Config
        assert Config.__setitem__ is cls.__setitem__ and Config.__getitem__ is cls.__getitem__
        return Config()
    if n=='KernTable_format_0':
        o=cls();o.kernTable={};return o
    return cls()
def item(n,k,v):
    if n=='DomainWithDefaultDict':return ('domain%d'%k).encode(),v
    if n=='TrackTableEntry':return k, v%32000
    if n=='TrackData':
        from fontTools.ttLib.tables._t_r_a_k import TrackTableEntry
        return k,TrackTableEntry({12:v%32000},nameIndex=300)
    if n=='KernTable_format_0':return ('g%d'%k,'B'),v%30000
    return 'k%d'%k,str(v)
def old(o,k,i):
    if (i+1)%4==0:return o[k]
def edited(o,k,i):
    if (i+1)%3==0:return o[k]
def compile_new(o,cb):
    node=ast.parse(textwrap.dedent(inspect.getsource(type(o).__setitem__))).body[0]
    spec=rule(node)
    if not isinstance(spec,tuple) or spec[2:]!=(0,'','None'):raise ValueError('unsupported')
    field=spec[1]
    if not isinstance(vars(o)[field],dict):raise ValueError('not a dictionary')
    from observation import period
    return field,period(cb)
def server(s):
    while True:
        msg,_=recv(s)
        if msg is None:return
        start,patch,look,k,v,keys=msg
        if start:
            name,field,initial=start;o=make(name);tab=vars(o)[field]
            tab.clear();tab.update(initial)
        tab.update(patch)
        before=o[look];tag=o.__setitem__(k,v)
        send(s,(before,tag,[(j,tab[j]) for j in keys]))
def normalize(n,v):
    if n!='TrackData' or v is None:return v
    return (v.nameIndex,tuple(v.items()))
def run(s,n,o,work,arm,base=None):
    link=Binding();seen=set();pending={};outputs=[];cache=arm=='Closure'
    manual=FIELDS[n]
    for j,block in enumerate(work):
        cb=old if j<4 else edited
        answers=[];observations=[];up=down=0;before=link.misses
        t=ns()
        if arm in ('Auto','Eager'):
            typ=type(o)
            try:
                key=(typ,signature(typ.__setitem__),signature(typ.__getitem__),signature(cb))
                field,p=link.get(key,lambda:compile_new(o,cb))
            except (ValueError,TypeError,AttributeError):
                link.key=link.value=None
                assert not pending
                arm='Local'
                field,p=manual,None
        else:field,p=manual,4 if j<4 else 3
        tab=vars(o)[field];setup=ns()-t;resets=0
        for i,(lk,k,v,reset) in enumerate(block):
            if reset:
                target,value=reset;resets+=int(target in pending)
                o[target]=value;seen.discard(target);pending.pop(target,None)
            if arm=='Local':
                got=o[lk];ret=o.__setitem__(k,v)
            else:
                start=None
                if i==j==0:
                    initial=tab if cache else {}
                    start=(n,field,initial);seen.update(initial)
                patch={} if lk in seen else {lk:tab[lk]}
                seen.add(lk);seen.add(k);pending[k]=None
                due=list(pending) if i==15 or arm=='Eager' else [k] if (i+1)%p==0 else []
                up+=send(s,(start,patch,lk,k,v,due))
                (got,ret,delta),count=recv(s);down+=count
                for a,b in delta:tab[a]=b;pending.pop(a)
            answers.append((got,ret));observations.append(cb(o,k,i))
        elapsed=ns()-t
        assert not pending
        z=([(normalize(n,a),b) for a,b in answers],[normalize(n,b) for b in observations],[(k,normalize(n,v)) for k,v in tab.items()])
        if base is None:outputs.append(z)
        else:
            assert base[j]==z,(n,j,arm,[x==y for x,y in zip(base[j],z)])
            if arm=='Auto':assert link.misses-before==int(j in (0,4))
            outputs.append([j+1,elapsed,setup,up,down,link.misses-before,resets,1,1,1])
    return outputs
def trial(s,n,fp):
    o=make(n);initial=[item(n,j,j*7) for j in range(1024)]
    for k,v in initial:o[k]=v
    field=FIELDS[n]
    assert compile_new(o,old)==(field,4)
    def fresh():
        a=make(n);tab=vars(a)[field];tab.clear();tab.update(initial)
        return a
    for seed in range(11100,11121):
        r=random.Random(seed)
        hot=r.sample(range(1024),64)
        work=[]
        for j in range(8):
            b=[]
            for i in range(16):
                k,v=item(n,r.choice(hot),r.randrange(1,32000))
                look=b[-1][1] if i%3 else initial[r.choice(hot)][0]
                reset=(b[-1][1],item(n,0,42)[1]) if i==5 else None
                b.append((look,k,v,reset))
            work.append(b)
        base=run(s,n,fresh(),work,'Local')
        arms=['Hand','Auto','Closure','Local','Eager']
        random.Random(str((n,seed))).shuffle(arms)
        for pos,arm in enumerate(arms):
            met=run(s,n,fresh(),work,arm,base)
            if seed>11100:fp.writerows([[n,seed,pos,arm,*z] for z in met])
def main():
    assert __debug__
    with channel(server,cores=(16,18)) as s,open(D/'independent.csv','w',newline='') as f:
        fp=csv.writer(f);fp.writerow('app seed position arm session ns setup up down built resets returns reads close'.split())
        for n in TYPES:
            print(n,flush=True)
            trial(s,n,fp);f.flush()
if __name__=='__main__':main()
