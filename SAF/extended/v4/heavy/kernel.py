"""A controlled imaging workload. Input and post-call arrays always reside on the host."""
import os
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
import sys,ast,textwrap,inspect,hashlib,pathlib
from time import perf_counter_ns as ns
H=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(H.parents[1]/'v3'/'correct'),str(H.parents[1]/'realworld'/'workloads')]
import region
from tcp_extended import DirectGuard,Analyzer,read_exact,receive_frame,send_frame
import numpy as np
import torch,psutil
from numba import njit, prange, set_num_threads
import runtime
SHA='731c5ac602752760c8e48fbffcf8c3b850d9dc2a2aedcf2cc48468fc17b673d1'
URL='https://storage.googleapis.com/tensorflow/tf-keras-datasets/mnist.npz'
def data():
    f=H/'mnist.npz'
    if not f.is_file():
        import urllib.request
        urllib.request.urlretrieve(URL,f)
    assert hashlib.sha256(f.read_bytes()).hexdigest()==SHA
    with np.load(f) as d:
        return d['x_train'].copy()
# Paired additions are identical on CPU and CUDA. Only the central 16x16 is missing.
@njit(parallel=True,fastmath=False,cache=True)
def native(x,n):
    out=x.copy()
    for j in prange(x.shape[0]):
        a=out[j].reshape(28,28)
        tmp=np.empty((16,16),np.float32)
        for _ in range(n):
            for i in range(6,22):
                for k in range(6,22):
                    tmp[i-6,k-6]=((a[i-1,k]+a[i+1,k])+(a[i,k-1]+a[i,k+1]))*np.float32(.25)
            for i in range(16):
                for k in range(16):
                    a[i+6,k+6]=tmp[i,k]
    return out

_cuda=None
def fused(batch,n):
    global _cuda
    if _cuda is None:
        lib=str(pathlib.Path(torch.__file__).parent/'lib')
        os.environ['PATH']=lib+os.pathsep+os.environ['PATH']
        token=os.add_dll_directory(lib) if sys.platform=='win32' else None
        import cupy as cp
        fn=cp.RawKernel(r"""
        extern "C" __global__ void fill_roi(float *a, int steps) {
            __shared__ float s[2][18*18];
            int t=threadIdx.x, b=blockIdx.x*784;
            int i=t/16,j=t%16,m=(i+1)*18+(j+1);
            for(int k=t; k<324; k+=256) {
                int src=b+(k/18+5)*28+k%18+5;
                s[0][k]=s[1][k]=a[src];
            }
            __syncthreads();
            int src=0;
            for(int step=0;step<steps;step++){
                float v=s[src][m-18]+s[src][m+18];
                float h=s[src][m-1]+s[src][m+1];
                s[src^1][m]=(v+h)*0.25f;
                src=src^1;
                __syncthreads();
            }
            a[b+(i+6)*28+j+6]=s[src][m];
        }""","fill_roi",options=('--fmad=false',))
        _cuda=(cp,fn,token)
    cp,fn,token=_cuda
    out=cp.asarray(batch)
    fn((len(batch),),(256,),(out,np.int32(n)))
    return out.get().reshape(-1)

def solve(row,n,backend):
    batch=row.reshape(-1,784)
    if backend=='fused':return fused(batch,n)
    if backend=='native':
        return native(batch,n).reshape(-1)
    x=torch.from_numpy(batch).reshape(-1,28,28).to(backend,copy=True)
    for _ in range(n):
        v=x[:,5:21,6:22]+x[:,7:23,6:22]
        h=x[:,6:22,5:21]+x[:,6:22,7:23]
        x[:,6:22,6:22]=(v+h)*0.25
    return x.cpu().numpy().reshape(-1)
class Inpaint:
    def __init__(self,images):self.images=images
    def update(self,k,sweeps,backend):
        result=solve(self.images[k],sweeps,backend)
        self.images[k]=result
        return int(np.count_nonzero(result[406::784]>127))
    def preview(self,k,t,period):
        if (t+1)%period==0:
            return int(np.count_nonzero(self.images[k]>127))
        return None
