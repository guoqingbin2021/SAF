"""Follow-up after the 18 workloads. Force neither invalidations nor mode changes."""
from pathlib import Path
import csv,random,hashlib,pickle,sys
from repeat import l,profile,channel,worker,D
arms=['Scout','ScoutUp','Keys','Closure','HandFree','Free','FreeReply','Budget','Local']
def run(part):
    app='MultinomialNB'
    messages=l.corpus()
    counts={}
    for x,y in messages[:1000]:counts.update(x)
    with channel(worker,cores=(1+4*part,3+4*part)) as s,(D/f'second{part}.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('seed width share phase digest arm batch ns up down bind kind decision barrier check transit full switch promote open loss keys upload reads resets carry wide reply_flip mode_ns returns observations close'.split())
        for seed in range(14801+part,14821,4):
            bank={};tasks=[(n,q,v) for n in [64,256] for q in [40,70,95] for v in ('steady','expand','contract')]
            random.Random(seed).shuffle(tasks)
            for n,q,phase in tasks:
                rng=random.Random(seed);keys=rng.sample(list(counts),n);obj=l.make(app)
                for a in (True,False):obj.learn_one({k:counts[k] for k in keys},a)
                initial=pickle.dumps(obj,5);work=[]
                for i in range(512):
                    duty=20 if (phase=='expand' and i<256) or (phase=='contract' and i>=256) else q
                    active=keys[:n*duty//100]
                    x={k:counts[k] for k in rng.sample(active,min(32,len(active)))}
                    work.append(((x,rng.choice([True,False])),False,False,False,4))
                sig=hashlib.sha256(pickle.dumps(work,5)).hexdigest()
                base=profile(s,app,pickle.loads(initial),work,'Local')
                methods=arms.copy();rng.shuffle(methods)
                for m in methods:
                    z=profile(s,app,pickle.loads(initial),work,m,base,bank)
                    w.writerows([[seed,n,q,phase,sig,m,*v] for v in z])
            print(seed,flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:run(int(sys.argv[1]))
    else:
        import subprocess
        jobs=[subprocess.Popen([sys.executable,'-B',__file__,str(i)]) for i in range(4)]
        assert all(j.wait()==0 for j in jobs)
        with (D/'seconds.csv').open('wb') as f:
            for j in range(4):f.writelines((D/f'second{j}.csv').read_bytes().splitlines(keepends=True)[int(j>0):])

