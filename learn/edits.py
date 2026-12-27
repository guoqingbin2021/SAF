"""Reviewed minimal fixtures for disjoint commit pairs. No evaluation of unreviewed functions."""
import os,sys,csv,json,random,hashlib,functools,ast,copy,pickle,types
from types import SimpleNamespace as NS
from time import perf_counter_ns as clock
from pathlib import Path
D=Path(__file__).resolve().parent
# Explicit old and updated boundary descriptions. Each component names the whole field.
rules={
47:('_compact',''),62:('_runner','_doc'),160:('message','message show_color'),164:('file is_hidden','hidden _is_atty file'),
237:('template_string verbatim','template_string'),503:('_markers','_markers _serialized'),577:('imgnumber','__frame'),
599:('_dist','metadata'),604:('info','dir_info'),659:('_prefers_installed _installed','_bool _prefers_installed _installed'),
781:('_capture _captured_out _captured_err','_capture _captured_out _captured_err _config'),
810:('_fixturedef _pyfuncitem _scope_field','_node'),
919:('queues _start_queues curprio','queues _start_queues curprio changed'),
1184:('dialect',''),1196:('','dialect'),1214:('_keys _translated_indexes','_keys _translated_indexes _ambiguous_keys'),
1247:('messages','messages _current_field_size'),1261:('decompressobj','_unconsumed_tail'),1287:('_dict','_as_list'),
1458:('','source reason source_task'),1506:('_parts websocket','_trace'),1508:('rule','endpoint host map rule subdomain websocket'),
1556:('_args _kwargs _lock _manager_id _mode _opener _use_default_lock','_args _kwargs _lock _manager_id _mode _opener _use_default_lock _share'),
1566:('values','values data')}
class Stream:
    def __init__(self,num):self.log=[num]
    def write(self,x):self.log.append(x)
    def flush(self):self.log.append('flush')
    def readouterr(self):return 'abc','err'
    def pop_outerr_to_orig(self):return 'out','err'
    def stop_capturing(self):self.log.append('stop')
class Empty:
    def __bool__(self):return False
    def close(self):pass
class Dialect:
    def quote(self,s):return s
class DirInfo(NS):pass
def fixture(i,seed,cls):
    n=random.Random(seed).randrange(100000,999999)
    s=str(n)
    if i==47:return dict(_compact=False),({'id':s},)
    if i==62:return dict(_runner=NS(doc=s),_doc='new'+s),()
    if i==160:return dict(message=s,show_color=True),([],)
    if i==164:return dict(file=Stream(n),is_hidden=False,hidden=False,_is_atty=False),(None,None,None)
    if i==237:return dict(template_string='x'+s,verbatim=s),()
    if i==503:return dict(_markers=s,_serialized=None),()
    if i==577:return dict(imgnumber=n,__frame=n),()
    if i==599:return dict(_dist=NS(version=s),metadata={'Version':'v'+s}),()
    if i==604:return dict(info=DirInfo(editable=False,tag=n),dir_info=DirInfo(editable=True,tag=n)),()
    if i==659:return dict(_installed=s,_prefers_installed=True,_bool=None),()
    if i==781:return dict(_capture=Stream(n),_config={'tee':True},_captured_out=s,_captured_err=''),()
    if i==810:return dict(_scope_field=1,_fixturedef=s,_pyfuncitem=s,_node='a'+s),()
    if i==919:return dict(queues={n:Empty(),n+1:[s]},_start_queues={},curprio=n,changed=False),()
    if i in (1184,1196):return dict(dialect=NS(identifier_preparer=Dialect())),(NS(length=n%128+1,collation='collation'+s),)
    if i==1214:return dict(_keys=[s],_translated_indexes=[0],_ambiguous_keys={s}),()
    if i==1247:return dict(messages=[s],_current_field_size=n),()
    if i==1261:return dict(decompressobj=NS(unconsumed_tail=s.encode()),_unconsumed_tail=b'x'+s.encode()),()
    if i==1287:return dict(_dict={'k':s},_as_list={'k':[s],'q':[s]}),()
    if i==1458:return dict(source='user',reason=s,source_task=None),()
    if i==1506:
        other=cls();other._parts=[s];other.websocket=False;other._trace=['y']
        return dict(_parts=[s],websocket=False,_trace=['x']), (other,)
    if i==1508:return dict(rule='/'+s,endpoint=s,host=None,map=NS(subdomain_matching=False,host_matching=False),subdomain='',websocket=False),()
    if i==1556:return dict(_opener=s,_args=(s,),_kwargs={},_lock=None,_manager_id=s,_mode='r',_share=True,_use_default_lock=True),()
    if i==1566:return dict(values=[n],data=[]),()
    raise ValueError(i)
