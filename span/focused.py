"""Fourteen explicitly adapted unchanged callers from two nonoverlapping panels.
The pinned methods execute on reduced classes. No network, mail, delay or real pool."""
from mine import *
import posixpath,re,urllib.parse,types
from types import SimpleNamespace as NS
from pip._internal.utils.misc import splitext
from pprint import pformat
hand={
108:'pool max_concurrency min_concurrency _last_task_received _last_scale_up keepalive',
164:'file hidden _is_atty',497:'_spec _spec_version _canonical_spec_cache',
1013:'_process _stats limit mail crawler notify_mails resource',
1014:'_process _stats warning mail crawler notify_mails resource warned',
1015:'_process _stats mail resource crawler',1018:'_process _stats resource',
1483:'retry_after_max',1488:'retry_after_max',
48:'_path',49:'_url _path _parsed_url',50:'_path',51:'_path',58:'dist _version'}
def perform(i,db,j,seed,mask):
    events=[]
    class Hook:
        def __init__(self,tag):self.tag=tag
        def __getattr__(self,name):
            def call(*a,**kw):
                events.append((self.tag,name,a,tuple(kw.items())))
                if name=='get_value':return seed
                if name=='getrusage':return NS(ru_maxrss=seed)
                if name=='memory_info':return NS(peak_wset=seed)
            if name=='RUSAGE_SELF':return 0
            return call
        def __repr__(self):return '<'+self.tag+'>'
    env={'__builtins__':dict(property=property,max=max,min=min,str=str,len=len,int=int,hash=hash,ValueError=ValueError,Exception=Exception),
         're':re,'logger':Hook('logger'),'sys':NS(platform='win32'),'state':NS(reserved_requests=[]),
         'pformat':pformat,'get_engine_status':lambda x:{'jobs':x},'monotonic':lambda:seed,
         'info':Hook('log').info,'splitext':splitext,'WHEEL_EXTENSION':'.whl','urllib':urllib,'posixpath':posixpath}
    raw={};args=()
    if i==108:
        pool=Hook('pool');pool.num_processes=3
        raw=dict(pool=pool,max_concurrency=8,min_concurrency=1,_last_task_received=None,_last_scale_up=seed-6,keepalive=2)
    elif i==164:
        raw=dict(file=NS(name=str(seed)),is_hidden=True,hidden=bool(seed%2),_is_atty=False);args=(None,None,None)
    elif i==497:raw=dict(_spec=('===',str(seed)),_spec_version=None,_canonical_spec_cache=None)
    elif 1013<=i<=1018:
        raw=dict(_stats=Hook('stats'),limit=seed*2000,warning=seed*2000,warned=False,mail=Hook('mail'),crawler=NS(engine=seed),notify_mails=[],resource=None if j else Hook('resource'),_process=Hook('proc'))
        if i==1015:args=(['memory'],str(seed))
    elif i in (1483,1488):
        args=(NS(headers={'Retry-After':'0'*(seed%20+1) if i==1488 else str(seed)}),);raw=dict(retry_after_max=seed-10)
    elif i==58:raw=dict(dist=NS(canonical_name='demo',version=str(seed)),_version=None)
    else:
        url='https://example.invalid/pkg'+str(seed)+'.whl';v=urllib.parse.urlsplit(url)
        raw=dict(_parsed_url=v,_path=v.path,_url=url)
    namespace={}
    for k,body in db['sources'][j].items():
        exec(compile(body,'<audited>','exec',__import__('__future__').annotations.compiler_flag),env,namespace)
    cls=type('Fixture',(),namespace);o=object.__new__(cls)
    o.__dict__.update({k:v for k,v in raw.items() if mask is None or k in mask})
    key=db['fn'];f=getattr(o,key)
    value=f if isinstance(namespace[key],property) else f(*args)
    raw.update({k:v for k,v in vars(o).items() if mask is None or k in mask})
    return (type(value).__name__,value,repr(events),repr(raw))
def main(db,older,out):
    rows=[];pins=json.load((D/'audited.json').open())
    for i in hand:
        t=(db if i>100 else older)[i]
        assert hashlib.sha256(json.dumps(t['sources'],sort_keys=True).encode()).hexdigest()==pins[str(i)]
        a,b=t['sources'];n=t['fn'];assert a[n]==b[n]
        g=Index();old=g.install(a,n);new=g.install(b,n);fresh=Index().install(b,n)
        assert old is not None and new is not None and old!=new and fresh==new
        assert sorted(hand[i].split())==new,(i,new)
        for seed in range(20401,20421):
            yes=perform(i,t,0,seed,None);assert perform(i,t,0,seed,old)==yes
            truth=perform(i,t,1,seed,None)
            for path in (fresh,new,hand[i].split()):assert perform(i,t,1,seed,path)==truth
            try:r='wrong' if perform(i,t,1,seed,old)!=truth else 'match'
            except AttributeError:r='AttributeError'
            rows.append(dict(id=i,seed=seed,panel='base' if i>100 else 'older',project=t['project'],rev=t['rev'],fn=n,old=masks(old),new=masks(new),stale=r,manual=1,repaired=1,full=1,signature=hashlib.sha256(repr(truth).encode()).hexdigest()))
    output(out/'focused.csv',rows)
if __name__=='__main__':main(*[json.load(open(n,encoding='utf8')) for n in sys.argv[1:3]],Path(sys.argv[3]) if len(sys.argv)>3 else D)