def parse_preview(fn):
    """Trusted benchmark subset: one integer guard and one direct read for a local preview."""
    fn=region.tree(fn)
    assert [a.arg for a in fn.args.args]==['self','k','t','period']
    assert len(fn.body)==2 and isinstance(fn.body[1],ast.Return) and ast.literal_eval(fn.body[1].value) is None
    branch=fn.body[0]
    assert isinstance(branch,ast.If) and not branch.orelse and len(branch.body)==1 and isinstance(branch.body[0],ast.Return)
    pred=branch.test
    assert isinstance(pred,ast.Compare) and len(pred.ops)==1 and isinstance(pred.ops[0],ast.Eq)
    assert ast.literal_eval(pred.comparators[0])==0
    reads=[n for n in ast.walk(branch) if isinstance(n,ast.Name) and n.id=='self']
    fields=[n for n in ast.walk(branch.body[0]) if isinstance(n,ast.Subscript) and region.attr(n.value,'self')]
    assert len(reads)==len(fields)==1 and fields[0].value.attr=='images' and isinstance(fields[0].ctx,ast.Load)
    return pred.left,fields[0].slice
class Planner:
    """Specialize the V3 SAF recorder's scalar-index rules to page-aligned whole rows.
    A row interval can travel as one contiguous segment. Unrecognized plans stop the run.
    """
    def __init__(self,obj):
        a=Analyzer(Inpaint.update)
        guard=DirectGuard(Inpaint.update,a)
        assert not guard.fallback and not region.effect_conflicts(a)
        self.plan=a.plan_src
        root=ast.parse(self.plan).body[0]
        params=[p.arg for p in root.args.args[1:]]
        assert params==['k','sweeps','backend']
        self.ops=[]
        for line in root.body:
            assert isinstance(line,(ast.Assign,ast.Expr))
            for c in ast.walk(line.value):
                if not isinstance(c,ast.Call) or not isinstance(c.func,ast.Attribute) or ast.unparse(c.func.value)!='_R': continue
                assert c.func.attr in ('rd','rec','ps','pa')
                if c.func.attr not in ('rd','rec'):continue
                sub=c.args[0]
                assert isinstance(sub,ast.Call) and ast.unparse(sub.func)=='_R.ps'
                field,idx=sub.args
                assert ast.unparse(field.func)=='_R.pa' and ast.unparse(field.args[0])=='_ROOT'
                assert ast.literal_eval(field.args[1])=='images' and isinstance(idx,ast.Name) and idx.id in params
                mode='r' if len(c.args)==1 else ast.literal_eval(c.args[1])
                assert mode in ('r','w','rw')
                self.ops.append((params.index(idx.id),mode))
        assert self.ops
        self.guard,self.index=parse_preview(Inpaint.preview)
        self.width=obj.images.strides[0]
        assert obj.images.ndim==2 and obj.images.dtype==np.float32 and obj.images.flags.c_contiguous and self.width%4096==0
        self.n=len(obj.images)
    def choose(self,k,t,period,sweeps,backend='fused'):
        args=(k,sweeps,backend)
        reads,writes=set(),set()
        for pos,mode in self.ops:
            row=args[pos]
            assert type(row) is int and 0<=row<self.n
            if 'r' in mode:reads.add(row)
            if 'w' in mode:writes.add(row)
        env={'k':k,'period':period,'t':t}
        due={region.key(self.index,env)} if region.integer_expr(self.guard,env)==0 else set()
        return reads,writes,due
if __name__=='__main__':
    raw=data()
    ob=Inpaint(raw[:16384].reshape(16,-1).astype(np.float32))
    a=Analyzer(Inpaint.update)
    print(a.plan_src,region.effect_conflicts(a))
    p=Planner(ob)
    print(p.ops,p.choose(1,3,4,16))
    set_num_threads(4)
    ob.images.reshape(-1,28,28)[:,6:22,6:22]=0.
    for code in ['fused','cuda','cpu','native']:
        for n in [32,32,32]:
            s=ns();v=solve(ob.images[0],n,code)
            print(code,(ns()-s)/1e6,hashlib.sha256(v).hexdigest()[:16],flush=True)
