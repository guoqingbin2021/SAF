"""Restricted CPython 3.12 decoder for compiler-generated code objects.
Same stack recognizer as stream. Refuse extended arguments and unknown encodings.
"""
import dis,sys,collections,stream
Op=collections.namedtuple('Op','opname arg argval argrepr offset')
def decode(fn,n):
    c=fn.__code__
    stream.check(sys.version_info[:2]==(3,12) and sys.implementation.name=='cpython' and c.co_argcount==n and not (c.co_kwonlyargcount or c.co_flags&172 or c.co_exceptiontable or c.co_cellvars or c.co_freevars or fn.__defaults__ or fn.__kwdefaults__))
    b=c.co_code
    out=[]
    for pos in range(0,len(b),2):
        op=b[pos]
        if not op:continue
        name=dis.opname[op];a=b[pos+1]
        v=a;r=''
        if name in ('LOAD_CONST','RETURN_CONST'):v=c.co_consts[a]
        elif name in ('LOAD_GLOBAL','LOAD_ATTR'):v=c.co_names[a>>1]
        elif name=='BINARY_OP':r=dis._nb_ops[a][1]
        elif name=='COMPARE_OP':r=dis.cmp_op[a>>4]
        elif name=='POP_JUMP_IF_FALSE':v=pos+2+2*a
        elif name=='EXTENDED_ARG':raise ValueError('long instruction')
        out.append(Op(name,a,v,r,pos))
    stream.check(out and out[0].opname=='RESUME')
    return out[1:]
def enable():
    stream.code=decode
