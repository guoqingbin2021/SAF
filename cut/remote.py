"""New test grid. The driver supplies API inputs and versions but the Auto arm
does not receive the manual counter observation keys."""
from engine import *
import engine as E,copy
def checked(s,app,kind,obj,work,cap,layouts):
    arg=copy.deepcopy(obj)
    if kind in ('Auto','Fresh','Separate','Field'):
        work=[(j,x,p,None,f) for j,x,p,k,f in work]
    return session(s,app,kind,arg,work,cap,layouts)
def truth(app,initial,work):
    state=copy.deepcopy(initial);returns=[];obs=[]
    for j,calls,patch,who,_ in work:
        for k,z in patch.items():state[k].update(z)
        returns.extend(invoke(app,j,state,calls))
        if who is not None:obs.append(state[who]['count'])
    return returns,obs,snapshot(state)
def windows(s,out,pilot):
    panel={**dict.fromkeys(apps), "Sparse":network["Sparse"]}
    with (out/'sessions.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('app seed trial rank arm'.split()+columns+' returns observe state input'.split())
        for seed in ([23000] if pilot else range(23101,23121)):
            for app,config in panel.items():
                obj,work,cap,layouts=generate(app,seed,config)
                token=digest(work)[:16];ref=truth(app,obj,work)
                for rep in range(2):
                    order=arms.copy();random.Random(str((seed,app,rep))).shuffle(order)
                    for rank,arm in enumerate(order):
                        observed,res=checked(s,app,arm,obj,work,cap,layouts)
                        assert observed==ref,(app,arm,seed,rep,[x==y for x,y in zip(observed,ref)])
                        w.writerow([app,seed,rep,rank,arm,*res,1,1,1,token])
            fp.flush();print(seed,flush=True)
def lifetime(s,out,pilot):
    # No shared analysis across seed streams. Source switches inside each
    # session. Each API has two immutable releases, first encountered cold.
    with (out/'life.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('app seed i rank arm ns plan up down parsed visits input ok'.split())
        for seed in ([23000] if pilot else range(23301,23321)):
            for app in ['Retry','Specifier','Choice']:
                leases.clear()
                for i in range(1,5 if pilot else 513):
                    key=seed*1000+i;obj,work,cap,layouts=generate(app,key,None);ref=truth(app,obj,work)
                    tok=digest(work)[:16]
                    order=['Auto','Hand','Row','Ready']
                    random.Random(str((seed,app,i))).shuffle(order)
                    for rank,arm in enumerate(order):
                        observed,res=checked(s,app,arm,obj,work,cap,layouts)
                        assert observed==ref
                        w.writerow([app,seed,i,rank,arm,res[0],res[3],res[1],res[2],res[-2],res[-1],tok,1])
            fp.flush();print('life',seed,flush=True)
def main():
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--out',required=True);p.add_argument('--peer',default='loop')
    p.add_argument('--pilot',action='store_true');p.add_argument('--life',action='store_true')
    a=p.parse_args();out=Path(a.out);out.mkdir(exist_ok=True,parents=True)
    cmd=[sys.executable,'-B',E.__file__] if a.peer=='loop' else ['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-F','../.ssh/bench',a.peer]
    with subprocess.Popen(cmd,stdin=-1,stdout=-1) as s:
        r=[]
        for i in range(13):
            t=ns();write(s.stdin,b'1');assert pickle.loads(read(s.stdout)[0])==1;r.append(ns()-t)
        write(s.stdin,'machine');remote=pickle.loads(read(s.stdout)[0])
        meta=dict(host=calibrate(),worker=remote,peer=a.peer,rtt=r[1:],complete=False)
        filename=out/('life.json' if a.life else 'run.json')
        filename.write_text(json.dumps(meta))
        (lifetime if a.life else windows)(s,out,a.pilot)
        write(s.stdin,None);assert s.wait(12)==0
        meta['complete']=True;filename.write_text(json.dumps(meta))
if __name__=='__main__':main()
