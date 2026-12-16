"""Cold, independent equal-page cache replays. Run on Linux or from WSL."""
import argparse
import csv
import hashlib
import heapq
import json
import os
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path
import re
from statistics import mean
import subprocess

from policy_worker import command

HERE = Path(__file__).resolve().parent
POLICIES = ("FIFO", "LRU", "CLOCK", "LFU", "ARC", "SIEVE", "3L", "S4FIFO")


def optimal_misses(reads, capacity):
    """Offline MIN for equal pages allowing a miss to bypass admission."""
    end = len(reads)
    following = {}
    next_use = [end] * end
    for i in range(end - 1, -1, -1):
        page = reads[i]
        next_use[i] = following.get(page, end)
        following[page] = i
    heap, residents = [], {}
    misses = 0
    for i, page in enumerate(reads):
        if page not in residents:
            misses += 1
            if len(residents) == capacity:
                negative, old = heap[0]
                while residents.get(old) != -negative:
                    heapq.heappop(heap)
                    negative, old = heap[0]
                # The incoming page competes with all current residents.
                if next_use[i] >= -negative:
                    continue
                heapq.heappop(heap)
                del residents[old]
        residents[page] = next_use[i]
        heapq.heappush(heap, (-next_use[i], page))
    return misses


def measure(job):
    summary, reads, payload, policy = job
    run = subprocess.run(command([policy, str(summary["capacity_pages"]), "--counts"]),
                         input=payload, capture_output=True, env={**os.environ, "OMP_NUM_THREADS": "1"})
    if run.returncode:
        raise RuntimeError(f"{policy} {summary} failed: {run.stderr[-1500:]!r}")
    misses = int(run.stdout)
    audit = re.search(rb"SAF_POLICY_AUDIT (\d+) (\d+) (\d+)", run.stderr)
    if not audit:
        raise RuntimeError("native audit counters missing")
    attempts, predictions, boosters = map(int, audit.groups())
    if not summary["optimal_misses"] <= misses <= len(reads):
        raise RuntimeError("equal-page offline bound violated")
    return {**summary, "policy": policy, "misses": misses, "miss_ratio": misses / len(reads),
            "s4_attempts": attempts, "s4_predictions": predictions, "three_l_boosters": boosters}


def rank(rows, key):
    rows.sort(key=lambda row: row[key])
    count = 0
    for _, tied in groupby(rows, key=lambda row: row[key]):
        tied = list(tied)
        for row in tied:
            row["rank"] = count + (len(tied) + 1) / 2
        count += len(tied)


def write_csv(name, rows):
    with (HERE / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cloud_traces", type=Path)
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    paths = [(HERE.parent / "workloads/demand_traces.json", (4, 16, 32)),
             (args.cloud_traces, (128, 512, 2048, 8192))]
    jobs = []
    for path, capacities in paths:
        raw = path.read_bytes()
        traces = json.loads(raw)
        assert traces["block_bytes"] == 4096
        for session in traces["sessions"].values():
            reads = session["reads"]
            payload = (json.dumps(reads, separators=(",", ":")) + "\n").encode("ascii")
            for cap in capacities:
                optimal = optimal_misses(reads, cap)
                summary = dict(dataset=session["dataset"], seed=session["seed"], capacity_pages=cap,
                               requests=len(reads), distinct_pages=len(set(reads)), optimal_misses=optimal,
                               sha256_reads=hashlib.sha256(payload).hexdigest())
                jobs.extend((summary, reads, payload, policy) for policy in POLICIES)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(measure, jobs))
    per_seed = lambda r: (r["dataset"], r["seed"], r["capacity_pages"])
    for _, grouped in groupby(sorted(rows, key=per_seed), key=per_seed):
        rank(list(grouped), "misses")
    write_csv("policy_sessions.csv", sorted(rows, key=lambda r: (*per_seed(r), r["rank"], r["policy"])))
    forms = lambda r: (r["dataset"], r["capacity_pages"], r["policy"])
    aggregate = []
    for (dataset, cap, policy), grouped in groupby(sorted(rows, key=forms), key=forms):
        group = list(grouped)
        assert len(group) == 5
        aggregate.append(dict(dataset=dataset, capacity_pages=cap, policy=policy,
                              mean_miss_ratio=mean(r["miss_ratio"] for r in group),
                              mean_seed_rank=mean(r["rank"] for r in group),
                              misses=sum(r["misses"] for r in group),
                              requests=sum(r["requests"] for r in group),
                              s4_predictions=sum(r["s4_predictions"] for r in group),
                              three_l_boosters=sum(r["three_l_boosters"] for r in group)))
    by_setting = lambda r: (r["dataset"], r["capacity_pages"])
    for _, group in groupby(aggregate, key=by_setting):
        rank(list(group), "mean_miss_ratio")
    write_csv("policy_ranks.csv", sorted(aggregate, key=lambda r: (*by_setting(r), r["rank"], r["policy"])))
    print(f"Recorded {len(rows)} cold-cache sessions and {len(aggregate)} policy summaries.")


if __name__ == "__main__":
    main()
