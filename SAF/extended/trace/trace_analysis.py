"""Reanalyse archived SAF sessions without rerunning, shuffling, or truncating them.

Run with Python 3, NumPy and SciPy. All paths resolve relative to this file.
Derived CSVs retain the workload and seed used for each comparison. The
published network model is checked against analyze.model at its four profiles.
"""
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SAF_DIR = HERE.parents[1]
sys.path.insert(0, str(SAF_DIR))
import analyze

BASELINES = tuple(analyze.BASE)
METHODS = ("SAF",) + BASELINES
PHASES = {"session": slice(None), "cold": slice(0, 1),
          "interior": slice(1, -1), "close": slice(-1, None)}
UPLINKS = (3, 5, 10, 20, 50, 80, 150)
RTTS = (5, 10, 20, 40, 80, 120)


def save_csv(name, records):
    with (HERE / name).open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, list(records[0]))
        w.writeheader()
        w.writerows(records)


def evaluate(components, up_mbps, down_mbps, rtt_ms, delta):
    up, down, rtts, plan, execute = components
    copy = (up + down) / analyze.SER
    client, server = delta * (plan + copy), execute + copy
    tx, rx, waiting = 8e-6 * up / up_mbps, 8e-6 * down / down_mbps, rtts * rtt_ms / 1000
    latency = client + tx + rx + waiting + server
    energy = analyze.P_CPU * client + analyze.P_TX * tx + analyze.P_RX * rx + analyze.P_IDLE * (waiting + server)
    return latency, energy


def summary_table(data):
    rows = []
    summaries = defaultdict(list)
    for seed, run in data:
        app = run["app"]
        ex = np.array(run["exec"])
        assert len(ex) == 30
        components = {}
        for name in METHODS:
            r = run["strategies"][name]
            assert r["ok"] == len(ex) and r["final_ok"]
            components[name] = (*[np.array(r[k]) for k in ("up", "down", "rtt", "t_plan")], ex)
        means = {k: np.mean(c, axis=1) for k, c in components.items()}
        summaries[app].append((seed, means))
        for net, (up, down, rtt) in analyze.NETS.items():
            by_method = {}
            for name, c in components.items():
                lat, en = evaluate(c, up, down, rtt * 1000, analyze.DEV)
                archived_lat, archived_en = analyze.model(run, name, net)
                np.testing.assert_allclose(lat, archived_lat, rtol=1e-12, atol=1e-12)
                np.testing.assert_allclose(en, archived_en, rtol=1e-12, atol=1e-12)
                by_method[name] = dict(up_bytes=c[0], down_bytes=c[1], rtt_count=c[2],
                                       latency_ms=lat * 1000, energy_mj=en * 1000)
            local = dict(latency_ms=1000 * analyze.DEV * ex, energy_mj=1000 * analyze.P_CPU * analyze.DEV * ex)
            for phase, sub in PHASES.items():
                for metric in by_method["SAF"]:
                    metric_vals = {name: float(np.mean(v[metric][sub])) for name, v in by_method.items()}
                    best = min(BASELINES, key=metric_vals.get)
                    ref, saf = metric_vals[best], metric_vals["SAF"]
                    loc = np.mean(local[metric][sub]) if metric in local else None
                    rows.append(dict(app=app, seed=seed, profile=net, phase=phase, metric=metric,
                                     **metric_vals, best_baseline=best, best_value=ref,
                                     reduction_pct=100 * (1 - saf / ref) if ref else None,
                                     local_value=loc, reduction_vs_local_pct=100 * (1 - saf / loc) if loc else None))
    save_csv("session_metrics.csv", rows)
    return rows, summaries


def sweep_grid(summaries):
    """Calculate the number of workloads faster than local at each grid point / seed.

    Pre-averaging the 30 calls is exact for this linear mean-latency model.
    Downlink is four times uplink throughout the independent bandwidth--RTT grid.
    """
    records = []
    for delta in (3, 10):
        for up in UPLINKS:
            for rtt in RTTS:
                for seed in (0, 1, 2):
                    saf_wins = base_wins = both = 0
                    for sessions in summaries.values():
                        assert sessions[seed][0] == seed
                        components = sessions[seed][1]
                        delays = {n: evaluate(c, up, 4 * up, rtt, delta)[0] for n, c in components.items()}
                        local = delta * components["SAF"][-1]
                        saf_ok = delays["SAF"] < local
                        base_ok = min(delays[n] for n in BASELINES) < local
                        saf_wins += int(saf_ok)
                        base_wins += int(base_ok)
                        both += int(saf_ok and base_ok)
                    records.append(dict(delta=delta, up_mbps=up, down_mbps=4 * up, rtt_ms=rtt, seed=seed,
                                        saf_faster_than_local=saf_wins, any_baseline_faster_than_local=base_wins,
                                        both_faster_than_local=both))
    save_csv("bandwidth_rtt_grid.csv", records)
    return records


def report(rows, grid):
    session = [r for r in rows if r["phase"] == "session" and r["metric"] == "latency_ms"]
    result = {}
    for seed in (0, 1, 2):
        ss = [r for r in session if r["seed"] == seed]
        partial = [r for r in ss if r["profile"] == "LTE" and r["app"] not in analyze.CONTROL]
        gm = 100 * (1 - np.exp(np.mean([np.log(r["SAF"] / r["best_value"]) for r in partial])))
        result[str(seed)] = {
            "faster_than_local_of_40": sum(int(r["SAF"] < r["local_value"]) for r in ss),
            "any_baseline_faster_than_local_of_40": sum(int(r["best_value"] < r["local_value"]) for r in ss),
            "strict_gt_half_percent_vs_best_of_40": sum(int(r["reduction_pct"] > 0.5) for r in ss),
            "partial_apps_lte_geo_reduction_pct_vs_best": float(gm)}
    phase_data = defaultdict(list)
    for r in rows:
        if r["profile"] == "LTE" and r["metric"] == "latency_ms":
            phase_data[r["app"] + "/" + r["phase"]].append(r["reduction_pct"])
    median_by_phase = {k: round(float(np.median(v)), 3) for k, v in phase_data.items()}
    result["median_seed_lte_reduction_pct_by_phase"] = median_by_phase
    result["grid_seed_records"] = len(grid)
    result["grid_unique_coordinates"] = len({(r["delta"], r["up_mbps"], r["rtt_ms"]) for r in grid})
    return result


def main():
    data, hashes = [], {}
    for seed in range(3):
        path = SAF_DIR / "results" / f"bench_final_s{seed}.json"
        payload = path.read_bytes()
        hashes[path.name] = hashlib.sha256(payload).hexdigest()
        data.extend((seed, app) for app in json.loads(payload))
    rows, summaries = summary_table(data)
    grid = sweep_grid(summaries)
    stats = report(rows, grid)
    stats["input_sha256"] = hashes
    (HERE / "trace_summary.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf8")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
