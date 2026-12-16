"""Rank paired seed sessions and report effect sizes for the five-seed replication."""
import csv
import itertools
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import binomtest, rankdata

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
sys.path.insert(0, str(SAF))
import analyze

BASE = list(analyze.BASE)
GROUPS = {"default_vs_baselines": [*BASE, "SAF"], "eager_vs_baselines": [*BASE, "SAF-noDefer"],
          "ablations": ["SAF", *analyze.ABL]}
METHODS = [*BASE, "SAF", *analyze.ABL]
METRICS = ["up_bytes", "down_bytes", "mean_latency_ms", "p95_latency_ms", "energy_mj", "mean_rtt"]
PROFILES = list(analyze.NETS)
SEEDS = list(range(5))
BOOT = np.array(list(itertools.product(SEEDS, repeat=5)))


def dump_csv(name, rows):
    with (HERE / name).open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def gmean(x):
    return np.exp(np.mean(np.log(x), axis=0))


def effect(target, baseline):
    """Effects use one ratio per seed. Intervals enumerate all ordered seed resamples."""
    lratio = np.log(np.asarray(target) / np.asarray(baseline))
    perc = 100 * (1 - np.exp(lratio))
    boot = 100 * (1 - np.exp(lratio[BOOT].mean(axis=1)))
    better, worse = int(np.sum(lratio < 0)), int(np.sum(lratio > 0))
    return dict(geomean_reduction_pct=100 * (1 - np.exp(lratio.mean())),
                seed_min_pct=perc.min(), seed_max_pct=perc.max(),
                bootstrap_p025_pct=np.percentile(boot, 2.5), bootstrap_p975_pct=np.percentile(boot, 97.5),
                improved_seeds=better, slower_seeds=worse, tied_seeds=5-better-worse,
                sign_test_p_two_sided=binomtest(better, better+worse).pvalue if better+worse else 1.0)


def load_sessions():
    paths = sorted((HERE / "results").glob("*_s[0-4].json"))
    if len(paths) != 50:
        raise ValueError(f"Expected 50 complete paired workload sessions, found {len(paths)}")
    rows, vals, checks = [], {}, []
    for p in paths:
        d = json.loads(p.read_text())
        app, seed = d["app"], d["seed"]
        assert len(d["exec"]) == 30 and set(d["strategies"]) == set(METHODS)
        for strategy in METHODS:
            raw = d["strategies"][strategy]
            assert all(len(raw[k])==30 for k in ("up","down","t_plan","rtt","return_ok","state_ok","faults_by_call"))
            checks.append(dict(workload=app, seed=seed, strategy=strategy,
                               n_calls=30, return_ok=sum(raw["return_ok"]), logical_state_ok=sum(raw["state_ok"]),
                               both_ok=raw["ok"], final_ok=int(raw["final_ok"]), faults=raw["faults"],
                               close_bytes=raw["close_bytes"], close_ms=1000 * raw["close_wall_s"]))
            for net in PROFILES:
                latency, energy = analyze.model(d, strategy, net)
                rec = dict(up_bytes=np.mean(raw["up"]), down_bytes=np.mean(raw["down"]),
                           mean_latency_ms=latency.mean()*1000, p95_latency_ms=np.percentile(latency,95)*1000,
                           energy_mj=energy.mean()*1000, mean_rtt=np.mean(raw["rtt"]))
                assert all(np.isfinite(v) and v>0 for v in rec.values())
                vals[app,seed,net,strategy] = rec
                rows.append(dict(workload=app,seed=seed,network=net,strategy=strategy,**rec,
                                 local_latency_ms=analyze.DEV*np.mean(d["exec"])*1000,
                                 local_energy_mj=analyze.P_CPU*analyze.DEV*np.mean(d["exec"])*1000,
                                 plan_ms=np.mean(raw["t_plan"])*1000,
                                 host_call_wall_ms=(sum(raw["call_wall_s"])+raw["close_wall_s"])*1000/30))
    dump_csv("session_metrics.csv", rows)
    dump_csv("correctness.csv", checks)
    return sorted({r["workload"] for r in rows}), vals, rows, checks


