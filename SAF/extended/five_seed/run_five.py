"""Execute the original ten strategies with per-call provenance and checks.

python -B SAF/extended/five_seed/run_five.py --workers 5
"""
import argparse
import concurrent.futures
import hashlib
import json
import multiprocessing
import os
import pickle
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"

import numpy as np
import psutil
import scipy

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
OUT = HERE / "results"
sys.path.insert(0, str(SAF))
import apps
import bench
import footprint
import runtime


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic_dump(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf8")
    tmp.replace(path)


def digest_return(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def source_hashes():
    paths = [SAF / name for name in ("apps.py", "bench.py", "runtime.py", "footprint.py", "analyze.py")]
    paths.append(Path(__file__))
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def pin_worker(queue):
    cpus = queue.get()
    if cpus:
        psutil.Process().cpu_affinity(cpus)


def measure(app_name, seed):
    """Mirror bench.run_app's order and checks, and retain separate call/close costs."""
    path = OUT / f"{app_name}_s{seed}.json"
    cls = next(cls for cls in apps.APPS if cls.__name__ == app_name)
    analyzer = footprint.Analyzer(getattr(cls, cls.OFFLOAD))
    method = getattr(cls, cls.OFFLOAD)
    reference = cls(np.random.default_rng(seed))
    truth = []
    start = now()
    for i in range(bench.N_CALLS):
        args = reference.client_step(i, np.random.default_rng([seed, i]))
        before = time.perf_counter()
        value = method(reference, *args)
        elapsed = time.perf_counter() - before
        truth.append((value, runtime.digest(reference), elapsed))
    rec = dict(app=app_name, seed=seed, started_utc=start, affinity=psutil.Process().cpu_affinity(),
               analysis_ms=analyzer.analysis_time * 1000, fallback=analyzer.fallback,
               exec=[x[2] for x in truth], reference_returns_sha256=[digest_return(x[0]) for x in truth],
               reference_state_digests=[x[1] for x in truth], strategies={},
               source_hashes=source_hashes())
    for name, make in runtime.STRATEGIES.items():
        client = cls(np.random.default_rng(seed))
        session = make(cls, analyzer)
        r = {k: [] for k in ("up", "down", "rtt", "t_plan", "call_wall_s", "return_ok", "state_ok", "faults_by_call")}
        for i, (value, digest, _) in enumerate(truth):
            args = client.client_step(i, np.random.default_rng([seed, i]))
            before = time.perf_counter()
            result = session.call(client, args)
            r["call_wall_s"].append(time.perf_counter() - before)
            logical = session.logical_digest(client) if hasattr(session, "logical_digest") else runtime.digest(client)
            r["return_ok"].append(bool(runtime.deep_equal(result.ret, value)))
            r["state_ok"].append(logical == digest)
            r["up"].append(int(result.up))
            r["down"].append(int(result.down))
            r["rtt"].append(int(result.rtt))
            r["t_plan"].append(float(result.t_plan))
            r["faults_by_call"].append(int(result.faults))
        before = time.perf_counter()
        close_bytes = session.finish(client) if hasattr(session, "finish") else 0
        r["close_wall_s"] = time.perf_counter() - before
        r["close_bytes"] = int(close_bytes)
        r["down"][-1] += r["close_bytes"]
        r["final_digest"] = runtime.digest(client)
        r["final_ok"] = r["final_digest"] == truth[-1][1]
        r["ok"] = sum(a and b for a, b in zip(r["return_ok"], r["state_ok"]))
        r["faults"] = sum(r["faults_by_call"])
        rec["strategies"][name] = r
    rec["ended_utc"] = now()
    atomic_dump(path, rec)
    return app_name, seed, sum(r["ok"] for r in rec["strategies"].values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=5)
    cfg = parser.parse_args()
    if not 1 <= cfg.workers <= 12:
        parser.error("Select between one and twelve worker processes")
    OUT.mkdir(exist_ok=True)
    # Schedule longest sessions first, so the last seed does not become a long tail.
    archive = json.loads((SAF / "results/bench_final_s0.json").read_text())
    workloads = sorted(archive, key=lambda a: sum(r["wall"] for r in a["strategies"].values()), reverse=True)
    cpus = psutil.Process().cpu_affinity()
    prefer = cpus[len(cpus)//2::2] + cpus[::2] + cpus
    chosen = list(dict.fromkeys(prefer))[:cfg.workers]
    ctx = multiprocessing.get_context("spawn")
    assignments = ctx.Queue()
    for j in range(cfg.workers):
        assignments.put([chosen[j % len(chosen)]])
    hashes = source_hashes()
    metadata = dict(started_utc=now(), python=sys.version, platform=platform.platform(), numpy=np.__version__,
                    scipy=scipy.__version__, logical_cpus=os.cpu_count(), cpu_assignments=chosen,
                    workers=cfg.workers, seeds=list(range(5)), calls_per_seed=bench.N_CALLS,
                    strategies=list(runtime.STRATEGIES), sources=hashes,
                    blas_build=np.show_config(mode="dicts")["Build Dependencies"]["blas"],
                    thread_env={k: os.environ[k] for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")},
                    host_cpu=platform.processor(), memory_bytes=psutil.virtual_memory().total)
    jobs = []
    for row in workloads:
        for seed in range(5):
            app = row["app"]
            path = OUT / f"{app}_s{seed}.json"
            if path.exists():
                saved = json.loads(path.read_text(encoding="utf8"))
                if saved.get("source_hashes") != hashes or set(saved["strategies"]) != set(runtime.STRATEGIES):
                    raise ValueError(f"Incompatible checkpoint: {path}")
            else:
                jobs.append((app, seed))
    env_path = OUT / "environment.json"
    if not env_path.exists():
        atomic_dump(env_path, metadata)
    print(f"{now()} running {len(jobs)} workload-seed jobs on {chosen}", flush=True)
    with concurrent.futures.ProcessPoolExecutor(cfg.workers, mp_context=ctx, initializer=pin_worker,
                                                initargs=(assignments,)) as pool:
        fs = [pool.submit(measure, app, seed) for app, seed in jobs]
        for f in concurrent.futures.as_completed(fs):
            print(now(), *f.result(), flush=True)
    print(f"{now()} finished", flush=True)


if __name__ == "__main__":
    main()
