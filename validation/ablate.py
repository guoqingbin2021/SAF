"""Deterministic paired replay on the held snapshots. Only use trusted local capture output."""
import sys,os,csv,json,pickle,ast,inspect,textwrap,hashlib,warnings,subprocess,random
from pathlib import Path
D=Path(__file__).resolve().parent;E=D.parent
sys.path.insert(0,str(E/'auto'))
import wire as w,observer as ob
import numpy as np
def rows(q,fn,args,unit):
    tree=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
    bind=dict(zip((x.arg for x in tree.args.args[1:]),args))
    pieces={}
    for sub in ast.walk(tree):
        if not isinstance(sub,ast.Subscript) or not isinstance(sub.ctx,ast.Load):continue
        v=sub.value
        if not (isinstance(v,ast.Attribute) and ast.unparse(v.value)=='self' and isinstance(sub.slice,ast.Name)):continue
        a=q.get(v.attr);idx=bind.get(sub.slice.id)
        if type(idx) is not int or type(a) is not np.ndarray or not a.ndim or not a.flags.c_contiguous or not -len(a)<=idx<len(a) or not a.nbytes:continue
        stride=a.nbytes//len(a);lo=(idx%len(a))*stride
        pieces.setdefault(v.attr,set()).update(range(lo//unit,(lo+stride-1)//unit+1))
    pack={}
    for name,blocks in pieces.items():
        a=q[name];buf=a.tobytes()
        pack[name]=(a.shape,a.dtype.str,[(i*unit,buf[i*unit:(i+1)*unit]) for i in sorted(blocks)])
    return pack
def worker(s):
    while True:
        msg,_=w.recv(s)
        if msg is None:return
        if msg[0]==0:
            try:cls,name,slots=pickle.loads(msg[1]);fn=getattr(cls,name);w.send(s,True)
            except Exception:w.send(s,False)
            continue
        _,q,args,pack,full=msg
        try:
            for k,(shape,tp,v) in pack.items():
                a=np.full(shape,0,dtype=tp)
                for pos,b in v:a.view('u1').reshape(-1)[pos:pos+len(b)]=np.frombuffer(b,'u1')
                q[k]=a
            old=pickle.loads(pickle.dumps(q,5))
            obj=ob.create(cls,q,slots);y=fn(obj,*args);post=ob.state(obj,slots)
            ob.data(y);ob.data(post)
            if any(k not in post or not ob.same(post[k],old[k]) for k in pack):raise ValueError('projected write')
            delta={k:v for k,v in post.items() if full or k not in old or not ob.same(old[k],v)}
            w.send(s,('ok',y,delta,tuple(old.keys()-post.keys())))
        except Exception as ex:w.send(s,('trap',None,{},()))
def run(s,d,args,y,after,q,packed,full):
    up=w.send(s,(1,{k:v for k,v in q.items() if k not in packed},args,packed,full))
    (status,val,patch,delete),down=w.recv(s)
    post=d.copy()
    if status=='ok':
        for k in delete:post.pop(k,None)
        for k,v in patch.items():
            if k in q and type(q[k])==dict and len(q[k])<len(d[k]) and type(v)==dict:
                merged=d[k].copy()
                for i in q[k]:
                    if i not in v:merged.pop(i,None)
                merged.update(v);post[k]=merged
            else:post[k]=v
        if not (ob.same(y,val) and ob.same(after,post)):status='wrong'
    return status,up,down
def trial(pkg):
    T=Path(os.environ.get('SAF_CAPTURE',E.parent/'local_only'))
    ctl=json.loads((E/'auto/census'/(pkg+'_control.json')).read_text())['outcomes']
    good=json.loads((E/'auto/census'/(pkg+'_observed.json')).read_text())
    actual=json.loads((T/(pkg+'_observed.json')).read_text())
    warnings.filterwarnings('ignore')
    with (T/(pkg+'.local')).open('rb') as fp,w.channel(worker,cores=(24,26)) as s,(D/('paired_'+pkg+'.csv')).open('w',newline='',encoding='utf8') as out:
        writer=csv.writer(out)
        while True:
            try:item=pickle.load(fp)
            except EOFError:break
            sig,test,h,cls,name,co,closure,slots,pre,y,after,tag=item
            if not good.get(test)==ctl.get(test)==actual.get(test)=='passed':continue
            d,args=pickle.loads(pre)
            w.send(s,(0,pickle.dumps((cls,name,slots),5)))
            bound=w.recv(s)[0]
            for kind in ('full','direct','closure','direct_keys','closure_keys','all_keys','selected','whole','array','page'):
                q=w.project(d,args,tag if kind in ('selected','whole') else 'closure' if kind in ('array','page') else kind,co,closure)
                packed={}
                if kind in ('array','page'):
                    try:packed=rows(q,getattr(cls,name),args,1 if kind=='array' else 4096)
                    except Exception:pass
                    if not packed:
                        writer.writerow([pkg,*sig,h,kind,'ineligible',0,0]);continue
                if not bound or not q:status,n,u='refused',0,0
                else:status,n,u=run(s,d,args,y,after,q,packed,kind=='whole')
                writer.writerow([pkg,*sig,h,kind,status,n,u])
if __name__=='__main__':
    if len(sys.argv)>1:trial(sys.argv[1])
    else:
        with (D/'replay.csv').open('wb') as dest:
            dest.write(b'package,file,method,line,pre,arm,status,up,down\n')
            for pkg in json.loads((E/'auto/inventory.json').read_text()):
                T=Path(os.environ.get('SAF_CAPTURE',E.parent/'local_only'))
                if not (T/(pkg+'.local')).stat().st_size:continue
                env=dict(os.environ,PYTHONHASHSEED='6100')
                if pkg=='gensim' and env.get('SAF_GS'):env['PYTHONPATH']=env['SAF_GS']+os.pathsep+env.get('PYTHONPATH','')
                subprocess.run([sys.executable,'-B',__file__,pkg],env=env,check=True)
                t=D/('paired_'+pkg+'.csv');dest.write(t.read_bytes());dest.flush()
                print(pkg,t.stat().st_size,flush=True)
