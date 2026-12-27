"""Paired one-change siblings. Business code is common. Blank areas of the
remote initial state are zero. Results outside a correct arm are diagnostics."""
from policies import *
from bridge import np,F,OPS
from pathlib import Path
import sys,ast,tempfile,importlib.util,inspect,copy,random,tokenize,io,csv,concurrent.futures,psutil
D=Path(__file__).resolve().parent
edits={
'base':('',''),
'flip':('group, start, stop','group, stop, start'),
'read':('return prediction','return (prediction + int(self.extra[group])) % 10'),
'write':('return prediction','self.extra[group] += 1\n        return prediction'),
'equal':('if prediction != target:', 'if prediction == target:'),
'less':('if prediction != target:', 'if prediction < target:'),
'ge':('if prediction != target:', 'if prediction >= target:'),
'swap':('return self.errors[group], self.seen[group]','return self.seen[group], self.errors[group]'),
'one':('return self.errors[group], self.seen[group]','return (self.errors[group],)'),
'reset1':('        self.seen[previous] = 0',''),
'reset2':('        self.errors[previous] = 0',''),
'neutral':('self.seen[group] += 1','self.seen[group] += 2'),
'unsupported':('if prediction != target:', 'if prediction != target and group > 0:')}
def module(folder):
    code='from application import NearestNeighbors\n'
    for n,(old,new) in edits.items():
        text=inspect.getsource(j.Triage)
        assert not old or text.count(old)==1
        code+='\n'+text.replace('class Triage:',f'class M_{n}:').replace(old,new)+'\n'
    f=Path(folder)/'fixtures.py';f.write_text(code,encoding='utf8')
    spec=importlib.util.spec_from_file_location('fixtures',f)
    mod=importlib.util.module_from_spec(spec);sys.modules['fixtures']=mod
    spec.loader.exec_module(mod)
    return mod
def toks(s):return [z.string for z in tokenize.generate_tokens(io.StringIO(s).readline) if z.type not in {tokenize.ENCODING,tokenize.ENDMARKER,tokenize.NEWLINE,tokenize.NL,tokenize.DEDENT,tokenize.INDENT,tokenize.COMMENT}]
def dist(a,b):
    v=list(range(len(b)+1))
    for i,c in enumerate(a):
        nxt=[i+1]
        for k,q in enumerate(b):nxt.append(min(nxt[-1]+1,v[k+1]+1,v[k]+int(c!=q)))
        v=nxt
    return v[-1]
