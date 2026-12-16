"""Check source hashes, sample schedules, route counts and CSV aggregations."""
import collections
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]


def readcsv(label):
    with (HERE/(label+".csv")).open(encoding="utf-8",newline="") as f:
        return list(csv.DictReader(f))


def check(source):
    label = source.name.removesuffix("_meta.json")
    cfg = json.loads(source.read_text(encoding="utf-8"))
    data = readcsv(label+"_calls")
    agg = readcsv(label+"_summary")
    assert cfg["seeds"] == [0,1,2,3,4]
    for file,h in cfg["sha256"].items():
        path = BASE / file.replace("\\","/")
        assert path.is_file(),str(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==h,(label,file)
    audit = "version" in cfg
    variants = [cfg["version"]] if audit else cfg["labels"]
    chosen = "after" if audit else "v3"
    variant = "version" if audit else "variant"
    step = "step" if audit else "call"
    subjects = sorted({r["subject"] for r in data})
    n = cfg["steps"]
    assert len(data)==len(subjects)*len(variants)*len(cfg["seeds"])*n
    seen = set()
    groups = collections.defaultdict(list)
    routes = collections.Counter()
    closures = 0
    for r in data:
        key = r["subject"],r[variant],int(r["seed"]),int(r[step])
        assert key not in seen
        seen.add(key)
        assert key[1] in variants and key[2] in cfg["seeds"] and key[3] in range(n)
        assert int(r["total"])==sum(int(r[k]) for k in ["up","reply","finish"])
        assert int(r["both_ok"])==(int(r["return_ok"]) and int(r["logical_ok"]))
        assert (key[3]==n-1)==(r["final_ok"]!="")
        groups[(r["subject"],key[1])].append(r)
        groups[("ALL",key[1])].append(r)
        if cfg["suite"]=="diagnostic" and key[0]!="toggle_branch":
            groups[("ORIGINAL12",key[1])].append(r)
        if r[variant]!=chosen:
            continue
        assert all(int(r[k])==1 for k in ["args_ok","both_ok"])
        assert r["final_ok"] in ("","1")
        assert int(r["faults"])==0
        closures += int(r["final_ok"]=="1")
        if audit:
            assert int(r["completed"])==1
            route = r["route"]
        else:
            assert r["routed"]==r["fallback"]
            route = "full" if int(r["whole_object"]) else ("field" if int(r["routed"]) else "plan")
        assert route in ("plan","field","full","local")
        routes[route] += 1
    assert len(agg)==len(groups)
    for row in agg:
        values = groups[(row["subject"],row[variant])]
        for k in row.keys()-{"subject",variant,"errors","reasons"}:
            if k=="sessions":
                expected = sum(r["final_ok"]!="" for r in values)
            elif k in ("scheduled","calls"):
                expected = len(values)
            elif k in ("plan","field","full","local","blocked"):
                expected = sum(r["route"]==k for r in values)
            else:
                expected = sum(int(r[k] or 0) for r in values)
            assert int(row[k])==expected,(label,row["subject"],row[variant],k)
    print(label,len(data),"records",dict(routes),closures,"checked final states on revised build")
    return routes,closures


if __name__=="__main__":
    total=collections.Counter()
    finals=0
    for f in sorted(HERE.glob("*_meta.json")):
        route,n = check(f)
        total.update(route)
        finals+=n
    print("Revised version",sum(total.values()),"steps",dict(total),finals,"sessions")
    assert total==dict(plan=5600,field=800,full=400,local=500)
    assert finals==290
