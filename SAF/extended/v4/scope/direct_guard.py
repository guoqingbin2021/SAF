"""Post hoc exclusion experiment, not a general effect analysis."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
from audit import HERE, loadcsv, savecsv, nroot, immediate_body, receiver_field

hashes = {(r["project"],r["path"]):r["sha256"] for r in loadcsv(HERE/"manifest.csv")}
rows = [r for r in loadcsv(HERE/"definitions.csv") if nroot(r)]
previous = None
for r in rows:
    source=(r["project"],r["path"])
    if previous != source:
        base=Path(importlib.util.find_spec(r["project"]).origin).parent
        raw=(base/r["path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == hashes[source]
        tree=ast.parse(raw)
        methods={(c.name,f.name,f.lineno):f for c in tree.body if isinstance(c,ast.ClassDef)
                 for f in c.body if isinstance(f,ast.FunctionDef)}
        previous=source
    f=methods[r["class_name"],r["method"],int(r["line"])]
    calls=[ast.unparse(n) for n in immediate_body(f) if isinstance(n,ast.Call) and
           (any(receiver_field(a) for a in n.args) or any(receiver_field(k.value) for k in n.keywords))]
    r["pass_field"]=int(bool(calls))
    r["call_sites"]=json.dumps(calls)
savecsv("guard.csv",rows)
summary={}
for name,subset in {"all":rows,"direct":[r for r in rows if r["screen"]=="direct"],
                    "additional":[r for r in rows if r["screen"]!="direct"]}.items():
    excluded=sum(r["pass_field"] for r in subset)
    summary[name]=dict(flag_free_plans=len(subset),excluded=excluded,remaining=len(subset)-excluded)

# Route the covered and missed records from the local audit. A denied call
# remains local. Do not count a rejection as a successful prediction.
effects=loadcsv(HERE/"effects.csv")
routes={}
for name in sorted(set(r["method"] for r in effects)):
    definitions=[r for r in rows if r["class_name"]+"."+r["method"]==name]
    assert len(definitions)==1
    d=definitions[0]
    rr=[r for r in effects if r["method"]==name]
    denied=bool(d["pass_field"])
    routes[name]=dict(local=len(rr) if denied else 0, retained=0 if denied else len(rr),
                      retained_misses=0 if denied else sum(1-int(r["covered"]) for r in rr),
                      call_sites=json.loads(d["call_sites"]))
summary["effect_replay"]=routes
(HERE/"guard.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
print(json.dumps(summary,indent=2))
