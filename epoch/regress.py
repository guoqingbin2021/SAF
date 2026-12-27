"""Check the two instruction back ends against uncompiled execution."""
import csv,sys,pathlib
import stream,packed,keys2 as k,rows2 as r
from binding import Binding
def rev(x):return x[::-1]
def stride(x):return x[::-2]
def skip(x):return x[::2]
def empty(x):return x[2:2]
def clip(x):return x[90:-50:-3]
def one(x):return x[-1]
def bad(x):return x[16]
def zero(x):return x[::0]
def boolean(x):return x[True]
def unsupported(x):return sum(x)
def decline(fn):
    try:fn()
    except (ValueError,KeyError):return
    raise AssertionError('expected refusal')
def main():
    assert __debug__
    old=k.p.consumers[2]
    out=[['engine','seed','case','blocks','matched']]
    with k.p.channel(k.p.serve,cores=(20,22)) as s:
        for mode in ['Stream','Packed']:
            if mode=='Packed':packed.enable()
            for f in (bad,zero,boolean,unsupported):decline(lambda:stream.demand(f,16))
            cache=Binding()
            for seed in range(9601,9621):
                work,_=k.build(seed,75,'zipf',50,2)
                for f in (rev,stride,skip,empty,clip,one):
                    k.p.consumers[2]=f
                    base=k.p.ref('builtins.dict',work)
                    a=k.run(s,work,base,None,cache);b=k.run(s,work,base,None,cache)
                    assert (a[-1],b[-1])==(1,0)
                    out.append([mode,seed,f.__name__,len(work[-1]),1])
            cache=Binding()
            def obj(n=2,dtype=r.np.float32):return r.cpu.Inpaint(r.np.zeros((n,1024),dtype))
            assert r.bind(cache,obj())==r.bind(cache,obj())==1 and cache.misses==1
            assert r.bind(cache,obj(3))==1 and cache.misses==2
            r.cpu.Inpaint.preview=r.earlier
            assert r.bind(cache,obj(3))==0 and cache.misses==3
            decline(lambda:r.bind(cache,obj(3,r.np.int32)))
            assert cache.value is None
            r.cpu.Inpaint.preview=r.NORMAL
            k.p.consumers[2]=old
    fp=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else pathlib.Path(__file__).with_name('regress.csv')
    with fp.open('w',newline='') as f:csv.writer(f).writerows(out)
    print(len(out)-1,'paired cases')
if __name__=='__main__':main()
