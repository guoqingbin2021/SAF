"""Second replay, after inspecting dispatch failures. Descriptive, no timing claim."""
from wire import *
def bind(cls,name,sig):
    for parent in cls.__mro__:
        fn=vars(parent).get(name)
        code=getattr(fn,'__code__',None)
        if code is None:continue
        f,qual,line=sig
        if (code.co_qualname,code.co_firstlineno)==(qual,line) and code.co_filename.replace(chr(92),'/').lower().endswith('/'+f.lower()):
            return fn
    raise ValueError('unknown binding')
def server(s):
    while True:
        msg,_=recv(s)
        if msg is None:return
        if msg[0]==0:
            try:
                cls,name,slots,sig=pickle.loads(msg[1]);fn=bind(cls,name,sig)
                send(s,True)
            except Exception:send(s,False)
            continue
        _,data,args=msg
        try:
            original=pickle.loads(pickle.dumps(data,5))
            o=ob.create(cls,data,slots);v=fn(o,*args)
            post=ob.state(o,slots);ob.data(v);ob.data(post)
            delta={k:w for k,w in post.items() if k not in original or not ob.same(original[k],w)}
            send(s,(True,v,delta,tuple(original.keys()-post.keys())))
        except Exception as ex:send(s,(False,type(ex).__name__,{},()))
def check(pkg):
    with (D/'wire_audit.csv').open() as f:
        ids={(r['file'],r['method'],int(r['line']),r['pre']):r['result'] for r in csv.DictReader(f) if r['package']==pkg}
    warnings.filterwarnings('ignore')
    with (T/(pkg+'.local')).open('rb') as f,channel(server,cores=(16,26)) as s,(T/(pkg+'_owner.csv')).open('w',newline='') as out:
        w=csv.writer(out)
        while True:
            try:sig,test,h,cls,name,co,closure,slots,pre,y,after,tag=pickle.load(f)
            except EOFError:break
            prior=ids.get((*sig,h))
            if not prior or prior=='skip':continue
            d,args=pickle.loads(pre)
            send(s,(0,pickle.dumps((cls,name,slots,sig),5)))
            ok=recv(s)
            changed=int(getattr(cls,name,None)!=bind(cls,name,sig)) if ok else -1
            v=[trial(s,a,d,args,tag,co,closure,y,after)[3] for a in ['Full','Partial']] if ok else ['decline']*2
            # Retry from untouched client state only on explicit worker exception.
            retry=trial(s,'Full',d,args,tag,co,closure,y,after)[3] if v[1]=='trap' else '-'
            w.writerow([pkg,*sig,h,prior,changed,*v,retry])
    print(pkg,len(ids),flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:check(sys.argv[1])
    else:
        with (D/'owner.csv').open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow('package file method line pre prior rebind full partial retry'.split())
            for pkg in json.loads((D/'inventory.json').read_text()):
                if not (T/(pkg+'.local')).stat().st_size:continue
                env=dict(os.environ,PYTHONHASHSEED='6100')
                if pkg=='gensim' and os.environ.get('SAF_GS'):env['PYTHONPATH']=env['SAF_GS']+os.pathsep+env.get('PYTHONPATH','')
                subprocess.run([sys.executable,'-B',__file__,pkg],env=env,check=True)
                with (T/(pkg+'_owner.csv')).open() as h:w.writerows(csv.reader(h))
                fp.flush()

