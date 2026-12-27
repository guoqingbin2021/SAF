"""Bounded, single-owner cache. A plan never stores a receiver or valid-page mask."""
class Binding:
    __slots__='key','value','misses'
    def __init__(self):
        self.key=None;self.value=None;self.misses=0
    def get(self,key,build):
        if key!=self.key:
            self.key=self.value=None
            result=build()
            self.value=result;self.key=key;self.misses+=1
        return self.value
def signature(fn):
    if fn.__closure__ or fn.__defaults__ or fn.__kwdefaults__:raise ValueError('closed or default parameters')
    return id(fn),id(fn.__code__),fn,fn.__code__
def layout(a):
    return type(a),a.shape,a.strides,a.dtype.str,a.flags.writeable,a.flags.c_contiguous

