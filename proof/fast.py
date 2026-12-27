"""One CPython call checks every bound receiver edge. Use Quick for pure Python."""
import checkplan
from plans import Plan,require
def pin(fn):return fn,fn.__code__,fn.__defaults__
class Fast(Plan):
    def clear(self):
        super().clear()
        self.pins={}
    def bind(self,o,cb,ic):
        require(type(cb) is type(pin))
        hit=self.pins.get(cb)
        if hit and checkplan.test(hit[0],o,vars(o),cb,ic):
            self.token,self.demand=hit[2:]
            return hit[1]
        f,d,kind=super().bind(o,cb,ic)
        require(d.target is None)
        cls=type(o);g=[]
        for n in self.names:
            z=getattr(cls,n)
            g.append((n,z,pin(z.fget)) if type(z) is property else (n,None,pin(z)))
        sig=(cls,ic,pin(cb),pin(cb.__globals__['probe']),f,*self.layout,tuple(g),cls.getsizeof if 'getsizeof' in self.names else None)
        require(checkplan.test(sig,o,vars(o),cb,ic))
        self.pins[cb]=(sig,(f,d,'hit'),self.token,d)
        return f,d,kind
