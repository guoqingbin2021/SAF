"""Recover the paired blocks behind the two kernel studies and library queries.

Run with Python 3.10+ from anywhere in the extracted experiment tree.
This script reads v3 traces and writes only legacy.csv beside itself. Each
comparison has five pairs; neither calls nor replay timings are replications.
Kernel and manual times are per-call window means, library times are totals
for 32 calls. Do not pool the experiments or overlapping 96/320 windows.
"""

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import fmean, median

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "SAF/extended/v3/live").is_dir())
V3 = ROOT / "SAF/extended/v3"
SEEDS = (0, 1, 2, 3, 4)
QUERY_SEEDS = (11, 23, 37, 53, 71)


def table(name):
    with (V3 / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def pair(group, contrast, seed, method, control, source):
    assert all(x > 0 and math.isfinite(x) for x in (method, control))
    return (group, contrast, seed, method, control, source.relative_to(ROOT).as_posix())


def kernels(group, length):
    manual = group == "manual"
    if manual:
        path = V3 / f"setup/runs{length}.json"
        protocols = ("Compiled", "HandPages")
        summary = {(r["dataset"], r["protocol"]): r for r in table("setup/table.csv")
                   if int(r["calls"]) == length}
    else:
        path = V3 / f"live/tcp{length}.json"
        protocols = ("CompiledPlan4K", "StaticCell4K")
        summary = {(r["dataset"], r["protocol"]): r for r in table("live/windows_pooled.csv")
                   if r["file"] == path.name and r["phase"] == "prefix"
                   and int(r["last_call"]) == length}
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["calls"] == length and raw["repeats"] == 3
    assert sorted(raw["seeds"]) == list(SEEDS) and len(raw["sessions"]) == 30
    for dataset in ("optdigits", "bikeshare"):
        sessions = [s for s in raw["sessions"] if s["dataset"] == dataset]
        if manual:
            # Setup was paid where incurred, once per dataset/length layout.
            assert sum(s["first_layout"] for s in sessions) == 1
        measurements = []
        sources = set()
        for seed in SEEDS:
            reps = [s for s in sessions if s["seed"] == seed]
            assert sorted(s["rep"] for s in reps) == [0, 1, 2]
            ns = [0, 0]
            sequence = None
            for session in reps:
                for i, protocol in enumerate(protocols):
                    calls = sorted((r for r in session["rows"] if r["protocol"] == protocol),
                                   key=lambda r: r["call"])
                    assert [r["call"] for r in calls] == list(range(length))
                    assert all(r["ok"] and r["ns"] > 0 for r in calls)
                    ids = [r["source"] for r in calls]
                    if sequence is None:
                        sequence = ids
                    assert sequence == ids
                    ns[i] += sum(r["ns"] for r in calls)
                if manual:
                    ns[0] += session["compiler_ns"]
            assert len(set(sequence)) == length and not sources.intersection(sequence)
            sources.update(sequence)
            times = [x / (3 * length * 1_000_000) for x in ns]
            measurements.append(times)
            yield pair(group, f"{dataset}_{length}", seed, *times, path)
        key = "with_setup" if manual else "mean_ms"
        key_wins = "wins_HandPages" if manual else "mean_ms_wins"
        means = [fmean(col) for col in zip(*measurements)]
        for t, protocol in zip(means, protocols):
            assert math.isclose(t, float(summary[dataset, protocol][key]), abs_tol=1e-12)
        wins = sum(x < y for x, y in measurements)
        assert wins == int(summary[dataset, protocols[0]][key_wins])
        print(group, dataset, length, "mean ms", *[round(x, 7) for x in means],
              "pooled saving (%)", round(100 * (1 - means[0] / means[1]), 3), "wins", wins)


def queries():
    by_method = table("openapps/by_method.csv")
    by_seed = {(r["method"], int(r["seed"])): r for r in table("openapps/by_seed.csv")}
    assert len(by_method) == 15 and len(by_seed) == 75
    protocols = ("PlanCached", "FullCached")
    blocks = defaultdict(list)
    for seed in QUERY_SEEDS:
        for row in table(f"openapps/traces-{seed}.csv"):
            assert int(row["seed"]) == seed and row["match"] == row["read_only"] == "1"
            if row["variant"] in protocols:
                blocks[row["receiver_method"], seed, row["variant"]].append(row)
    assert len(blocks) == 150
    ratios = []
    for method_row in by_method:
        method = method_row["method"]
        results = []
        for seed in QUERY_SEEDS:
            measurements = []
            for protocol in protocols:
                rows = blocks[method, seed, protocol]
                assert sorted(int(r["call"]) for r in rows) == list(range(32))
                total_us = round(sum(float(r["us"]) for r in rows), 2)
                assert total_us == float(by_seed[method, seed][protocol + "_us"])
                measurements.append(total_us / 1_000)
            results.append(measurements)
            yield pair("readonly", method, seed, *measurements, V3 / f"openapps/traces-{seed}.csv")
        ratio = round(median(y / x for x, y in results), 6)
        assert ratio == float(method_row["FullCached_over_PlanCached_us"])
        ratios.append(ratio)
    print("readonly control/method median", median(ratios),
          "methods above one", sum(x > 1 for x in ratios))


def main():
    rows = [p for group in ("kernel", "manual") for n in (96, 320) for p in kernels(group, n)]
    rows.extend(queries())
    assert len(rows) == 115 == len({p[:3] for p in rows})
    with (HERE / "legacy.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("group", "contrast", "seed", "method_ms", "control_ms", "source"))
        writer.writerows(rows)


if __name__ == "__main__":
    main()
