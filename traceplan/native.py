"""Paired native calls. State omission assay on original classes, not a socket transport."""
import os,sys,ast,json,inspect,types,subprocess,csv,random,hashlib,textwrap,struct,enum
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parent
jobs=json.loads((D/'selected.json').read_text())
def fixture(r,s):
    p=r['project'];f=r['fn'];cls=r['cls']
    args={};views=[]
    if p=='click':
        import click
        ctx=click.Context(click.Command('cli'+s))
        if cls=='Option':
            obj=click.Option(['--x'+s],default=s,help=s)
            args=dict(ctx=ctx,opts={})
        if cls=='Command':
            obj=click.Command('group'+s,help='help'+s)
            formatter=ctx.make_formatter();args=dict(ctx=ctx,formatter=formatter)
            views=[formatter.getvalue]
        if cls=='Argument':
            obj=click.Argument(['arg'+s]);args=dict(ctx=ctx)
        if cls=='Choice':
            obj=click.Choice([s,'y']);args=dict(value=s,param=click.Argument(['arg']),ctx=ctx,choice=s)
    elif p=='packaging':
        from packaging.specifiers import Specifier
        obj=Specifier('>='+s+'.1');args=dict(other=Specifier('>'+s+'.2'))
    elif p=='jinja':
        from jinja2 import Environment
        obj=Environment().from_string('value').new_context({'a':s});args=dict(key='a')
    elif p=='tornado':
        from tornado.httputil import HTTPHeaders
        obj=HTTPHeaders({'X-A':s});args=dict(name='X-B',value=s,line='X-B: '+s)
    elif p=='urllib3':
        from urllib3.util.retry import Retry
        obj=Retry(total=int(s)%10+1);args=dict(retry_after=s,response=types.SimpleNamespace(headers={'Retry-After':s}))
    elif p=='werkzeug':
        from werkzeug.datastructures import Headers
        obj=Headers([('X-A',s),('X-B','beta')])
    elif p=='pluggy':
        from pluggy import Result
        obj=Result(s,None);args=dict(result='new'+s)
    elif p=='rich':
        from rich.prompt import PromptBase
        obj=PromptBase('choose',choices=[s,'alt']);args=dict(value=s,response=s)
    assert type(obj).__name__==cls
    assert Path(inspect.getfile(type(obj))).resolve().is_relative_to(Path.cwd())
    return obj,args,views
def token(x,seen=None):
    if seen is None:seen={}
    t=type(x);tag=t.__module__+'.'+t.__qualname__
    if t in (int,str,bool,bytes,type(None)) or x is NotImplemented:return tag,x
    if t==float:return tag,struct.pack('!d',x)
    if isinstance(x,enum.Enum):return tag,x.name
    if inspect.isroutine(x) or isinstance(x,type):return tag,x.__module__,x.__qualname__
    if t==tuple:return tag,tuple(token(a,seen) for a in x)
    if t in (frozenset,set):
        if t is set:
            if id(x) in seen:return 'ref',seen[id(x)]
            seen[id(x)]=len(seen)
        if any(type(a) not in (str,int,bytes,bool) for a in x):raise ValueError('opaque set member')
        return tag,tuple(sorted([token(a) for a in x],key=repr))
    if id(x) in seen:return 'ref',seen[id(x)]
    seen[id(x)]=len(seen)
    if isinstance(x,dict):return tag,tuple((token(k,seen),token(v,seen)) for k,v in x.items())
    if t is __import__("collections").deque:return tag,x.maxlen,tuple(token(a,seen) for a in x)
    if isinstance(x,list):return tag,tuple(token(a,seen) for a in x)
    if t is object or t is types.ModuleType or inspect.isgenerator(x):raise ValueError('opaque')
    v=contents(x)
    if not v and not hasattr(x,'__dict__'):raise ValueError('native:'+tag)
    return tag,tuple((k,token(a,seen)) for k,a in v.items())
def contents(o):
    v=dict(vars(o)) if hasattr(o,'__dict__') else {}
    for cls in type(o).__mro__:
        for k,d in vars(cls).items():
            if isinstance(d,types.MemberDescriptorType) and hasattr(o,k):v[k]=getattr(o,k)
    return v
def plan(c,entry):
    q=[entry];pieces={};fields=set()
    while q:
        n=q.pop()
        if n in pieces:continue
        fn=inspect.getattr_static(c,n)
        if isinstance(fn,property):fn=fn.fget
        node=ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
        pieces[n]=ast.unparse(node)
        for x in ast.walk(node):
            if isinstance(x,ast.Attribute) and isinstance(x.value,ast.Name) and x.value.id=='self':
                ref=inspect.getattr_static(c,x.attr,None)
                if inspect.isfunction(ref) or isinstance(ref,property):q.append(x.attr)
                else:fields.add(x.attr)
    return sorted(fields),pieces
