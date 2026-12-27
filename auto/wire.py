"""Fresh process test. Use only the temporary fixtures produced locally by capture.py."""
import sys,csv,pickle,json,hashlib,warnings,os,random,subprocess
from pathlib import Path
import observer as ob
D=ob.D;T=D.parent.parent/'local_only'
sys.path.insert(0,str(D.parent/'flow'))
from channel import channel,send,recv,ns
def worker(s):
    while True:
        msg,_=recv(s)
        if msg is None:return
        if msg[0]==0:
            try:
                cls,name,slots=pickle.loads(msg[1]);fn=getattr(cls,name)
                send(s,True)
            except Exception:send(s,False)
            continue
        _,data,args=msg
        try:
            original=pickle.loads(pickle.dumps(data,5))
            o=ob.create(cls,data,slots);v=fn(o,*args)
            post=ob.state(o,slots);ob.data(v);ob.data(post)
            # Both protocols use the same incremental reply.
            delta={k:w for k,w in post.items() if k not in original or not ob.same(original[k],w)}
            drop=tuple(original.keys()-post.keys())
            send(s,(True,v,delta,drop))
        except Exception as ex:send(s,(False,type(ex).__name__,{},()))
def project(d,args,tag,co,closure):
    subset=co if tag.startswith('direct') else closure if tag.startswith('closure') else d
    q={k:v for k,v in d.items() if k in subset}
    if tag.endswith('_keys'):
        ks={x for x in args if ob.atom(x)}
        if ks:q={k:{t:x for t,x in v.items() if t in ks} if type(v)==dict else v for k,v in q.items()}
    return q
def trial(s,arm,d,args,tag,co,closure,y,after):
    start=ns()
    q=d if arm=='Full' else project(d,args,tag,co,closure)
    n=send(s,(1,q,args));(flag,r,delta,drop),u=recv(s)
    post=d.copy()
    if flag:
        for k in drop:post.pop(k,None)
        for k,v in delta.items():
            if k in q and type(q[k])==dict and len(q[k])<len(d[k]) and type(v)==dict:
                a=d[k].copy()
                for t in q[k]:
                    if t not in v:a.pop(t,None)
                a.update(v);post[k]=a
            else:post[k]=v
    t=ns()-start
    ok='trap' if not flag else 'ok' if ob.same(y,r) and ob.same(post,after) else 'wrong'
    return [t,n,u,ok]
def job(pkg):
    root=D/'census'
    good=json.loads((root/(pkg+'_observed.json')).read_text())
    ctl=json.loads((root/(pkg+'_control.json')).read_text())['outcomes']
    actual=json.loads((T/(pkg+'_observed.json')).read_text())
    warnings.filterwarnings('ignore')

    examples=[]
    with (T/(pkg+'.local')).open('rb') as f:
        while True:
            try:item=pickle.load(f)
            except EOFError:break
            sig,test,h,cls,fn,co,closure,slots,pre,y,after,tag=item
            if good.get(test)==ctl.get(test)==actual.get(test)=='passed':examples.append(item)
    audit=[];rows=[]
    with channel(worker,cores=(16,26)) as s:
        for sig,test,h,cls,name,co,closure,slots,pre,y,after,tag in examples:
            d,args=pickle.loads(pre);q=project(d,args,tag,co,closure)
            head=[pkg,*sig,h,tag,int(not ob.same(d,after))]
            if not q or len(ob.dump(q))>=len(ob.dump(d)):
                audit.append(head+['skip']);continue
            send(s,(0,pickle.dumps((cls,name,slots),5)))
            if not recv(s)[0]:audit.append(head+['bind']);continue
            attempts=[]
            for rep in [-1,0,1,2]:
                arms=['Full','Partial'];random.Random(h+str(rep)).shuffle(arms)
                for i,a in enumerate(arms):
                    z=trial(s,a,d,args,tag,co,closure,y,after);attempts.append((a,z[3]))
                    if rep>=0:rows.append(head+[rep,i,a,*z])
            errs=sorted(set(a+'-'+k for a,k in attempts if k!='ok'))
            audit.append(head+['/'.join(errs) or 'ok'])
    print(pkg,len(rows),len(audit),flush=True)
    for key,data in [('audit',audit),('times',rows)]:
        with (T/(pkg+'_'+key+'.csv')).open('w',newline='',encoding='utf8') as fp:
            csv.writer(fp).writerows(data)
if __name__=='__main__':
    if len(sys.argv)>1:job(sys.argv[1])
    else:
        names=list(json.loads((D/'inventory.json').read_text()))
        for n in names:
            env=dict(os.environ,PYTHONHASHSEED='6100')
            if n=='gensim' and os.environ.get('SAF_GS'):env['PYTHONPATH']=env['SAF_GS']+os.pathsep+env.get('PYTHONPATH','')
            if (T/(n+'.local')).stat().st_size:
                subprocess.run([sys.executable,'-B',__file__,n],env=env,check=True)
        for key,fields in [('audit','result'),('times','rep order arm ns up down outcome')]:
            with (D/('wire_'+key+'.csv')).open('w',encoding='utf8',newline='') as fp:
                w=csv.writer(fp);w.writerow(('package file method line pre plan changed '+fields).split())
                for n in names:
                    if (T/(n+'.local')).stat().st_size:
                        with (T/(n+'_'+key+'.csv')).open(encoding='utf8') as f:w.writerows(csv.reader(f))


