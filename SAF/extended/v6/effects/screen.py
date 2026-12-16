"""Compare syntactic screens only. No call target or receiver is certified here."""
import ast
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
if os.environ.get("SAF_EFFECT_CPUS"):
    import psutil
    psutil.Process().cpu_affinity([int(x) for x in os.environ["SAF_EFFECT_CPUS"].split(",")])
HERE=Path(__file__).resolve().parent
SCOPE=HERE.parents[1]/'v4'/'scope'


def rows(name):
    with (SCOPE/name).open(newline='',encoding='utf8') as f:
        return list(csv.DictReader(f))


def body(f):
    queue = list(f.body)
    while queue:
        n = queue.pop()
        if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            yield n
            queue.extend(ast.iter_child_nodes(n))


def field(a):
    return isinstance(a,ast.Attribute) and isinstance(a.value,ast.Name) and a.value.id=='self'


def direct(c):
    return any(field(a) for a in c.args) or any(field(x.value) for x in c.keywords)


def known_shape(c):
    if c.keywords or any(isinstance(a,ast.Starred) for a in c.args):
        return False
    if isinstance(c.func,ast.Name):
        return ((c.func.id in ('len','next') and len(c.args)==1 and field(c.args[0]))
                or (c.func.id=='heappush' and len(c.args)==2 and field(c.args[0]) and isinstance(c.args[1],ast.Tuple)))
    return False


def broader_shape(c):
    if known_shape(c):
        return True
    if c.keywords or any(isinstance(a,ast.Starred) for a in c.args):
        return False
    if isinstance(c.func,ast.Attribute):
        return ((c.func.attr in ('get','add') and field(c.func.value) and len(c.args)==1)
                or (ast.unparse(c.func)=='math.log' and len(c.args)==2))
    return isinstance(c.func,ast.Name) and c.func.id=='tuple' and len(c.args)==1


def scan():
    files={}
    hashes={(r['project'],r['path']):r['sha256'] for r in rows('manifest.csv')}
    output=[]
    for r in rows('guard.csv'):
        k=(r['project'],r['path'])
        if k not in files:
            base=Path(importlib.util.find_spec(k[0]).origin).parent
            b=(base/k[1]).read_bytes()
            assert hashlib.sha256(b).hexdigest()==hashes[k]
            files[k] = {(c.name,m.name,m.lineno):m for c in ast.parse(b).body if isinstance(c,ast.ClassDef)
                        for m in c.body if isinstance(m,ast.FunctionDef)}
        m=files[k][r['class_name'],r['method'],int(r['line'])]
        calls=[n for n in body(m) if isinstance(n,ast.Call)]
        targets=[n for n in calls if direct(n)]
        assert [ast.unparse(c) for c in targets]==json.loads(r['call_sites'])
        out={t:r[t] for t in ['project','path','class_name','method','line','screen','pass_field','call_sites']}
        out['direct_unknown']=int(any(not known_shape(c) for c in targets))
        out['other_unknown']=int(any(not broader_shape(c) for c in calls))
        out['unknown_calls']=json.dumps([ast.unparse(c) for c in calls if not broader_shape(c)])
        out['all_calls']=json.dumps([ast.unparse(c) for c in calls])
        output.append(out)
    assert len(output)==332 and sum(int(r['pass_field']) for r in output)==51
    with (HERE/'screen.csv').open('w',encoding='utf8',newline='') as h:
        w=csv.DictWriter(h,fieldnames=list(output[0]))
        w.writeheader()
        w.writerows(output)
    for group in [output,[r for r in output if int(r['pass_field'])]]:
        print(len(group),sum(int(r['direct_unknown']) for r in group),sum(int(r['other_unknown']) for r in group))
        if len(group)==51:
            print([(r['class_name'],r['method'],int(r['other_unknown'])) for r in group if not int(r['direct_unknown'])])


if __name__=='__main__':
    scan()
