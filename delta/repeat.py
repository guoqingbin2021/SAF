"""Additional within-repository timing check. Twenty sampled commits per held repo.
Chronological state reconstruction. Samples are nested, not independent projects."""
import history as h
from evolve import *
import csv,random,concurrent.futures as cf,warnings,gc
from collect import D
def worker(config):
    repo,base,part,head=config
    warnings.filterwarnings('ignore')
    _,tree,changes,raw=h.source(repo,base,head)
    defs={};byfile={}
    def ingest(batch):
        changed=set()
        for path,blob in batch.items():
            f=parse(path,raw[blob])[0] if blob!='0'*40 else {}
            prev=byfile.get(path,set())
            changed.update(k for k in prev|set(f) if k not in defs or k not in f or defs[k][0]!=f[k][0])
            for k in prev-set(f):del defs[k]
            defs.update(f);byfile[path]=set(f)
        return changed
    ingest(tree);state=cold(defs)
    pool=list(range(len(changes)));pick={}
    for i in range(4101,4121):
        idx=random.Random(repo+str(i)).choice(pool);pool.remove(idx);pick[idx]=i
    rows=[]
    for i,(parent,sha,files) in enumerate(changes):
        t=ns();modified=ingest(files);common=ns()-t
        ref=update('File',state,defs,modified,set(files))[0]
        if i in pick:
            for rep in range(3):
                arms=['Dependency','SAF','File'];random.Random(sha+str(rep)).shuffle(arms)
                for pos,arm in enumerate(arms):
                    gc.disable()
                    t=ns();a,b,c=update(arm,state,defs,modified,set(files));dur=ns()-t
                    gc.enable();assert a==ref
                    rows.append([repo,sha,pick[i],rep,pos,arm,dur,common,b,c])
        state=ref
    print(repo,len(rows),flush=True)
    return rows
if __name__=='__main__':
    jobs=[tuple(r) for r in list(csv.reader((D/'heads.csv').open()))[1:] if r[2]=='held']
    with cf.ProcessPoolExecutor(4) as pool:rows=list(pool.map(worker,jobs))
    with (D/'repeat.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('repo sha seed rep order arm ns parse_ns build link'.split())
        for v in rows:w.writerows(v)

