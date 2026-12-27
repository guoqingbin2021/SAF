"""Exercise the actual worker and client through a lossless in-memory queue."""
from pathlib import Path
from queue import Queue
from threading import Thread
import sys,random,json,hashlib,csv,importlib.util,collections,subprocess
D=Path(__file__).resolve().parent;E=D.parent
def rev(x):return x[::-1]
def stride(x):return x[::-2]
def even(x):return x[::2]
def empty(x):return x[1:1]
def clipped(x):return x[99:-100:-3]
def invalid(x):return x[200]
def low(x):return x[-5]
def boolean(x):return x[True]
def zero(x):return x[::0]
def dynamic(x):return x[x[0]]
def proc(name):
    base={'original':D/'archive','fixed':E/'auto','cloud':E/'cloud/repaired','archive':E/'cloud/runtime'}[name]
    sys.path[:0]=[str(base),str(E/'flow')]
    import protocol as p,lower as l
    if name in ('fixed','original'):import online as o
    inputs=[[v] for v in json.loads((E/'cloud/runtime/inputs.json').read_text())]
    rows=[]
    for mod in ([p,o] if name in ('fixed','original') else [p]):
        mod.consumers[:]=[rev,stride,even,empty,clipped]
        def send(s,x):s[0].put(x);return 1
        def recv(s):return s[1].get(timeout=5),1
        mod.send=send;mod.recv=recv
        a,b=Queue(),Queue()
        th=Thread(target=mod.serve,args=((b,a),),daemon=True);th.start()
        arms=['Auto','Switch','All','Feedback','Cold'] if mod==p else ['Auto','Fast','Online']
        for seed in range(8401,8421):
            for cb,fn in enumerate(mod.consumers):
                for repeated in [False,True]:
                    rng=random.Random(seed);values={k:(i+1)*10 for i,k in enumerate('abcd')}
                    seq=[];obs={};resets={};blocks=[];ends=set();reference=values.copy();ans=[];checks={}
                    for j in range(4):
                        keys=list('abcd') if not repeated else list('abab')
                        if j:rng.shuffle(keys)
                        if j==2:resets[8]='b';reference['b']=values['b']+1234
                        y=[];op=j
                        for k in keys:
                            delta=rng.randrange(1,10) if j else 1
                            seq.append((k,delta));y.append(mod.ops[op](reference,k,delta))
                        ans.append(fn(y));end=len(seq)-1;obs[end]=(keys[-1],)
                        checks[end]=[reference[keys[-1]]];ends.add(end);blocks.append((op,cb,repeated))
                    work=values,seq,ends,obs,resets,blocks
                    oracle=(ans,checks,reference)
                    for arm in arms:
                        args=[]
                        if arm=='Online':args=[{(('builtins.dict',int(repeated),cb),u):i for i,u in enumerate(['Old','Auto'],1)}]
                        try:
                            mod.run((a,b),'builtins.dict',work,oracle,arm,*args)
                            ok=mid=last=1
                        except AssertionError as exc:
                            trace=exc.__traceback__
                            while trace.tb_next:trace=trace.tb_next
                            env=trace.tb_frame.f_locals
                            ok=int(env['ret']==ans);mid=int(env['inter']==checks);last=int(dict(env['obj'])==reference)
                            if name in ('fixed','cloud'):raise
                        rows.append([name,mod.__name__,seed,fn.__name__,int(repeated),arm,ok,mid,last])
        send((a,b),None);th.join(4);assert not th.is_alive()
        if name in ('fixed','cloud'):
            sent=[]
            mod.send=lambda *a:sent.append(a)
            for cb in (zero,invalid,dynamic,low,boolean):
                mod.consumers[1]=cb
                bad=list(work);bad[-1]=blocks[:3]+[(3,1,True)]
                for variant in arms+(['Hybrid'] if mod==p else []):
                    try:mod.run(None,'builtins.dict',bad,oracle,variant)
                    except (ValueError,TypeError):pass
                    else:raise RuntimeError('invalid consumer not refused')
                    assert not sent
    with (D/('order_'+name+'.csv')).open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('version engine seed consumer repeated arm result intermediate close'.split());w.writerows(rows)
    print(name,len(rows),sum(1-r[-3] for r in rows),sum(1-r[-2] for r in rows),sum(1-r[-1] for r in rows))
    if name=='archive':
        # Historical cloud inputs use the original four consumer codes.
        audits=[]
        for loc in ['near','far']:
            src=E/'cloud/results'/(loc+'-maps')/'sessions.csv'
            data=list(csv.DictReader(src.open()))
            for regime,lo in [('repeat',7101),('mixed',7201)]:
                for seed in range(lo,lo+20):
                    work=p.instance(p.f.task(inputs,seed)[0],seed,regime)
                    h=hashlib.sha256(json.dumps(work[1:],default=sorted).encode()).hexdigest()
                    assert {v['trace'] for v in data if v['regime']==regime and int(v['seed'])==seed}=={h}
                    _,seq,ends,watch,resets,blocks=work
                    dirty=set();seen=set();hits=kills=0
                    for j,batch in enumerate(p.f.blockify(seq,ends,len(seq))):
                        victim=resets.get(j*32);kills+=int(victim in dirty);dirty.discard(victim)
                        keys={k for k,d in batch};hits+=len(seen&keys);dirty.update(keys);seen.update(keys)
                        dirty.difference_update(watch[j*32+31])
                    audits.append([loc,seed,regime,h,hits,len(resets),kills])
        with (D/'legacy_traces.csv').open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow('site seed regime trace hits resets pending'.split());w.writerows(audits)
if __name__=='__main__':
    if len(sys.argv)>1:proc(sys.argv[1])
    else:
        for n in ('original','fixed','cloud','archive'):subprocess.run([sys.executable,'-B',__file__,n],check=True)
