"""Connect V3 measured methods to V3 static definitions by the defining class."""
from collections import defaultdict
import json
import statistics
from audit import HERE, V3, loadcsv, savecsv, nroot

variants = ["FullCached", "PlanCached"]
env = json.loads((V3/"environment.json").read_text(encoding="utf8"))
direct = defaultdict(list)
for r in loadcsv(V3/"census.csv"):
    direct[".".join([r["module"], r["class_name"], r["method"]])].append(r)
traces = defaultdict(list)
for seed in env["seeds"]:
    for r in loadcsv(V3/f"traces-{seed}.csv"):
        assert r["match"]==r["read_only"]=="1" and r["client"]!=r["worker"]
        if r["variant"] in variants:
            traces[r["defined"],r["variant"],seed].append(r)
assert len(traces) == 15*2*len(env["seeds"])
names = sorted({k[0] for k in traces})
by_method = {r["method"]:r for r in loadcsv(V3/"by_method.csv")}
rows = []
for name in names:
    definitions=direct[name]
    assert len(definitions)<=1
    raw = traces[name,"PlanCached",env["seeds"][0]][0]
    row=dict(definition=name,query=raw["receiver_method"],direct_no_root=int(any(map(nroot,definitions))),route=raw["route"])
    assert not definitions or row["direct_no_root"]
    ratios=defaultdict(list)
    for seed in env["seeds"]:
        totals=[]
        for variant in variants:
            group=sorted(traces[name,variant,seed],key=lambda r:int(r["call"]))
            assert [int(g["call"]) for g in group]==list(range(env["calls"]))
            if variant=="PlanCached":
                assert group[0]["route"] == row["route"]
                expected = "selected" if row["route"] == "selected" else "full-cache"
                assert all(g["route"] == expected for g in group[1:])
            totals.append(dict(
                B=sum(int(g["up"])+int(g["down"]) for g in group),
                us=sum(float(g["us"]) for g in group),
                warm_us=statistics.median(float(g["us"]) for g in group[1:])))
        for metric in totals[0]:
            ratios[metric].append(totals[0][metric]/totals[1][metric])
    for metric in ratios:
        row[metric]=round(statistics.median(ratios[metric]),6)
        assert abs(row[metric]-float(by_method[row["query"]]["FullCached_over_PlanCached_"+metric]))<=0.000001
        row[metric+"_wins"]=sum(x>1 for x in ratios[metric])
    rows.append(row)
savecsv("observed.csv",rows)
summary={}
groups={"all":rows,"direct_no_root":[r for r in rows if r["direct_no_root"]],
        "outside_direct":[r for r in rows if not r["direct_no_root"]],
        "selected":[r for r in rows if r["route"]=="selected"]}
for label,g in groups.items():
    s=dict(methods=len(g),selected=sum(r["route"]=="selected" for r in g))
    for metric in ("B","us","warm_us"):
        vals=[r[metric] for r in g]
        s[metric] = dict(median=round(statistics.median(vals),6),wins=sum(x>1 for x in vals),
                         ties=vals.count(1),losses=sum(x<1 for x in vals),
                         all_five_wins=sum(r[metric+"_wins"]==5 for r in g))
    summary[label]=s
print(json.dumps(summary,indent=1))
(HERE/"observed.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
