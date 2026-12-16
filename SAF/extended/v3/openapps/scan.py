"""Survey concrete methods whose arguments index a receiver field directly."""
from __future__ import annotations
import sys, ast, csv, json, warnings, importlib, importlib.util, importlib.metadata
from collections import Counter
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
HERE = Path(__file__).resolve().parent
SAF = HERE.parents[2]
sys.path[:0]=[str(SAF),str(SAF/'extended/corpus')]
import survey
PACKAGES = {'sklearn':'scikit-learn','skimage':'scikit-image','scipy':'scipy',
            'statsmodels':'statsmodels','networkx':'networkx','nltk':'nltk',
            'matplotlib':'matplotlib','numpy':'numpy','pandas':'pandas',
            'xarray':'xarray','astropy':'astropy','gensim':'gensim',
            'dask':'dask'}
def inspect_package(pkg):
    version=importlib.metadata.version(PACKAGES[pkg])
    root=Path(importlib.util.find_spec(pkg).origin).parent
    rows=[]; misses=[]; seen=0; files=0
    for path in sorted(root.rglob('*.py')):
        rel=path.relative_to(root)
        if (survey.EXCLUDE|{'testing','testing_utils','_tests','bench','benchmarks','docs','doc','demo','demos'}).intersection(rel.parts) or path.name.startswith(('test_', 'conftest')):continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree=ast.parse(path.read_bytes(),filename=str(rel))
        except (SyntaxError, UnicodeError) as ex:
            misses.append(str(rel));continue
        files+=1
        mod='.'.join((pkg,*rel.with_suffix('').parts)).removesuffix('.__init__')
        for c in tree.body:
            if not isinstance(c,ast.ClassDef) or c.name.startswith('_'): continue
            for f in c.body:
                if not isinstance(f,ast.FunctionDef) or (f.name.startswith('_') and f.name not in ('__getitem__','__setitem__','__contains__','__call__')):continue
                a=f.args.posonlyargs+f.args.args
                if len(a)<2 or a[0].arg!='self' or any('abstractmethod' in ast.unparse(d) for d in f.decorator_list):continue
                seen+=1
                keys={j.arg for j in a[1:]}
                hits=[]
                for t in ast.walk(f):
                    if isinstance(t,ast.Subscript) and isinstance(t.value,ast.Attribute) and isinstance(t.value.value,ast.Name) and t.value.value.id=='self':
                        if any(isinstance(x,ast.Name) and x.id in keys for x in ast.walk(t.slice)):
                            hits.append(ast.unparse(t))
                if not hits: continue
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    out,reason,fields,lines,rootread=survey.classify(mod,path,c.name,f)
                rows.append(dict(project=pkg,release=version,module=mod,path=rel.as_posix(),class_name=c.name,method=f.name,line=f.lineno,source_lines=f.end_lineno-f.lineno+1,example=hits[0],compile=out,root_read=rootread,reason=reason,fields=fields,plan_lines=lines))
    summary=dict(project=pkg,release=version,files=files,parse_exclusions=misses,checked=seen,direct_indices=len(rows),outcomes=dict(Counter(i['compile'] for i in rows)),root_read=sum(i['root_read']==True for i in rows))
    print(summary,flush=True)
    return rows,summary
if __name__=='__main__':
    with ProcessPoolExecutor(4) as pool:
        data=list(pool.map(inspect_package,PACKAGES))
    rows=[x for group,s in data for x in group]
    with (HERE/'census.csv').open('w',newline='',encoding='utf-8') as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (HERE/'census.json').write_text(json.dumps([s for _,s in data],indent=1),encoding='utf-8')

