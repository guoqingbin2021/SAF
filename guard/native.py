"""Secondary workload using original Babel labels and DejaVu Sans kerning pairs."""
import sys,inspect,random,csv,hashlib,pickle,io,copy
from pathlib import Path
import independent as lib
from independent import channel,make,server,old,edited,D
from packed import decode
from stream import check
def strict(o,cb):
    ops=decode(type(o).__setitem__,3);p=decode(cb,3)
    check(len(ops)==6 and not ops[2].arg%2 and ops[-1].argval is None)
    check([(i.opname,i.arg) for i in ops]==[('LOAD_FAST',2),('LOAD_FAST',0),('LOAD_ATTR',ops[2].arg),('LOAD_FAST',1),('STORE_SUBSCR',0),('RETURN_CONST',ops[5].arg)])
    field=ops[2].argval
    check(isinstance(vars(o)[field],dict))
    check([i.opname for i in p]=='LOAD_FAST LOAD_CONST BINARY_OP LOAD_CONST BINARY_OP LOAD_CONST COMPARE_OP POP_JUMP_IF_FALSE LOAD_FAST LOAD_FAST BINARY_SUBSCR RETURN_VALUE RETURN_CONST'.split())
    check((p[0].arg,p[8].arg,p[9].arg)==(2,0,1) and p[7].argval==p[12].offset)
    check(p[12].argval is None and (p[2].argrepr,p[4].argrepr,p[6].argrepr)==('+','%','=='))
    a,n,b=[p[j].argval for j in (1,3,5)]
    check(all(type(v)==int for v in (a,n,b)) and (a,b)==(1,0) and n>0)
    from observation import period
    check(n==period(cb))
    return field,n
def source(n):
    if n=='LocaleDataDict':
        from babel import localedata
        data=dict(localedata.load('en_US')['languages'])
        assert all(type(v)==str for v in data.values())
        return data,None
    from fontTools.ttLib import TTFont
    import matplotlib
    font=TTFont(Path(matplotlib.get_data_path())/'fonts/ttf/DejaVuSans.ttf',recalcTimestamp=False)
    a=font['kern'].kernTables[0]
    assert type(a) is type(make(n))
    return a.kernTable,font
def trial(s,n,w):
    items,font=source(n)
    original=dict(items)
    keys=list(original)
    def fresh():
        if font:return copy.deepcopy(font['kern'].kernTables[0])
        from babel.localedata import LocaleDataDict
        return LocaleDataDict(original.copy())
    def edit(k,step):
        return original[k]+' '+str(step) if not font else original[k]+step
    for seed in range(11300,11321):
        rng=random.Random(seed);hot=rng.sample(keys,64)
        blocks=[]
        for j in range(8):
            b=[]
            for i in range(16):
                k=rng.choice(hot);v=edit(k,rng.randrange(-12,13))
                lk=b[-1][1] if i%3 else rng.choice(hot)
                reset=(b[-1][1],original[b[-1][1]]) if i==5 else None
                b.append((lk,k,v,reset))
            blocks.append(b)
        ref=lib.run(s,n,fresh(),blocks,'Local')
        for rep in range(3):
            arms=['Auto','Source','Closure','Hand','Eager','Local'];random.Random(str((n,seed,rep))).shuffle(arms)
            for pos,a in enumerate(arms):
                lib.compile_new=original_plan if a=='Source' else strict
                obj=fresh()
                rows=lib.run(s,n,obj,blocks,'Auto' if a=='Source' else a,ref)
                if a=='Auto' and rep==0:
                    if font:
                        newfont=copy.deepcopy(font)
                        newfont['kern'].kernTables[0]=obj
                        dest=io.BytesIO();newfont.save(dest);dest.seek(0)
                        from fontTools.ttLib import TTFont
                        assert TTFont(dest)['kern'].kernTables[0].kernTable==dict(ref[-1][2])
                    else:assert {k:obj[k] for k in keys}==dict(ref[-1][2])
                if seed>11300:w.writerows([[n,len(keys),seed,rep,pos,a,*z] for z in rows])
        print(n,seed,flush=True)
original_plan=lib.compile_new
if __name__=='__main__':
    assert __debug__
    with channel(server,cores=(16,18)) as s,(D/'native.csv').open('w',newline='') as fp:
        w=csv.writer(fp)
        w.writerow('app entries seed rep position arm session ns setup up down built resets returns reads close'.split())
        for n in ['LocaleDataDict','KernTable_format_0']:trial(s,n,w);fp.flush()
