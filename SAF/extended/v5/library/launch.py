import subprocess,sys
from pathlib import Path
import time
tasks=['0 20 22','156 25 26','78 27 28','39 29 30 --method SGDClassifier','39 31 23 --method MiniBatchKMeans']
children=[]
for i,params in enumerate(tasks):
    log=open(Path(__file__).parent/f'task{i}.log','w')
    p=subprocess.Popen([sys.executable,'-B','-u','meter.py',*params.split()],stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    children.append((p,log))
    time.sleep(.15)
for i,(p,l) in enumerate(children):
    p.wait();l.close()
    print(i,p.returncode,flush=True)
assert not any(p.returncode for p,l in children)
