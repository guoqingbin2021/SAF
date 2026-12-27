"""Lock the entire panel and rule before screening. No import of measured modules."""
from pathlib import Path
import ast,csv,json,hashlib,importlib.metadata as meta
D=Path(__file__).resolve().parent
P=('Babel Mako markdown MarkupSafe Pygments Twisted traitlets openpyxl xlsxwriter python-docx python-pptx fonttools fsspec zict heapdict sortedcontainers toolz cachecontrol prometheus-client ipython nbformat ipywidgets sympy seaborn plotly altair param pyparsing tomlkit ruamel.yaml yaml_config h5py tables hpack h2 lxml rdflib pytz dateutil python-dateutil tzdata pyarrow numba llvmlite polars imageio tifffile imagecodecs pywavelets pyzmq numexpr jedi parso ipykernel ipydatawidgets debugpy ipython-genutils beautifulsoup4 soupsieve distributed partd cytoolz anyio yarl async-lru more-itertools aioitertools requests-toolbelt multidict decorator joblib importlib-metadata keyring platformdirs prompt-toolkit traittypes terminado xlsxwriter notebook notebook-shim nbclient nbconvert pydeck ipycanvas tensorboard openpyxl pyasn1 jedi pyyaml protobuf').split()
P=sorted(set(P))
def shape(n):
    return isinstance(n,ast.Subscript) and type(n.value)==ast.Attribute and type(n.value.value)==ast.Name and n.value.value.id=='self' and isinstance(n.ctx,ast.Store)
def rule(f):
    args=[i.arg for i in f.args.posonlyargs+f.args.args]
    if len(args)!=3 or args[0]!='self' or f.args.vararg or f.args.kwarg or f.args.kwonlyargs or f.decorator_list:return 'signature'
    b=f.body[:]
    if ast.get_docstring(f) is not None:b=b[1:]
    ret='None'
    if len(b)==2 and isinstance(b[1],ast.Return):
        ret='None' if b[1].value is None else ast.unparse(b[1].value);b=b[:1]
    if ret not in ('None','self') or len(b)!=1:return 'body'
    m=b[0]
    if not isinstance(m,ast.Assign) or len(m.targets)!=1 or not shape(m.targets[0]):return 'syntax'
    a=m.targets[0];key=ast.unparse(a.slice);v=ast.unparse(m.value)
    if v not in args[1:]:return 'expression'
    other=args[3-args.index(v)]
    if key not in (other,other+'.lower()',other+'.upper()'):return 'index'
    return ('plain',a.value.attr,args.index(other)-1,key[len(other):],ret)
def main():
    files=[];cases=[]
    import warnings
    warnings.filterwarnings('ignore')
    for pkg in P:
        try:d=meta.distribution(pkg)
        except meta.PackageNotFoundError:files.append([pkg,'',0,0,0,0]);continue
        total=bad=fn=write=0
        for path in d.files or ():
            if path.suffix!='.py' or '..' in path.parts or any(p.lower() in ('test','tests','testing','examples','example','benchmarks','vendor','_vendor') for p in path.parts) or path.name.startswith('test_'):continue
            total+=1
            try:raw=path.locate().read_bytes();t=ast.parse(raw)
            except Exception:bad+=1;continue
            for cls in ast.walk(t):
                if type(cls)!=ast.ClassDef:continue
                for f in cls.body:
                    if not isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
                    fn+=1
                    if not any(map(shape,ast.walk(f))):continue
                    write+=1
                    k=rule(f) if type(f)==ast.FunctionDef else 'async'
                    cases.append([pkg,str(path),cls.name,f.name,f.lineno,hashlib.sha256(raw).hexdigest(),*(k if type(k)==tuple else (k,'','','',''))])
        files.append([pkg,d.version,total,bad,fn,write])
    for n,h,r in [('projects','project version files bad methods writers',files),('writers','project file cls fn line sha status field key transform ret',cases)]:
        with (D/(n+'.csv')).open('w',newline='',encoding='utf8') as fp:
            w=csv.writer(fp);w.writerow(h.split());w.writerows(r)
if __name__=='__main__':main()

