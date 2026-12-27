"""Additional diagnostic. Invoke the query lowerer on source alone, with a
plain binding. Real calls still require descriptor, key, value and purity checks."""
from pathlib import Path
import ast,sys,csv,hashlib,importlib.util,warnings
import keyplan
from demand import Stop
D=Path(__file__).resolve().parent
def read(f):
    with f.open(encoding='utf-8',newline='') as s:return list(csv.DictReader(s))
def run():
    prior=read(D/'scope.csv')
    tab={(r['project'],r['path'],int(r['line'])):r for r in prior if r['keyed']=='1'}
    assert len(tab)==545
    result=[]
    old=keyplan.source
    try:
        for r in read(D.parent/'SAF/extended/v4/scope/manifest.csv'):
            pkg=r['project'];path=r['path']
            if not any(a==pkg and b==path for a,b,_ in tab):continue
            raw=(Path(importlib.util.find_spec(pkg).origin).parent/path).read_bytes()
            assert hashlib.sha256(raw).hexdigest()==r['sha256']
            for c in ast.parse(raw).body:
                if not isinstance(c,ast.ClassDef): continue
                for f in c.body:
                    if not isinstance(f,ast.FunctionDef): continue
                    q=tab.get((pkg,path,f.lineno))
                    if q is None:continue
                    assert not f.decorator_list and c.name==q['class_name'] and f.name==q['method']
                    keyplan.source=lambda unused:f
                    class Plain:__dummy__=None
                    v=dict(project=pkg,path=path,line=f.lineno,name=c.name+'.'+f.name,old=q['old'],plan='',result='')
                    try:
                        if f.args.kwonlyargs:raise Stop('keyword-only')
                        p=keyplan.read_plan(Plain,'__dummy__')
                        v.update(result='emit',plan=repr(p))
                    except Stop as stop:v['result']=str(stop)
                    result.append(v)
    finally:keyplan.source=old
    assert len(result)==len(tab)
    result.sort(key=lambda q:(q['project'],q['path'],q['line']))
    with (D/'lowered.csv').open('w',newline='',encoding='utf-8') as s:
        w=csv.DictWriter(s,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
if __name__=='__main__':
    warnings.filterwarnings('ignore',category=SyntaxWarning)
    run()

