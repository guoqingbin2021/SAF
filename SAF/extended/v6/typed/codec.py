"""Checked scalar/tuple codec for SciPy DisjointSet.add. No pickle or dynamic hooks."""
import struct,math,hashlib
import numpy as np
I32,I64,F64=map(struct.Struct,('!i','!q','!d'))
PAIR=struct.Struct('!HH')
ROW=struct.Struct('!HHHH')
LIM=(1<<53)-1
MAX=4096
MAXFRAME=1048576
MAPS=('_sizes','_parents','_nbrs','_indices')
class Decline(Exception):pass
def check(ok):
    if not ok:raise Decline('typed value or shape')
def atom(x):
    tp=type(x)
    if x is None:return b'N'
    if tp is str:
        check(len(x)<=1024)
        try:s=x.encode('utf-8')
        except UnicodeError:raise Decline('unencodable text')
        check(len(s)<=1024)
        return b'S'+len(s).to_bytes(2,'big')+s
    if tp is np.int32:return b'J'+I32.pack(int(x))
    if tp is int:
        check(-LIM<=x<=LIM)
        return b'I'+I64.pack(x)
    if tp is np.float64 or tp is float:
        y=float(x)
        check(math.isfinite(y) and -LIM<=y<=LIM)
        return (b'D' if tp is np.float64 else b'F')+F64.pack(y)
    raise Decline('unknown scalar type')
def key(x):
    if type(x) is tuple:
        check(len(x)==2)
        return b'T'+atom(x[0])+atom(x[1])
    return atom(x)
def parse(b,i=0,pair=True):
    t=b[i];i+=1
    if t==78:return None,i
    if t==83:
        n=int.from_bytes(b[i:i+2],'big'); i+=2
        check(n<=1024 and i+n<=len(b))
        return b[i:i+n].decode('utf-8'),i+n
    if t==74:return np.int32(I32.unpack_from(b,i)[0]),i+4
    if t==73:
        x=I64.unpack_from(b,i)[0]
        check(-LIM<=x<=LIM)
        return x,i+8
    if t==68 or t==70:
        x=F64.unpack_from(b,i)[0]
        check(math.isfinite(x) and -LIM<=x<=LIM)
        return (np.float64(x) if t==68 else x),i+8
    if t==84 and pair:
        a,i=parse(b,i,False)
        c,i=parse(b,i,False)
        return (a,c),i
    raise Decline('unknown tag')
def unkey(b):
    x,i=parse(b)
    check(i==len(b) and key(x)==b)
    return x

def image(o):
    # The order of _indices is the row order. The four maps share key representatives.
    d=vars(o)
    check(type(d) is dict and all(type(k) is str for k in d) and set(d)==set(MAPS)|{'n_subsets'})
    cnt=d['n_subsets']
    size,parent,nbr,idx=maps=[d[k] for k in MAPS]
    check(type(cnt) is int and all(type(m) is dict for m in maps) and len({id(m) for m in maps})==4)
    n=len(idx)
    check(0<=cnt<=n<=MAX and all(len(m)==n for m in maps))
    loc={id(x):j for j,x in enumerate(idx)}
    out=bytearray(PAIR.pack(cnt,n))
    for j,((k,s),(a,p),(b,q),(c,i)) in enumerate(zip(size.items(),parent.items(),nbr.items(),idx.items())):
        check(k is a is b is c and type(i) is int and i==j and type(s) is int and 1<=s<=n)
        u,v=loc.get(id(p)),loc.get(id(q))
        check(u is not None and v is not None)
        out+=key(k)
        out+=ROW.pack(s,u,v,i)
    check(len(out)<=MAXFRAME)
    return bytes(out)

def restore(cls,b):
    check(4<=len(b)<=MAXFRAME)
    cnt,n=PAIR.unpack_from(b)
    check(0<=cnt<=n<=MAX)
    keys=[];rows=[]
    i=4
    for j in range(n):
        k,i=parse(b,i)
        s,p,q,z=ROW.unpack_from(b,i);i+=ROW.size
        check(z==j and 1<=s<=n and p<n and q<n)
        keys.append(k); rows.append((s,p,q,z))
    check(i==len(b))
    o=cls.__new__(cls)
    o.n_subsets=cnt
    o._indices={k:j for j,k in enumerate(keys)}
    check(len(o._indices)==n)
    o._sizes={k:r[0] for k,r in zip(keys,rows)}
    o._parents={k:keys[r[1]] for k,r in zip(keys,rows)}
    o._nbrs={k:keys[r[2]] for k,r in zip(keys,rows)}
    return o

def patch(o,x):
    # Address the original representative, even when x has a different type but compares equal.
    j=o._indices[x]
    rep=list(o._indices)[j]
    return PAIR.pack(o.n_subsets,1)+key(rep)+ROW.pack(o._sizes[rep],o._indices[o._parents[rep]],o._indices[o._nbrs[rep]],j)
def apply(o,b):
    cnt,one=PAIR.unpack_from(b)
    k,i=parse(b,4)
    check(one==1 and i+ROW.size==len(b))
    size,p,q,j=ROW.unpack_from(b,i)
    reps=list(o._indices)
    if k in o._indices:
        check(o._indices[k]==j and key(reps[j])==key(k))
        k=reps[j]
    else:
        check(j==len(reps))
        reps.append(k)
    check(p<len(reps) and q<len(reps) and 1<=size<=len(reps) and 0<=cnt<=len(reps))
    o._sizes[k]=size
    o._parents[k]=reps[p]
    o._nbrs[k]=reps[q]
    o._indices[k]=j
    o.n_subsets=cnt
def digest(b):return hashlib.sha256(b).hexdigest()
