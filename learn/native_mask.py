"""Within-package omission assay. Remove only fields added to the rule, leaving other context intact."""
from pathlib import Path
import sys,os,csv,subprocess,random,gzip,io,hashlib,json,inspect,ast,textwrap
D=Path(__file__).resolve().parent
def fresh(i,s):
    if i in (160,164):
        import click
        sink=io.StringIO()
        if i==160:
            o=click.ClickException(s)
            def call():o.show(sink);return sink.getvalue()
        else:
            o=click.progressbar(range(2),label=s,file=sink)
            o.__enter__()
            def call():o.__exit__(None,None,None);return sink.getvalue()
    if i==503:
        from packaging.markers import Marker
        o=Marker('python_version>"3.'+s+'"')
        def call():return str(o)
    if i==1247:
        from starlette.formparsers import FormParser,Headers
        async def stream():yield b''
        o=FormParser(Headers(),stream())
        o.on_field_start();o.on_field_name(s.encode(),0,len(s));o.on_field_end()
        def call():o.on_field_start();return str(o.messages)
    if i==1261:
        from tornado.util import GzipDecompressor
        o=GzipDecompressor();o.decompress(gzip.compress(s.encode(),mtime=0))
        def call():return o.unconsumed_tail
    if i==1287:
        from tornado.httputil import HTTPHeaders
        o=HTTPHeaders({'X-A':s})
        def call():return len(o)
    if i in (1506,1508):
        from werkzeug.routing import Map,Rule
        o=Rule('/p'+s,endpoint=s);other=Rule('/p'+s,endpoint='b')
        map1=Map([o]);map2=Map([other])
        def call():return str(o) if i==1508 else o==other
    assert Path(inspect.getfile(type(o))).resolve().is_relative_to(Path.cwd())
    return o,call
def check(i):
    from edits import rules,summarize
    row=next(x for x in csv.DictReader((D/'revisions.csv').open()) if int(x['id'])==i)
    old,new=map(lambda v:set(v.split()),rules[i]);delta=new-old
    typ=type(fresh(i,'100')[0]);entry=row['fn'];source={}
    pending=[entry]
    while pending:
        name=pending.pop()
        if name in source:continue
        fn=inspect.getattr_static(typ,name)
        if isinstance(fn,property):fn=fn.fget
        source[name]=ast.unparse(ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0])
        for attr in ast.walk(ast.parse(source[name])):
            if not (type(attr)==ast.Attribute and isinstance(attr.value,ast.Name) and attr.value.id=='self'):continue
            fn=inspect.getattr_static(typ,attr.attr,None)
            if inspect.isfunction(fn) or isinstance(fn,property):pending.append(attr.attr)
    actual=set(summarize(source)[0]);assert actual==new,(i,actual,new)
    results=[]
    for seed in range(13301,13321):
        val=str(random.Random(seed).randrange(10000,99000))
        def run(mask):
            o,f=fresh(i,val);missing={}
            for name in delta-mask:
                if hasattr(o,name):missing[name]=getattr(o,name);delattr(o,name)
            answer=f()
            # The client observes the affected scalar or layout at return. A write
            # outside the stale description cannot update its original client copy.
            check={}
            for name in sorted(delta):
                v=missing.get(name,getattr(o,name,None))
                check[name]=repr(v) if isinstance(v,(bool,str,bytes,int,type(None))) else type(v).__name__
            return repr(answer),check
        correct=run(new)
        for arm,m in [('Stale',old),('Manual',new),('Generated',actual)]:
            try:
                z=run(m);status='match' if z==correct else 'different'
            except Exception as ex:status=type(ex).__name__
            if arm!='Stale':assert status=='match'
            results.append([i,seed,arm,len(delta),status,hashlib.sha256(repr(correct).encode()).hexdigest()])
    return results
if __name__=='__main__':
    if sys.argv[1]=='one':print(json.dumps(check(int(sys.argv[2]))))
    else:
        root=Path(sys.argv[1]).resolve()
        with (D/'omission.csv').open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow('id seed arm delta status reference'.split())
            for i in [160,164,503,1247,1261,1287,1506,1508]:
                folder=root/(str(i)+'_1')
                env=dict(os.environ,PYTHONPATH=os.pathsep.join([str(folder/'src'),str(folder)]+[str(p) for p in root.glob('*.whl')]),PYTHONUTF8='1')
                cp=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'one',str(i)],cwd=folder,capture_output=True,env=env,text=True)
                if cp.returncode:print(i,cp.stderr[-500:],flush=True);continue
                z=json.loads(cp.stdout);w.writerows(z);fp.flush();print(i,z[0][4],flush=True)
