"""Post-audit cost on the fixed cross-process corpus, conditional on audit survival.
The supplied mask has an exact field list for the current layout. No timings
are used to pick either the surviving rows or the sampled snapshots.
"""
from wire import *
from collections import defaultdict
original_project=project
def build(d,tag,co,closure):
    allowed=co if tag.startswith('direct') else closure if tag.startswith('closure') else d
    return tuple(k for k in d if k in allowed),tag.endswith('_keys')
def select(d,args,tag,co,closure):
    arm,schema,mask,original=tag
    if arm=='Generic':return original_project(d,args,original,co,closure)
    if arm=='Bound' and schema!=tuple(d):mask=build(d,original,co,closure)
    names,cut=mask
    q={k:d[k] for k in names}
    if cut:
        ks={x for x in args if ob.atom(x)}
        if ks:q={k:{t:x for t,x in v.items() if t in ks} if type(v)==dict else v for k,v in q.items()}
    return q
def job(pkg):
    with (D/'wire_audit.csv').open(encoding='utf8') as f:
        rows=[t for t in csv.DictReader(f) if t['package']==pkg]
    def identity(r):return r['file'],r['method'],int(r['line'])
    failed={identity(t) for t in rows if t['result'] not in ('skip','ok')}
    keep={(*identity(t),t['pre']) for t in rows if t['result']=='ok' and identity(t) not in failed}
    by=defaultdict(list)
    with (T/(pkg+'.local')).open('rb') as f:
        while True:
            try:item=pickle.load(f)
            except EOFError:break
            if (*item[0],item[2]) in keep:by[item[0]].append(item)
    assert sum(map(len,by.values()))==len(keep)
    warnings.filterwarnings('ignore')
    import wire
    wire.project=select
    with channel(worker,cores=(16,26)) as s,(T/(pkg+'_panels.csv')).open('w',encoding='utf8',newline='') as fp:
        w=csv.writer(fp)
        for seed in range(6701,6721):
            rng=random.Random(str((pkg,seed)))
            keys=list(sorted(by));rng.shuffle(keys)
            for sig in keys:
                _,test,h,cls,name,co,closure,slots,pre,y,after,tag=rng.choice(by[sig])
                d,args=pickle.loads(pre)
                schema=tuple(d);mask=build(d,tag,co,closure)
                send(s,(0,pickle.dumps((cls,name,slots),5)))
                assert recv(s)
                for rep in [-1,0,1,2]:
                    arms=['Full','Bound','Supplied','Generic'];rng.shuffle(arms)
                    for i,a in enumerate(arms):
                        t,n,u,k=trial(s,a,d,args,(a,schema,mask,tag),co,closure,y,after)
                        if rep>=0 or k!='ok':w.writerow([pkg,*sig,h,seed,rep,i,a,t,n,u,k])
    print(pkg,len(by),flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:job(sys.argv[1])
    else:
        names=list(json.loads((D/'inventory.json').read_text()))
        with (D/'panels.csv').open('w',newline='',encoding='utf8') as fp:
            w=csv.writer(fp);w.writerow('package file method line pre seed rep order arm ns up down result'.split())
            for n in names:
                env=dict(os.environ,PYTHONHASHSEED='6100')
                if n=='gensim' and os.environ.get('SAF_GS'):env['PYTHONPATH']=env['SAF_GS']+os.pathsep+env.get('PYTHONPATH','')
                if (T/(n+'.local')).stat().st_size:
                    subprocess.run([sys.executable,'-B',__file__,n],env=env,check=True)
                    with (T/(n+'_panels.csv')).open(encoding='utf8') as f:w.writerows(csv.reader(f))
                    fp.flush()

