"""Reusable descriptors, no receiver state. Trusted audited upstream classes, CPython 3.12."""
from pathlib import Path
import os,sys
D=Path(__file__).resolve().parent;E=D.parent
sys.path[:0]=[str(E/'guard'),str(E/'epoch'),str(E/'flow')]
from observation import stamp,service_stamp,parse,require
from packed import decode
def setter(cls):
    u=decode(cls.__setitem__,3)
    require(len(u)==6 and not u[2].arg%2 and u[-1].argval is None)
    require([(i.opname,i.arg) for i in u]==[('LOAD_FAST',2),('LOAD_FAST',0),('LOAD_ATTR',u[2].arg),('LOAD_FAST',1),('STORE_SUBSCR',0),('RETURN_CONST',u[5].arg)])
    return u[2].argval
class Plan:
    def __init__(self,service=False):
        self.service=service
        self.clear()
    def clear(self):
        self.cls=self.field=self.token=self.demand=self.dep=self.rule=self.layout=None
        self.names=()
    def dependencies(self,o):
        cls=type(o);v=vars(o);parts=[]
        for n in self.names:
            require(n not in v)
            f=getattr(cls,n)
            if type(f) is property:f=f.fget
            c=f.__code__;defaults=f.__defaults__
            require((defaults is None or (len(defaults)==1 and defaults[0] is None)) and f.__kwdefaults__ is None and f.__closure__ is None)
            parts.append((f,id(c),c,defaults))
        if self.service and 'getsizeof' in self.names:require(o.getsizeof is cls.getsizeof)
        return tuple(parts)
    def __call__(self,o,cb,ic=False):
        try:return self.bind(o,cb,ic)
        except Exception:
            self.clear()
            raise
    def bind(self,o,cb,ic):
        token=service_stamp(cb) if self.service else stamp(cb)
        cold=self.cls is None
        if cold:
            self.cls=type(o);self.ic=ic
            if self.service:
                from upstream import compile_plan
                self.rule,_=compile_plan(o,cb,ic)
                require(len(self.rule['fields'])==1 and not self.rule['dense'])
                self.names=tuple(n for n in self.rule['graph'] if n!='@')
                self.field=self.rule['fields'][0]
            else:
                self.names=('__setitem__','__getitem__')
                self.field=setter(self.cls)
            self.dep=self.dependencies(o)
        else:
            require(type(o) is self.cls and ic==self.ic and self.dependencies(o)==self.dep)
        tab=vars(o)[self.field]
        layout=type(tab),getattr(tab,'default_factory',None)
        if cold:self.layout=layout
        require(isinstance(tab,dict) and layout==self.layout)
        revised=self.token!=token
        if revised:
            self.demand=parse(cb,self.service)
            self.token=token
        d=self.demand
        if d.target is not None:require(d.target in tab)
        return self.field,d,('build' if cold else 'edit' if revised else 'hit')

