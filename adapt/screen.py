"""All other installed distributions having a metadata file list. No measured source imports."""
from pathlib import Path
import sys,importlib.metadata as meta,re
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'guard'))
import projects as g
clean=lambda s:re.sub('[-_.]+','-',s).lower()
def select():
    exclude={clean(n) for n in g.P+['river','cachetools','networkx']}
    return sorted({clean(d.name) for d in meta.distributions() if d.name and d.files and clean(d.name) not in exclude})
if __name__=='__main__':
    if '--freeze' in sys.argv:
        (D/'panel.txt').write_text('\n'.join(select())+'\n')
    else:
        g.D=D
        g.P=(D/'panel.txt').read_text().splitlines()
        g.main()

