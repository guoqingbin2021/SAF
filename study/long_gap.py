"""Secondary, longer interval. Uses source files from wheels. No historical imports."""
from pathlib import Path
import sys,hashlib,concurrent.futures
import get_old as g
import scope
D=g.D
versions=['1.0.2','0.19.3','1.9.3','0.13.5','2.8.8','3.6.7','3.5.3','1.23.5','1.5.3','2022.12.0','5.2.1','4.2.0','2022.12.1']
if __name__=='__main__':
    for k,v in zip(g.targets,versions):g.targets[k]=(g.targets[k][0],v)
    with concurrent.futures.ThreadPoolExecutor(5) as p:rows=list(p.map(g.get,g.targets))
    releases=[dict(zip('project package version wheel metadata url sha256'.split(),r)) for r in rows]
    scope.save('older_releases',releases)
    with concurrent.futures.ProcessPoolExecutor(5) as pool:
        a=list(pool.map(scope.run,[(r,g.OUT) for r in releases]))
    old=[r for _,l in a for r in l]
    scope.save('older',old);scope.save('longitudinal',scope.join([r for l,_ in a for r in l],old))

