"""Run on separately extracted upstream package checkouts in private subprocesses."""
import sys,os,hashlib,json,pathlib,csv,subprocess,io,random,gzip,contextlib
from pathlib import Path
D=Path(__file__).resolve().parent
def streams(i):
    snapshots=[]
    for seed in range(13301,13321):
        n=random.Random(seed).randrange(10000,99000)
        s=str(n)
        if i==503:
            import packaging as pkg
            from packaging.markers import Marker
            o=Marker('python_version > "3.'+s+'"')
            def run():return str(o)
        elif i in (160,164):
            import click as pkg
            out=io.StringIO()
            if i==160:
                o=pkg.ClickException(s)
                def run():o.show(out);return out.getvalue()
            else:
                o=pkg.progressbar(range(3),label=s,file=out)
                def run():
                    with o as bar:list(bar)
                    return out.getvalue()
        elif i in (1506,1508):
            import werkzeug as pkg
            from werkzeug.routing import Map,Rule
            o=Rule('/path/'+s,endpoint='a'+s)
            other=Rule('/path/'+s,endpoint='b')
            m=Map([o]);othermap=Map([other])
            def run():return str(o) if i==1508 else o==other
        elif i==1247:
            import starlette as pkg
            from starlette.formparsers import FormParser,Headers
            async def data():yield b''
            o=FormParser(Headers(),data())
            def run():o.on_field_start();o.on_field_name(s.encode(),0,len(s));return str(o.messages)
        elif i==1261:
            import tornado as pkg
            from tornado.util import GzipDecompressor
            o=GzipDecompressor()
            def run():
                buf=gzip.compress((s*100).encode(),mtime=0)
                return [o.decompress(buf).decode(),o.unconsumed_tail.hex()]
        elif i==1287:
            import tornado as pkg
            from tornado.httputil import HTTPHeaders
            o=HTTPHeaders({'X-A':s})
            def run():o.add('X-B',s);return [len(o),o['X-A']]
        assert Path(pkg.__file__).resolve().is_relative_to(Path.cwd())
        def layout():return sorted(vars(o)) if hasattr(o,"__dict__") else sorted(a for a in type(o).__slots__ if hasattr(o,a))
        before=layout();ret=run();after=layout()
        snapshots.append([seed,hashlib.sha256(repr(ret).encode()).hexdigest(),' '.join(before),' '.join(after)])
    return snapshots
def main(root):
    tests={503:('tests/test_markers.py','str_repr_eq_hash'),1287:('tornado/test/httputil_test.py::HTTPHeadersTest',''),1261:('tornado/test/util_test.py::GzipDecompressorTest',''),1506:('tests/test_routing.py','rule_unhashable or duplicate_rule or rule_emptying'),1508:('tests/test_routing.py','rule_unhashable or duplicate_rule or rule_emptying')}
    with (D/'native.csv').open('w',newline='') as f,(D/'upstream_tests.csv').open('w',newline='') as g:
        w=csv.writer(f);v=csv.writer(g)
        w.writerow('id endpoint seed output before after'.split());v.writerow('id endpoint check status detail'.split())
        for i in (160,164,503,1247,1261,1287,1506,1508):
            for j in (0,1):
                folder=root/(str(i)+'_'+str(j))
                env=dict(os.environ,PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONPATH=os.pathsep.join([str(folder/'src'),str(folder)]+[str(p) for p in root.glob('*.whl')]),PYTHONUTF8='1')
                def call(argv):return subprocess.run([sys.executable,'-B',*argv],cwd=folder,capture_output=True,env=env,timeout=100,text=True,encoding='utf8',errors='replace')
                cp=call([str(Path(__file__).resolve()),'one',str(i)])
                if not cp.returncode:w.writerows([[i,j,*x] for x in json.loads(cp.stdout)])
                desc='20' if not cp.returncode else cp.stderr.strip().splitlines()[-1][:120]
                print(i,j,desc,flush=True);v.writerow([i,j,'native',cp.returncode,desc])
                if i in tests:
                    path,select=tests[i];args=['-m','pytest','-q','--disable-warnings','-p','no:cacheprovider',path]
                    if select:args+=['-k',select]
                    cp=call(args);summary=cp.stdout.strip().splitlines()[-1] if cp.stdout else 'unavailable'
                    print(summary if not cp.returncode else cp.stdout[-450:],flush=True)
                    v.writerow([i,j,'upstream',cp.returncode,summary])
if __name__=='__main__':
    if sys.argv[1]=='one':print(json.dumps(streams(int(sys.argv[2]))))
    else:main(Path(sys.argv[1]).resolve())