def summarize(src,cache=None):
    seen={};names=set();reused=0;unknown=False
    for name,s in src.items():
        if cache and name in cache and cache[name][0]==s:
            info=cache[name];reused+=1
        else:
            n=ast.parse(s).body[0]
            uses={v.attr for v in ast.walk(n) if isinstance(v,ast.Attribute) and isinstance(v.value,ast.Name) and v.value.id=='self'}
            # Without supplied call effects, admit only direct fields and local expressions.
            extra=any(isinstance(v,(ast.Call,ast.Import,ast.ImportFrom,ast.For,ast.With,ast.Try,ast.Yield)) or (isinstance(v,ast.Attribute) and (not isinstance(v.value,ast.Name) or v.value.id!='self' or v.attr=='__class__')) for v in ast.walk(n))
            info=s,uses,extra
        seen[name]=info;names.update(info[1]);unknown|=info[2]
    return sorted(names-set(src)-{'__class__'}),seen,reused,unknown
def build(i,d,j):
    env={'__builtins__':dict(property=property,len=len,isinstance=isinstance,any=any,type=type,bool=bool,min=min,list=list,set=set,NotImplemented=NotImplemented),'functools':functools,
        '_format_marker':str,'DirInfo':DirInfo,'AFTER_BAR':'after','Scope':NS(Function=1,Package=2,Class=3),'FormMessage':NS(FIELD_START='start'),'pd':NS(api=NS(extensions=NS(ExtensionArray=tuple))),
        '_':str,'echo':lambda message,file,**opts:file.append((message,opts))}
    src=d['sources'][j]
    for name,v in src.items():
        node=ast.parse(v).body[0]
        assert isinstance(node,ast.FunctionDef) and node.name==name
        assert not any(isinstance(n,(ast.Import,ast.ImportFrom,ast.Global,ast.Nonlocal)) for n in ast.walk(node))
        exec(compile(v,'<reviewed-method>','exec',flags=__import__('__future__').annotations.compiler_flag,dont_inherit=True),env)
    return type(d['cls'],(),{k:env[k] for k in src})
class Refusal(ValueError):pass
def freeze(v,memo=None):
    """Typed, ordered value graph. Identity is observed for mutable containers."""
    if memo is None:memo={}
    t=type(v);tag=(t.__module__,t.__qualname__)
    if t in (str,int,bool,bytes,type(None)) or v is NotImplemented:return tag,v
    if t is float:return tag,__import__('struct').pack('!d',v)
    if t is tuple:return tag,tuple(freeze(x,memo) for x in v)
    if t is set:
        if id(v) in memo:return ('reference',memo[id(v)])
        memo[id(v)]=len(memo)
    if t in (set,frozenset):
        if any(type(x) not in (str,int,bytes,bool) for x in v):raise Refusal('set member')
        return tag,frozenset(freeze(x) for x in v)
    if id(v) in memo:return ('reference',memo[id(v)])
    memo[id(v)]=len(memo)
    if t is dict:return tag,tuple((freeze(k,memo),freeze(x,memo)) for k,x in v.items())
    if t is list:return tag,tuple(freeze(x,memo) for x in v)
    if isinstance(v,(list,tuple,dict,set)) or not hasattr(v,'__dict__'):raise Refusal('opaque layout')
    return tag,tuple((k,freeze(x,memo)) for k,x in vars(v).items())
def disjoint(raw,args):
    seen=set()
    def visit(v):
        t=type(v)
        if t in (int,bool,str,float,bytes,type(None)):return
        if t is tuple:
            for x in v:visit(x)
            return
        if id(v) in seen:raise Refusal('mutable alias or cycle')
        seen.add(id(v))
        if t in (list,set,frozenset):seq=v
        elif t is dict:seq=tuple(v.items())
        elif t in (Stream,Empty,Dialect,DirInfo,NS) or t.__module__==__name__:seq=vars(v).values()
        else:raise Refusal('opaque storage')
        for x in seq:visit(x)
    visit((raw,args))
def compare_view(ret,args,state):
    return freeze(ret),freeze(args),freeze((ret,args,state))
def local(cls,name,raw,args):
    """Original method, complete runtime state, no plan, field filter, pickle or merge."""
    receiver=cls()
    vars(receiver).update(raw)
    value=getattr(receiver,name)
    if not isinstance(vars(cls)[name],property):value=value(*args)
    return compare_view(value,args,vars(receiver)),0
