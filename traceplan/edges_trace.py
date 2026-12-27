"""Explicit helper dispatch and instruction guard regressions. Only fixture primitives."""
import sys,csv,random,copy
from pathlib import Path
from effects_trace import infer,e,Decline
D=Path(__file__).resolve().parent
from guarded import Auto
class DictView:
    def __init__(self):self.raw={'a':1,'b':2};self.extra={}
    def __setitem__(self,k,v):self.raw[k]=v
    def __getitem__(self,k):
        if k in self.raw:return self.raw[k]
        return self.extra[k]
def observe(obj,k,i):
    if (i+1)%3==0:return obj[k]
def add(table,k,v):
    old=table[k]
    table[k]=old+v
    return old
def assign(table,k,v):
    table[k]=v
    return table[k]
def change(table,k,v):
    table[k]=v
    return table[k]
def bump(other,key,v):
    z=other[key]
    other[key]=z+v
    return z
def alias(table,k,v):
    alternate=table
    alternate[k]=v
def unknown(table,k,v):
    return eval_value(table,k,v)
def left(obj,k,v):
    obj.left[k]=v
def right(obj,k,v):
    obj.right[k]=v
def main(target):
    src={'step':'def step(self,k,v):\n    return op(self.items,k,v)'}
    class Operation:
        def step(self,k,v):
            return op(self.items,k,v)
    global op
    with target.open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('seed case status'.split())
        for seed in range(15101,15121):
            n=random.Random(seed).randrange(100,5000);k='a';state={'items':{'b':n+1,k:n}}
            old=infer(src,state,{'op':add})
            assert 'self.items[k]' in old[1] and 'self.items[k]' in old[2]
            for name,op in [('same_body',bump),('write_read',assign),('alias',alias),('unknown',unknown)]:
                try:
                    out=infer(src,state,{'op':op},old[5])
                    assert name in ('same_body','write_read') and out[6]==1
                    assert 'self.items[k]' in out[2]
                    assert e.local(Operation,'step',copy.deepcopy(state),(k,2))[0]==e.projected(Operation,'step',copy.deepcopy(state),(k,2),out[0])[0]
                    status='ok'
                except Decline:
                    assert name in ('alias','unknown');status='refuse'
                w.writerow([seed,name,status])
            class Move:
                def step(self,k,v):
                    return op(self,k,v)
            obj={'left':{'a':n},'right':{'a':n+1}}
            body={'step':src['step'].replace('self.items','self')}
            op=left;previous=infer(body,obj,{'op':op})
            saved=left.__code__;left.__code__=right.__code__
            try:
                now=infer(body,obj,{'op':op},previous[5])
                assert previous[0]==['left'] and now[0]==['right'] and now[6]==1
                ref=e.local(Move,'step',copy.deepcopy(obj),('a',n+2))[0]
                assert e.projected(Move,'step',copy.deepcopy(obj),('a',n+2),now[0])[0]==ref
                try:e.projected(Move,'step',copy.deepcopy(obj),('a',n+2),previous[0])
                except AttributeError:pass
                else:raise AssertionError()
            finally:left.__code__=saved
            w.writerow([seed,'replaced_code','ok'])
            b=Auto()
            for case in ['present','missing','alias']:
                o=DictView()
                if case=='alias':o.extra=o.raw
                try:
                    b(o,observe,[('bad' if case=='missing' else 'a','b',n,None)],True)
                    assert case=='present';status='ok'
                except (TypeError,KeyError,ValueError):
                    assert case!='present' and b.key is None;status='refuse'
                w.writerow([seed,'binding_'+case,status])
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else D/'edges.csv')

