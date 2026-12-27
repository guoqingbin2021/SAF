"""Materialize an isolated CPU-only runner, off the Auto release."""
import hashlib,shutil,sys,pathlib,zipfile,json,re
from pathlib import Path
D=Path(__file__).resolve().parent;E=D.parent
T=Path(sys.argv[1]).resolve();T.mkdir(exist_ok=True,parents=True)
def copy(rel):
    f=E/rel
    shutil.copyfile(f,T/f.name)
def write(name,src):(T/name).write_text(src,encoding='utf8')
for f in ['SAF/extended/oracle/direct_guard.py','SAF/footprint.py','SAF/runtime.py','SAF/extended/v3/correct/region.py','validation/archive/lower.py','cloud/runner.py','cloud/channel.py']:
    copy(f)
k=(E/'SAF/extended/v4/heavy/kernel.py').read_text()
h="""import numpy as np,ast,hashlib,pathlib
from numba import njit,prange,set_num_threads
import region
from footprint import Analyzer
from direct_guard import DirectGuard
"""
write('cpu.py',h+k[k.index('SHA='):k.index('def data()')]+k[k.index('@njit'):k.index('_cuda=None')]+'''
def solve(row,n,backend):
    assert backend=="native"
    return native(row.reshape(-1,784),n).reshape(-1)
'''+k[k.index('class Inpaint'):k.index("if __name__")])
p=(E/'validation/archive/protocol.py').read_text()
p=p[:p.index('def main():')].replace('import channel,send','import send').replace("sys.path[:0]=", "# local modules only, ")
write('protocol.py',p)
f=(E/'flow/fusion.py').read_text()
write('fusion.py',f[:f.index('def serve(')]+f[f.index('def task('):f.index('def reference(')])
a=E/'SAF/extended/realworld/workloads/data/optdigits.zip'
assert hashlib.sha256(a.read_bytes()).hexdigest()=='0d7b054fea010270e9b3f06411c654c5e59547732ad626381980baffe0a23fb0'
with zipfile.ZipFile(a) as z:
    c=[list(map(int,r.split(','))) for r in z.read('optdigits.tra').decode().splitlines() if r]
    assert len(c)==3823
    # The original fusion.task consumes only the sum of each row, including its label.
    values=[sum(row) for row in sorted(c,key=lambda t:sum(t[:64]))]
    write('inputs.json',json.dumps(values,separators=(',',':')))
write('requirements.txt','''numpy==1.26.4
numba==0.59.1
msgpack==1.0.8
bidict==0.23.1
munch==4.0.0
addict==2.4.0
dotmap==1.3.30
python-box==7.3.2
''')
fs=[p for p in T.iterdir() if p.is_file() and (p.suffix=='.py' or p.name in ('inputs.json','requirements.txt'))]
write('manifest.json',json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(fs)},indent=1))
print(len(fs),'files, excluding restricted or live inputs and environment files')