def rankings(apps, vals):
    by_app, aggregate, by_seed = [], [], []
    for grp, methods in GROUPS.items():
        for net in PROFILES:
            for met in METRICS:
                mean_ranks = {}
                for app in apps:
                    # Each of the five sessions contributes equally. P95 averages within-session quantiles.
                    costs = np.array([[vals[app,s,net,m][met] for m in methods] for s in SEEDS])
                    means = costs.mean(axis=0)
                    ranks = rankdata(means, method="average")
                    mean_ranks[app] = ranks
                    for j,m in enumerate(methods):
                        by_app.append(dict(group=grp,network=net,metric=met,workload=app,strategy=m,
                                           value=means[j],rank=ranks[j],n_strategies=len(methods)))
                    for seed, vv in zip(SEEDS,costs):
                        r = rankdata(vv,method="average")
                        for m,v,k in zip(methods,vv,r):
                            by_seed.append(dict(group=grp,network=net,metric=met,workload=app,seed=seed,
                                                strategy=m,value=v,rank=k))
                for cohort, ss in [("all_10", apps),("partial_8",[a for a in apps if a not in analyze.CONTROL])]:
                    ar = np.mean([mean_ranks[a] for a in ss],axis=0)
                    group_rank=rankdata(ar,method="average")
                    for m,v,r in zip(methods,ar,group_rank):
                        aggregate.append(dict(group=grp,cohort=cohort,network=net,metric=met,strategy=m,
                                              mean_workload_rank=v,rank_of_mean_rank=r,n_workloads=len(ss)))
    dump_csv("ranks_workload.csv",by_app)
    dump_csv("ranks_workload_seed.csv",by_seed)
    dump_csv("ranks_aggregate.csv",aggregate)
    return by_app, aggregate


def paired_effects(apps, vals):
    perapp, cohorts = [], []
    for tgt in ("SAF","SAF-noDefer"):
        for net in PROFILES:
            for met in METRICS:
                for ref in [*BASE,"best_per_seed","SAF" if tgt!="SAF" else "SAF-noDefer"]:
                    ratios = {}
                    for a in apps:
                        ts = [vals[a,s,net,tgt][met] for s in SEEDS]
                        rs = [min(vals[a,s,net,b][met] for b in BASE) if ref=="best_per_seed"
                              else vals[a,s,net,ref][met] for s in SEEDS]
                        ratios[a]=np.array(ts)/rs
                        perapp.append(dict(workload=a,network=net,metric=met,target=tgt,reference=ref,**effect(ts,rs)))
                    for cohort,ss in [("all_10", apps),("partial_8",[a for a in apps if a not in analyze.CONTROL])]:
                        rat=gmean([ratios[a] for a in ss])
                        cohorts.append(dict(cohort=cohort,network=net,metric=met,target=tgt,reference=ref,
                                            **{f"seed_{s}_pct":100*(1-r) for s,r in zip(SEEDS,rat)},
                                            **effect(rat,np.ones(5))))
    dump_csv("paired_workload_effects.csv",perapp)
    dump_csv("paired_cohort_effects.csv",cohorts)
    return perapp,cohorts


def main():
    apps, vals, rows, checks=load_sessions()
    by_app, aggregate=rankings(apps,vals)
    perapp,cohorts=paired_effects(apps,vals)
    summary=dict(n_workloads=len(apps),seeds=SEEDS,n_calls=sum(r["n_calls"] for r in checks),
                 correct_both=sum(r["both_ok"] for r in checks),return_ok=sum(r["return_ok"] for r in checks),
                 logical_state_ok=sum(r["logical_state_ok"] for r in checks),
                 final_states_ok=sum(r["final_ok"] for r in checks),n_final_states=len(checks),
                 number_of_faults=sum(r["faults"] for r in checks),targets={})
    for tgt in ("SAF","SAF-noDefer"):
        picked=[r for r in cohorts if r["network"]=="LTE" and r["metric"]=="mean_latency_ms"
                and r["target"]==tgt and r["reference"]=="best_per_seed"]
        local=[r for r in rows if r["strategy"]==tgt]
        metric="mean_latency_ms"
        wins=[]
        for s in SEEDS:
            count=0
            for app in apps:
                for net in PROFILES:
                    best=min(vals[app,s,net,m][metric] for m in BASE)
                    count+=int(vals[app,s,net,tgt][metric] < best*.995)
            wins.append(count)
        summary["targets"][tgt]=dict(lte_vs_best=picked,beats_best_mean_latency_by_over_half_percent_of_40=wins,
            faster_than_local_latency_of_40=[int(sum(r["mean_latency_ms"]<r["local_latency_ms"] for r in local if r["seed"]==s)) for s in SEEDS],
            more_efficient_than_local_of_40=[int(sum(r["energy_mj"]<r["local_energy_mj"] for r in local if r["seed"]==s)) for s in SEEDS])
    (HERE/"analysis_summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf8")
    archive_check()
    ablation_effects(apps, vals)
    paper_tables(apps,vals,by_app,aggregate)
    print(json.dumps(summary,indent=2))


