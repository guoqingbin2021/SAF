"""Use fresh Windows processes and the same CPU pair for each method."""
import subprocess,sys
from pathlib import Path
H=Path(__file__).resolve().parent
assign=[['SGDClassifier','29','30'],['MiniBatchKMeans','31','23']]
pilot='--pilot' in sys.argv
for units in (['0'] if pilot else ['0','39']):
    children=[]
    for method,a,b in assign:
        path=H/f'clock-{method}-{units}.log'
        log=path.open('w')
        p=subprocess.Popen([sys.executable,'-B','-u','clock6.py',method,units,a,b]+(['--pilot'] if pilot else []),
                     cwd=H,stdout=log,stderr=subprocess.STDOUT,
                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        children.append((p,log))
    rc=[]
    for p,log in children:
        rc.append(p.wait());log.close()
        if rc[-1]:print(Path(log.name).read_text()[-1800:])
        print(log.name,rc[-1],flush=True)
    assert rc==[0,0]
