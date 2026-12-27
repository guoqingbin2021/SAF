"""Exercise the accelerated paths at legal re-entry points with real releases."""
import csv,sys,random
from pathlib import Path
D=Path(__file__).resolve().parent
from fastbench import l
from fast import Fast
from quick import Quick
from plans import Plan
def wrong(o,a,x,i):
    if (i+1)%4==0:return o['wrong']
def probe_bad(o,a,x):
    return o.get('wrong')
def main(fp):
    with fp.open('w',newline='') as f:
        w=csv.writer(f);w.writerow('app binder seed case result'.split())
        for app in ['Cache','MultinomialNB']:
            ic=app=='Cache'
            for engine in (Plan,Quick,Fast):
                for seed in range(17601,17621):
                    x=l.make(app);y=l.make(app);n=random.Random(seed).randrange(1000,1000000)
                    if ic:x['sample']=n
                    else:x.learn_one({'sample':n},True)
                    for case in ('another','observe','callback_code','probe','method_code','defaults','shadow','layout'):
                        q=engine(True);cb=l.everyfour;cls=type(x)
                        key,d,k=q(x,cb,ic);assert k=='build'
                        assert q(x,cb,ic)[1].period==4
                        fn=cls.__setitem__ if ic else cls.learn_one
                        probe=cb.__globals__['probe'];c0=cb.__code__;c1=probe.__code__;c2=fn.__code__;d2=fn.__defaults__
                        store=vars(x)[key]
                        try:
                            try:
                                if case=='another':checked=q(y,cb,ic)
                                elif case=='observe':checked=q(x,l.everythree,ic)
                                else:
                                    if case=='callback_code':cb.__code__=wrong.__code__
                                    if case=='probe':probe.__code__=probe_bad.__code__
                                    if case=='method_code':fn.__code__=wrong.__code__
                                    if case=='defaults':fn.__defaults__=(n,)
                                    if case=='shadow':vars(x)[fn.__name__]=fn
                                    if case=='layout':vars(x)[key]=[]
                                    checked=q(x,cb,ic)
                            except (ValueError,TypeError,AttributeError):
                                assert case not in ('another','observe') and q.cls is None
                                status='cancel'
                            else:
                                assert case in ('another','observe') and checked[1].period==(3 if case=='observe' else 4)
                                status='pass'
                        finally:
                            cb.__code__=c0;probe.__code__=c1;fn.__code__=c2;fn.__defaults__=d2
                            vars(x)[key]=store;vars(x).pop(fn.__name__,None)
                        w.writerow([app,engine.__name__,seed,case,status])
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else D/'guardtest.csv')
