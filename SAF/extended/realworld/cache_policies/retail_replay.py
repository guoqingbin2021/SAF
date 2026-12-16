"""Replay actual packed latent-factor row reads using the eight native policies."""
import argparse
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path
from statistics import mean

from replay_policies import POLICIES, measure, optimal_misses, rank, write_csv

CAPACITIES = (16, 64, 128, 256)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--lifetime", action="store_true", help="record one uninterrupted model history")
    args = parser.parse_args()
    blob = args.traces.read_bytes()
    traces = json.loads(gzip.decompress(blob) if args.traces.suffix == ".gz" else blob)
    expected_sessions = 1 if args.lifetime else 5
    assert traces["block_bytes"] == 4096 and len(traces["sessions"]) == expected_sessions
    jobs = []
    for session in traces["sessions"].values():
        reads = session["reads"]
        payload = (json.dumps(reads, separators=(",", ":")) + "\n").encode("ascii")
        for cap in CAPACITIES:
            summary = dict(dataset=session["dataset"],seed=session["seed"],capacity_pages=cap,
                           requests=len(reads),distinct_pages=len(set(reads)),optimal_misses=optimal_misses(reads,cap),
                           sha256_reads=hashlib.sha256(payload).hexdigest())
            jobs.extend((summary,reads,payload,policy) for policy in POLICIES)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(measure,jobs))
    per_seed = lambda r: (r["seed"], r["capacity_pages"])
    for _, group in groupby(sorted(rows,key=per_seed),key=per_seed):
        rank(list(group), "misses")
    output = "retail_lifetime" if args.lifetime else "retail_sessions"
    write_csv(output+".csv",sorted(rows,key=lambda r:(*per_seed(r),r["rank"],r["policy"])))
    if args.lifetime:
        print(f"Recorded {len(rows)} policy/capacity combinations on the uninterrupted history.")
        return
    aggregate=[]
    by_policy = lambda r:(r["capacity_pages"],r["policy"])
    for (cap,policy), group in groupby(sorted(rows,key=by_policy),key=by_policy):
        group=list(group)
        aggregate.append(dict(capacity_pages=cap, policy=policy, mean_miss_ratio=mean(r["miss_ratio"] for r in group),
                              mean_seed_rank=mean(r["rank"] for r in group), misses=sum(r["misses"] for r in group),
                              requests=sum(r["requests"] for r in group), s4_predictions=sum(r["s4_predictions"] for r in group),
                              three_l_boosters=sum(r["three_l_boosters"] for r in group)))
    for _,group in groupby(aggregate,key=lambda r:r["capacity_pages"]):
        rank(list(group),"mean_miss_ratio")
    write_csv("retail_ranks.csv",sorted(aggregate,key=lambda r:(r["capacity_pages"],r["rank"],r["policy"])))
    print(f"Recorded {len(rows)} sessions and {len(aggregate)} policy summaries.")


if __name__ == "__main__":
    main()
