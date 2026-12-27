"""Twenty disjoint UCI blocks per dataset on a persistent connection.
Triplicate later cached plan runs plus an independent initial cold session.
"""
import sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'SAF/extended/v3/setup'))
import compare as c
import measure as m
from joint import make_session
def run(sock,ds,seed,length,rep):
    if rep==0:c.REUSE.clear()
    x=c.run(sock,ds,seed,length,rep)
    assert x['first_layout']==(rep==0)
    return x
if __name__=='__main__':
    m.PROTOCOLS=c.ROUTES
    m.run_session=run
    m.legacy.summary=c.summary
    m.hashes=c.hashes
    m.SEEDS=list(range(2001,2021))
    m.make_session=make_session
    # Fresh analysis once per input. Both dataset keys are populated again after
    # the last reset, via separate runs per dataset below.
    datasets=m.DATASETS
    for ds in datasets:
        c.REUSE.clear()
        m.DATASETS={ds:datasets[ds]}
        sys.argv=[sys.argv[0],'--calls','80','--repeats','4','--client','28','--worker','30','--out',str(D/(ds+'.json'))]
        m.main()