def archive_check():
    """Compare raw counters across hosts for the three shared seeds, independently of estimates."""
    out=[]
    for seed in range(3):
        old={r["app"]:r for r in json.loads((SAF/"results"/f"bench_final_s{seed}.json").read_text())}
        for app,d in old.items():
            new=json.loads((HERE/"results"/f"{app}_s{seed}.json").read_text())
            for m in METHODS:
                a,b=d["strategies"][m],new["strategies"][m]
                du=np.asarray(b["up"])-a["up"]
                dd=np.asarray(b["down"])-a["down"]
                dr=np.asarray(b["rtt"])-a["rtt"]
                raw=dict(workload=app,seed=seed,strategy=m,n=30,
                         exact_bytes_rtt_calls=int(np.sum((du==0)&(dd==0)&(dr==0))),
                         within_one_byte_and_exact_rtt_calls=int(np.sum((abs(du)<=1)&(abs(dd)<=1)&(dr==0))),
                         delta_total_uplink_bytes=int(du.sum()),delta_total_downlink_bytes=int(dd.sum()),
                         rtt_mismatch_calls=int(np.count_nonzero(dr)),
                         archived_correct=a["ok"],current_correct=b["ok"],
                         archived_final_ok=int(a["final_ok"]),current_final_ok=int(b["final_ok"]))
                out.append(raw)
    dump_csv("cross_host_counts.csv",out)


def ablation_effects(apps, vals):
    out=[]
    for a in apps:
        for net in PROFILES:
            for m in METRICS:
                intact=[vals[a,s,net,"SAF"][m] for s in SEEDS]
                for variant in analyze.ABL:
                    ablated=[vals[a,s,net,variant][m] for s in SEEDS]
                    out.append(dict(workload=a,network=net,metric=m,reference=variant,target="SAF",
                                    **effect(intact,ablated)))
    dump_csv("paired_ablation_effects.csv",out)


def paper_tables(apps,vals,by_app,aggregate):
    """Compact LTE table slices for the manuscript. All networks are in the full CSVs."""
    lines=["# Five-seed LTE trace estimates","",
           "Each cost is a mean across the five seed-specific session means. Ranks use exact numerical ties and lower costs rank first. The local alternative is outside the offload comparator group.",""]
    for target,group in (("SAF","default_vs_baselines"),("SAF-noDefer","eager_vs_baselines")):
        lines.extend([f"## {target} and five offload comparators","",
                      "| Workload | Full | FieldPrune | Delta | FieldDelta | Lazy | "+target+" | Target rank |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|"])
        for app in apps:
            rr=[r for r in by_app if r["group"]==group and r["network"]=="LTE" and
                r["metric"]=="mean_latency_ms" and r["workload"]==app]
            dd={r["strategy"]:r for r in rr}
            costs=" | ".join(f"{dd[m]['value']:.2f}" for m in [*BASE,target])
            lines.append(f"| {app} | {costs} | {dd[target]['rank']:g} |")
        lines.extend(["","Mean ranks on all ten workloads for six separately ranked metrics:","",
                      "| Strategy | Uplink | Downlink | Mean latency | p95 latency | Energy | RTT |",
                      "|---|---:|---:|---:|---:|---:|---:|"])
        for m in [*BASE,target]:
            rank={r["metric"]:r["mean_workload_rank"] for r in aggregate if r["group"]==group and
                  r["cohort"]=="all_10" and r["network"]=="LTE" and r["strategy"]==m}
            nums=" | ".join(f"{rank[k]:.2f}" for k in METRICS)
            lines.append(f"| {m} | {nums} |")
        lines.append("")
    lines.extend(["## Single-switch ablation","","Mean modeled latency in milliseconds. These five strategies form a separate comparison group.","",
                  "| Workload | SAF | noCache | noRegion | noWriteSet | noDefer |","|---|---:|---:|---:|---:|---:|"])
    for app in apps:
        nums=" | ".join(f"{np.mean([vals[app,s,'LTE',m]['mean_latency_ms'] for s in SEEDS]):.2f}" for m in GROUPS["ablations"])
        lines.append(f"| {app} | {nums} |")
    (HERE/"paper_tables.md").write_text("\n".join(lines)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
