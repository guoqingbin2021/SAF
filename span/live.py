"""Secondary post-discovery run on all native successor inputs of all three
stale partial masks. Reorder the real snapshots, never manufacture fields."""
import sys,os,pickle,importlib,random,subprocess,hashlib,copy,json,csv,struct,inspect
from pathlib import Path
from time import perf_counter_ns as ns
from binding import summarize
D=Path(__file__).resolve().parent
HAND={'__hash__':'language modifier script territory variant','__str__':'language modifier script territory variant','_repr_args':'relative absolute'}
def target(m):
    mod,c,f=m.split('|')
    return getattr(importlib.import_module(mod),c),f
def evaluate(cls,f,data,kwargs):
    obj=object.__new__(cls)
    for k,v in data.items():object.__setattr__(obj,k,v)
    v=getattr(obj,f)(**kwargs)
    assert vars(obj)==data
    return v
def put(out,msg):
    data=pickle.dumps(msg,5);out.write(struct.pack('!I',len(data))+data);out.flush()
    return len(data)+4
def get(inp):
    n=struct.unpack('!I',inp.read(4))[0]
    return pickle.loads(inp.read(n)),n+4
def worker():
    while True:
        msg,_=get(sys.stdin.buffer)
        if msg is None:return
        m,rows,ids=msg;c,f=target(m)
        put(sys.stdout.buffer,[evaluate(c,f,*rows[i]) for i in ids])
def replay(data,previous,path):
    assert data
    with subprocess.Popen([sys.executable,'-B',__file__,'worker'],stdin=-1,stdout=-1) as child,open(path,'w',newline='') as file:
        w=csv.writer(file);w.writerow('method inputs seed rep rank arm stream ns up down frozen cold correct'.split())
        for m,samples in sorted(data.items()):
            c,f=target(m)
            def pred(keys):
                return [({k:v for k,v in raw.items() if keys is None or k in keys},kw) for raw,kw in samples]
            truth=[evaluate(c,f,*a) for a in copy.deepcopy(samples)]
            stale=0
            for a,v in zip(pred(previous[m]['mask']),truth):
                try:stale+=int(evaluate(c,f,*a)!=v)
                except AttributeError:stale+=1
            assert stale==len(samples)
            put(child.stdin,(m,samples,[0]));assert get(child.stdout)[0]==truth[:1]
            for seed in range(20601,20621):
                g=random.Random(seed);ids=[g.randrange(len(samples)) for _ in range(48)]
                digest=hashlib.sha256(bytes(ids)).hexdigest()
                for rep in range(2):
                    arms=['Local','Whole','Hand','Build','Saved'];g.shuffle(arms)
                    for rank,a in enumerate(arms):
                        sent=received=0;miss=a=='Build' or (a=='Saved' and seed==20601 and rep==0)
                        t=ns()
                        if a=='Local':vals=[evaluate(c,f,*samples[i]) for i in ids]
                        else:
                            if miss:
                                fields,_,wide,_=summarize(c,f)
                                if wide:raise ValueError('no projection')
                                if a=='Saved':stored=fields
                            elif a=='Saved':fields=stored
                            elif a=='Whole':fields=None
                            else:fields=HAND[f].split()
                            sent=put(child.stdin,(m,pred(fields),ids))
                            vals,received=get(child.stdout)
                        duration=ns()-t
                        assert vals==[truth[i] for i in ids]
                        w.writerow([m,len(samples),seed,rep,rank,a,digest,duration,sent,received,stale,int(miss),1])
        put(child.stdin,None);assert child.wait(12)==0
def main(root,tmp,out):
    tmp.mkdir(exist_ok=True,parents=True)
    source=(D.parent/'proof/third.py').read_text().replace('def capture(idx,j,out,old):','def capture(idx,j,out,old):\n    kept={}')
    source=source.replace("                row[4]='paired';", """                if row[7]=='match' and row[8] in ('exception','different') and j:
                    kept.setdefault(method,[]).append((data,args))
                row[4]='paired';""")
    source=source.replace('    return result\n','    from live import replay\n    if not result and j:replay(kept,previous,Path(out).with_suffix(".csv"))\n    return result\n')
    source=source.replace('D=Path(__file__).resolve().parent',"D=Path("+repr(str(D.parent/'proof'))+")")
    screen=tmp/'target.py';screen.write_text(source,encoding='utf8')
    lines=(D.parent/'proof/releases.txt').read_text().splitlines()
    for i,line in enumerate(lines):
        if not line.strip():continue
        p,a,b,_,_=line.split()
        if p not in ['babel','marshmallow']:continue
        folder=root/(p+'_'+b);dest=tmp/(p+'.json');old=tmp/(p+'prev.json')
        old.write_text(json.dumps(dict(book=json.load((D/'third/plans.json').open())[p][0])))
        env=dict(os.environ,PYTHONHASHSEED='21',PYTHONUTF8='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONPATH=os.pathsep.join([str(folder/'src'),str(folder),str(D),str(D.parent/'proof'),os.environ['PROOF_TEST_DEPS']]))
        q=subprocess.run([sys.executable,'-B',str(screen),'one',str(i),'1',str(dest),str(old)],cwd=folder,env=env,capture_output=True,timeout=240)
        if q.returncode:raise RuntimeError((q.stdout+q.stderr)[-950:])
        (out/(p+'.csv')).write_bytes(dest.with_suffix('.csv').read_bytes())
if __name__=='__main__':
    if sys.argv[1]=='worker':worker()
    else:main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]) if len(sys.argv)>3 else D)