def evaluate(params):
    s,n=params
    cls=getattr(mod,'M_'+n)
    raw,events=b.windows(s)
    if n=='flip':events=[(q,e,(*a[:3],a[4],a[3]),r) for q,e,a,r in events]
    o=cls();vars(o).update(vars(raw));o.extra=np.full(32,3,dtype=np.int64)
    oracle=copy.deepcopy(o)
    results=[]
    for event in events:
        a=j.activate(oracle,event);y=oracle.query(*a)
        results.append((y,oracle.notify(y,a[1],a[2]),[getattr(oracle,f).copy() for f in F+('extra',)]))
    rows=[]
    arms=['Auto','Full','Stale','Updated'] if n!='unsupported' else ['Auto','Full','Stale']
    if n=='base':arms+=['Explicit']
    for arm in arms:
        client=copy.deepcopy(o);worker=copy.deepcopy(o)
        for z in vars(worker).values():z.fill(0)
        result=dict(seed=s,version=n,arm=arm,status='',checks=0,wrong_return=0,wrong_observation=0,wrong_state=0,closed=0)
        rows.append(result)
        if arm=='Full':
            # Fallback always performs the unmodified reference method locally.
            # Full here is the conservative all-state reference, no sparse writes.
            import pickle
            for i,e in enumerate(events):
                a=j.activate(client,e)
                remote=pickle.loads(pickle.dumps(vars(client),protocol=5));vars(worker).update(remote)
                y=worker.query(*a);vars(client).update(pickle.loads(pickle.dumps(vars(worker),protocol=5)))
                assert results[i][0:2]==(y,client.notify(y,a[1],a[2]))
                assert j.full(client)==j.full(worker)
                assert all(np.array_equal(getattr(client,f),g) for f,g in zip(F+('extra',),results[i][2]))
            result.update(status='ok',checks=len(events),closed=int(j.full(client)==j.full(oracle)))
            continue
        if arm=='Auto':
            try:select,rule,reset=auto(cls,o)
            except ValueError:
                if n!='unsupported':raise
                result['status']='refused';continue
        elif arm=='Explicit':select,rule,reset=explicit(o)
        else:select,rule,reset=compact(o,*policy(n if arm=='Updated' else 'base'))
        lay=t.Layout(t.schema(o));v=t.bind(client,lay);w=t.bind(worker,lay)
        pending=set()
        for i,e in enumerate(events):
            a=j.activate(client,e)
            if e[3]!=None:
                for f in reset:pending.discard((f,e[3]))
            pages,writes=select(client,a,lay)
            fields={lay.keys[pid][0] for pid in pages}
            # Copy each selected page and merge all still-owned cells.
            hist={(f,k):getattr(worker,f)[k] for f,k in pending if f in fields}
            for pid in pages:w[pid][:]=v[pid]
            for (f,k),val in hist.items():getattr(worker,f)[k]=val
            y=worker.query(*a);pending.update(writes)
            op,idx,slots=rule
            obsargs=(y,a[1],a[2])
            if i==len(events)-1:due=pending.copy()
            elif OPS[op](*(obsargs[k] for k in idx)):due=pending.intersection((f,obsargs[z]) for f,z in slots)
            else:due=set()
            for f,k in due:getattr(client,f)[k]=getattr(worker,f)[k]
            pending.difference_update(due)
            obs=client.notify(*obsargs)
            expect,notice,states=results[i]
            result['wrong_return']+=int(y!=expect)
            result['wrong_observation']+=int(notice!=obs)
            bad=False
            for f,state in zip(F+('extra',),states):
                x=getattr(client,f).copy()
                for g,k in pending:
                    if g==f:x[k]=getattr(worker,f)[k]
                bad|=not np.array_equal(x,state)
            result['wrong_state']+=int(bad);result['checks']+=1
        result['closed']=int(j.full(client)==j.full(oracle))
        result['status']='ok' if result['closed'] and sum(result[k] for k in ('wrong_return','wrong_observation','wrong_state'))==0 else 'mismatch'
        if arm not in ['Stale']:assert result['status']=='ok',result
    return rows
def init(folder):
    global mod
    psutil.Process().cpu_affinity([0,2,4,6,8,10,16,18])
    p=Path(folder)
    local=tempfile.TemporaryDirectory(dir=p)
    global keep
    keep=local
    mod=module(local.name)
    j.hot()
def main():
    with (D/'edits.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('version declaration token_count edits slots'.split())
        for name in edits:
            if name=='unsupported':continue
            q=declaration(name)
            w.writerow([name,q,len(toks(q)),dist(toks(declaration('base')),toks(q)),sum(a!=b for a,b in zip(policy('base'),policy(name)))])
        w.writerow(['Auto','auto(cls,o)',len(toks('auto(cls,o)')),0,0])
        w.writerow(['Explicit',inspect.getsource(explicit),len(toks(inspect.getsource(explicit))),'',''])
    with tempfile.TemporaryDirectory() as folder, (D/'maintenance.csv').open('w',newline='') as f:
        with concurrent.futures.ProcessPoolExecutor(6,initializer=init,initargs=(folder,)) as pool:
            result=None
            for rows in pool.map(evaluate,[(s,n) for n in edits for s in range(3101,3121)]):
                if result is None:result=csv.DictWriter(f,fieldnames=list(rows[0]));result.writeheader()
                result.writerows(rows);f.flush()
            print('Complete')
if __name__=='__main__':main()

