"""Compile a short-circuit guard for the dependencies of an audited service.
No assumption that a method's identity pins its code. Recheck all edges per batch.
"""
from plans import Plan
from observation import require
class Quick(Plan):
    guard=None
    def clear(self):
        super().clear()
        self.guard=None
    def bind(self,o,cb,ic):
        v=vars(o)
        if self.guard is not None and self.guard(o,v,cb,ic):
            return self.cached
        # On mismatch, the original verifier either rebinds observation or clears
        # the descriptor. No messages have been sent by this batch.
        f,d,kind=super().bind(o,cb,ic)
        cls=type(o);tab=v[f]
        env={'cls':cls,'ic0':ic,'F':f,'T':type(tab),'factory':getattr(tab,'default_factory',None)}
        terms=['type(o) is cls','ic is ic0','F in v','type(v[F]) is T',"getattr(v[F],'default_factory',None) is factory"]
        def pin(expr,fn):
            idx=str(len(env));a='v'+idx;b='c'+idx;g='d'+idx
            env.update({a:fn,b:fn.__code__,g:fn.__defaults__})
            terms.extend([expr+' is '+a,a+'.__code__ is '+b,a+'.__defaults__ is '+g,a+'.__kwdefaults__ is None'])
        pin('cb',cb);pin("cb.__globals__.get('probe')",cb.__globals__['probe'])
        for i,n in enumerate(self.names):
            require(n.isidentifier())
            attr=getattr(cls,n);terms.append(repr(n)+' not in v')
            expr='cls.'+n
            if type(attr) is property:
                env['p'+str(i)]=attr;terms.append(expr+' is p'+str(i))
                expr+='.fget';attr=attr.fget
            pin(expr,attr)
            if n=='getsizeof':terms.append('o.getsizeof is cls.getsizeof')
        require(d.target is None)
        self.guard=eval('lambda o,v,cb,ic: '+' and '.join(terms),env)
        self.cached=f,d,'hit'
        return f,d,kind
