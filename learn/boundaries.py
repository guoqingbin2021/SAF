"""Positive and negative inference cases, with actual observation and return checks."""
import csv,random,sys
from pathlib import Path
import infer,extended
D=Path(__file__).resolve().parent
class Example:
    def __init__(self):self.d={}
    def __setitem__(self,k,v):self.d[k]=v
    def __getitem__(self,k):return self.d[k]
class Wrong(Example):
    def __getitem__(self,k):return self.e[k]
class Effect(Example):
    def __getitem__(self,k):
        self.d[k]+=1
        return self.d[k]
class Property(Example):
    @property
    def d(self):return self.other
class Dynamic(Example):
    def __getattribute__(self,n):return object.__getattribute__(self,n)
class Extra(Example):
    def __setitem__(self,k,v):
        self.d[k]=v
        self.d['other']=v
def good(o,k,i):
    if (i+1)%3==0:return o[k]
def literal(o,k,i):
    if (i+1)%3==0:return o['a']
def wrong(o,k,i):
    if (i+1)%3==0:return o[variable]
def regression(path):
    with Path(path).open('w',newline='') as f:
        w=csv.writer(f);w.writerow('version seed case refused invalidated'.split())
        for m in (infer,extended):
            for seed in range(13601,13621):
                n=random.Random(seed).randrange(1000,90000)
                for case in ['wrong','side','descriptor','dynamic','double','alias','nested','shadow','key','value','reset','unknown','changed','callback','current','literal']:
                    b=m.Auto();o=Example();o.d={'a':n,'b':n+2}
                    batch=[('a','b',n,None)]
                    b(o,good,batch,True)
                    cb=good
                    cls={'wrong':Wrong,'side':Effect,'descriptor':Property,'dynamic':Dynamic,'double':Extra}.get(case)
                    if cls:
                        o=object.__new__(cls);vars(o)['d']={'a':n,'b':n+2}
                    if case=='alias':o.second=o.d
                    if case=='nested':o.d['a']=[n]
                    if case=='shadow':o.__getitem__=lambda k:0
                    if case=='key':batch=[('never','a',n,None)]
                    if case=='value':batch=[('a','b',{},None)]
                    if case=='reset':batch=[('a','b',n,('absent',1))]
                    if case=='unknown':cb=wrong
                    if case=='literal':cb=literal
                    prev=Example.__getitem__.__code__;code=good.__code__
                    if case=='changed':Example.__getitem__.__code__=Effect.__getitem__.__code__
                    if case=='callback':good.__code__=wrong.__code__
                    rejected=0
                    try:
                        field,d=b(o,cb,batch,True)
                        assert d.key('b')==('a' if case=='literal' else 'b')
                        assert cb(o,'b',2)==o.d[d.key('b')]
                    except (ValueError,TypeError,KeyError,AttributeError):rejected=1
                    finally:
                        Example.__getitem__.__code__=prev;good.__code__=code
                    assert rejected==(case not in ('current','literal')) and rejected==(b.key is None)
                    w.writerow([m.__name__,seed,case,rejected,int(b.key is None)])
if __name__=='__main__':regression(sys.argv[1] if len(sys.argv)>1 else D/'boundary.csv')