def projected(cls,name,raw,args,fields):
    """Serial, isolated ordinary attribute operations only. No external effects."""
    disjoint(raw,args)
    if any(x in vars(cls) for x in ('__setattr__','__delattr__','__getattribute__','__slots__','__init__','__new__')):raise Refusal('layout')
    if any('__dict__' in getattr(v,'__code__',NS(co_names=())).co_names for v in vars(cls).values()):raise Refusal('raw store')
    keep=set(fields);events=[]
    buf=pickle.dumps(({k:v for k,v in raw.items() if k in keep},args),5)
    patch,inputs=pickle.loads(buf);worker=cls();vars(worker).update(patch)
    def put(obj,k,v):
        object.__setattr__(obj,k,v)
        if obj is worker:events.append(('put',k))
    def drop(obj,k):
        object.__delattr__(obj,k)
        if obj is worker:events.append(('del',k))
    cls.__setattr__=put;cls.__delattr__=drop
    try:
        result=getattr(worker,name)
        if not isinstance(vars(cls)[name],property):result=result(*inputs)
    finally:
        del cls.__setattr__,cls.__delattr__
    delta={k:v for k,v in vars(worker).items() if k in keep}
    reply=pickle.dumps((result,inputs,delta,[(op,k) for op,k in events if k in keep]),5)
    ret,seen,after,ops=pickle.loads(reply)
    client=dict(raw)
    for op,k in ops:
        if op=='del':del client[k]
        else:client.setdefault(k,None)
    if [k for k in client if k in keep]!=list(after):raise Refusal('untracked layout change')
    client.update(after)
    return compare_view(ret,seen,client),len(buf)+len(reply)
def execute(cls,i,d,seed,fields=None):
    if i==1506:globals()['Rule']=cls
    raw,args=fixture(i,seed,cls)
    if fields is None:return local(cls,d['fn'],raw,args)
    return projected(cls,d['fn'],raw,args,fields)


def signature(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()
def main(path):
    out=Path(sys.argv[2]) if len(sys.argv)>2 else D
    out.mkdir(exist_ok=True,parents=True)
    docs=json.loads(path.read_text('utf8'))
    pins=json.loads((D/'reviewed.json').read_text())
    assert set(map(int,pins))==set(rules)
    facts=[]
    for i,d in enumerate(docs):
        if i not in rules:continue
        assert signature(d)==pins[str(i)]
        src,tgt=d['sources'];old,cache,_,_=summarize(src)
        a,b=sorted(rules[i][0].split()),sorted(rules[i][1].split())
        assert old==a,(i,old,a)
        first=build(i,d,0);nextcls=build(i,d,1)
        fields,new,num,unsafe=summarize(tgt,cache)
        assert b==fields,(i,b,fields)
        facts.append([i,d['project'],d['parent'],d['rev'],d['path'],d['cls'],d['fn'],d['indirect'],*d['sha'],len(set(a)^set(b)),len(tgt),num,int(unsafe),' '.join(a),' '.join(b)])
    with (out/'revisions.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('id project parent rev path cls fn indirect oldsha newsha changes pieces reused contract old fresh'.split());w.writerows(facts)
    with (out/'events.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('id seed arm ns nbytes status returns reads close witness parsed'.split())
        for row in facts:
            i=row[0];d=docs[i];src,tgt=d['sources'];a,b=map(str.split,rules[i])
            first=build(i,d,0);nextcls=build(i,d,1)
            old,cache,_,_=summarize(src)
            for seed in range(13401,13421):
                prev,_=execute(first,i,d,seed)
                truth,_=execute(nextcls,i,d,seed);witness=int(prev!=truth)
                arms=['Stale','Manual','Fresh','Incremental','Unbound','NoChange']
                random.Random(str((i,seed))).shuffle(arms)
                for arm in arms:
                    start=clock();parse=0;deny=False
                    if arm in ('Manual','Stale'):desc=b if arm=='Manual' else a
                    else:
                        v=src if arm=='NoChange' else tgt
                        desc,_,k,unbound=summarize(v,None if arm=='Fresh' else cache)
                        parse=len(v)-k;deny=arm=='Unbound' and unbound
                    elapsed=clock()-start
                    q=prev if arm=='NoChange' else truth
                    if deny:
                        status='refused';ok=[-1]*3;sz=0
                    else:
                        try:
                            val,sz=execute(first if arm=='NoChange' else nextcls,i,d,seed,desc)
                            ok=[int(x==y) for x,y in zip(val,q)]
                            status='match' if all(ok) else 'different'
                        except (KeyError,AttributeError,TypeError) as ex:
                            if arm!='Stale':raise
                            status='exception';ok=[0]*3;sz=0
                        if arm!='Stale':assert status=='match',(i,arm)
                    w.writerow([i,seed,arm,elapsed,sz,status,*ok,witness,parse])
            fp.flush()
if __name__=='__main__':main(Path(sys.argv[1]))