def call(r,s,mask):
    obj,kw,views=fixture(r,s);f=r['fn'];attrs=contents(obj)
    if mask is not None:
        for n in attrs:
            if n not in mask:object.__delattr__(obj,n)
    method=getattr(obj,f)
    if isinstance(inspect.getattr_static(type(obj),f),property):result=method
    else:
        sig=inspect.signature(method)
        result=method(**{n:v for n,v in kw.items() if n in sig.parameters})
    probes=[v() for v in views]
    state=contents(obj)
    if mask is not None:
        # Native assay only. Reject recreation/reordering in the retained subsequence.
        if [n for n in attrs if n in mask and n in state]!=[n for n in state if n in attrs and n in mask]:raise ValueError('reordered')
        for n in list(attrs):
            if n in mask and n not in state:del attrs[n]
        for n,v in state.items():
            if n in mask:attrs[n]=v
        state=attrs
    return token(result),token(probes),token((result,probes,state))
def hashval(x):return hashlib.sha256(repr(x).encode()).hexdigest()
def run(ids,j,path,old):
    import traceback,link,time
    # Some source distributions lack generated packaging version metadata.
    if jobs[ids[0]]['project']=='urllib3':
        m=types.ModuleType('urllib3._version');m.__version__='0+source';sys.modules[m.__name__]=m
    prior=json.loads(Path(old).read_text()) if j==1 else {}
    result={}
    for i in ids:
        r=jobs[i];rows=[];result[i]={'rows':rows}
        try:
            obj=fixture(r,'771')[0]
            desc,src=plan(type(obj),r['fn'])
            result[i].update(desc=desc,code={k:hashval(v) for k,v in src.items()})
            prev=prior.get(i,{}).get('summaries',{})
            linked,cache,wide,hits=link.summarize(type(obj),r['fn'],prev)
            result[i].update(summaries=cache,wide=wide,hits=hits,linked=linked)
            rule=prior.get(i,{}).get('desc') if j else desc
            for seed in range(14401,14421):
                s=str(random.Random(seed).randrange(10000,90000))
                try:truth=call(r,s,None)
                except Exception as e:result[i]['skip']=type(e).__name__+' '+str(e)[:55];break
                trials=[('Full',None),('Generated',desc),('Old',rule),('Linked',None),('Repair',None),('Unchanged',None)]
                random.Random(seed).shuffle(trials)
                for arm,mask in trials:
                    t=time.perf_counter_ns();reused=0;count=0;whole=False
                    if arm in ('Linked','Repair','Unchanged'):
                        src={} if arm=='Linked' else prev if arm=='Repair' else cache
                        fields,summary,whole,reused=link.summarize(type(obj),r['fn'],src)
                        assert (fields,summary,whole)==(linked,cache,wide)
                        count=len(summary);mask=None if whole else fields
                    cost=time.perf_counter_ns()-t
                    if mask is None and arm=='Old':continue
                    try:
                        test=call(r,s,mask);bits=[int(x==y) for x,y in zip(test,truth)]
                        status='ok' if all(bits) else 'different'
                    except Exception as e:status='exception:'+type(e).__name__;bits=[0]*3
                    rows.append([i,j,seed,arm,status,*bits,hashval(truth[0]),hashval(truth[2]),int(whole),reused,count,cost])
        except Exception as e:result[i]['skip']=type(e).__name__+' '+str(e)[:55]
    Path(path).write_text(json.dumps(result))
def allpairs(root,tmp,out):
    tmp.mkdir(exist_ok=True,parents=True);out.mkdir(exist_ok=True,parents=True)
    def launch(rev):
        ids=[i for i,r in jobs.items() if r['rev']==rev];r=jobs[ids[0]]
        pair=[]
        for j,key in enumerate(('parent','rev')):
            folder=root/(r['project']+'_'+r[key][:12]);dest=tmp/(rev+str(j)+'.json')
            env=dict(os.environ,PYTHONHASHSEED='21',PYTHONUTF8='1',PYTHONPATH=os.pathsep.join([str(folder/'src'),str(folder)]))
            x=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'one',','.join(ids),str(j),str(dest),str(tmp/(rev+'0.json'))],cwd=folder,env=env,capture_output=True,timeout=120)
            if x.returncode:raise RuntimeError(x.stderr[-450:])
            pair.append(json.loads(dest.read_text()))
        return pair
    with ThreadPoolExecutor(4) as pool:results=list(pool.map(launch,sorted(set(r['rev'] for r in jobs.values()))))
    with (out/'calls.csv').open('w',newline='') as f,(out/'screen.csv').open('w',newline='',encoding='utf8') as g:
        w=csv.writer(f);v=csv.writer(g)
        w.writerow('id endpoint seed arm status result probes state reference final full reused count ns'.split())
        v.writerow('id project cls fn rev indirect fields0 fields1 reused built n0 n1 skip0 skip1'.split())
        for first,second in results:
            for i,a in first.items():
                b=second[i];r=jobs[i]
                n=sum(a.get('code',{}).get(k)==sha for k,sha in b.get('code',{}).items())
                v.writerow([i,*[r[k] for k in ('project','cls','fn','rev','indirect')],' '.join(a.get('desc',[])),' '.join(b.get('desc',[])),n,len(b.get('code',{}))-n,len(a['rows'])//6,len(b['rows'])//6,a.get('skip',''),b.get('skip','')])
                w.writerows(a['rows']+b['rows'])
if __name__=='__main__':
    if sys.argv[1]=='one':run(sys.argv[2].split(','),int(sys.argv[3]),*sys.argv[4:])
    else:allpairs(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]) if len(sys.argv)>3 else D)

