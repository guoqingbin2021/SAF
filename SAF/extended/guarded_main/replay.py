"""Run the guarded eager-write-back candidate on the ten archived application traces."""
import argparse
import hashlib
import json
import multiprocessing
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

LIMITS = ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS")
for variable in LIMITS:
    os.environ[variable] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
sys.path[:0] = [str(SAF), str(HERE.parent / "oracle")]
import apps
import footprint
import runtime
from direct_guard import DirectGuard


def json_value(value):
    if isinstance(value, np.ndarray):
        return dict(dtype=str(value.dtype), shape=list(value.shape), values=value.tolist())
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (list, tuple)):
        return [json_value(v) for v in value]
    return value


def run_case(name, seed, output):
    archive_path = SAF / "results" / f"bench_final_s{seed}.json"
    archived = next(r for r in json.loads(archive_path.read_text()) if r["app"] == name)
    old = archived["strategies"]["SAF-noDefer"]
    cls = getattr(apps, name)
    fn = getattr(cls, cls.OFFLOAD)
    analysis = footprint.Analyzer(fn)
    start = time.perf_counter_ns()
    guard = DirectGuard(fn, analysis)
    guard_ns = time.perf_counter_ns() - start
    session = guard.session(cls, defer=False)
    ref = cls(np.random.default_rng(seed))
    client = cls(np.random.default_rng(seed))
    rows = []
    n = len(old["up"])
    for i in range(n):
        t = time.perf_counter_ns()
        args = ref.client_step(i, np.random.default_rng([seed, i]))
        state_at_entry = runtime.digest(ref)
        expected = fn(ref, *args)
        reference_state = runtime.digest(ref)
        ref_path_ns = time.perf_counter_ns() - t
        other_args = client.client_step(i, np.random.default_rng([seed, i]))
        t = time.perf_counter_ns()
        result = session.call(client, other_args)
        duration_ns = time.perf_counter_ns() - t
        logical = session.logical_digest(client) if hasattr(session, "logical_digest") else runtime.digest(client)
        rows.append(dict(call=i, input_reference_digest=state_at_entry, expected=json_value(expected),
                         returned=json_value(result.ret), return_ok=bool(runtime.deep_equal(result.ret, expected)),
                         expected_state=reference_state, logical_state=logical, state_ok=logical == reference_state,
                         faults=result.faults, up=int(result.up), down=int(result.down), rtt=int(result.rtt),
                         archive_up=old["up"][i], archive_down=old["down"][i], archive_rtt=old["rtt"][i],
                         call_path_ns=duration_ns, reference_step_execution_digest_ns=ref_path_ns,
                         t_plan_s=float(result.t_plan)))
    finish_bytes = int(session.finish(client)) if hasattr(session, "finish") else 0
    rows[-1]["down"] += finish_bytes
    final = runtime.digest(client)
    record = dict(app=name, seed=seed, fields=guard.fields, guard_ns=guard_ns, analysis_s=analysis.analysis_time,
                  pid=os.getpid(), calls=n, archive_file=archive_path.name, archive_final_ok=old["final_ok"],
                  finish_bytes=finish_bytes, final_client_state=final, final_reference_state=reference_state,
                  final_ok=final == reference_state, rows=rows)
    file = output / f"{name}_s{seed}.json"
    file.write_text(json.dumps(record, ensure_ascii=True, separators=(",", ":"), allow_nan=False) + "\n",
                    encoding="utf-8")
    return dict(app=name, seed=seed, calls=n, both_ok=sum(r["return_ok"] and r["state_ok"] for r in rows),
                archive_updown_match=sum(r["up"] == r["archive_up"] and r["down"] == r["archive_down"] for r in rows),
                final_ok=record["final_ok"], faults=sum(r["faults"] for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    cfg = parser.parse_args()
    if cfg.workers < 1:
        parser.error("Use a positive worker count")
    cfg.out.mkdir(parents=True, exist_ok=True)
    start = datetime.now(timezone.utc).isoformat()
    records = []
    # Start the expensive object-graph workloads early to reduce idle time near completion.
    names = ["IntentAssistant", "KalmanTracker"] + [c.__name__ for c in apps.APPS
            if c.__name__ not in ("IntentAssistant", "KalmanTracker")]
    with ProcessPoolExecutor(max_workers=cfg.workers, mp_context=multiprocessing.get_context("spawn")) as workers:
        futures = [workers.submit(run_case, name, seed, cfg.out) for name in names for seed in range(3)]
        for future in as_completed(futures):
            row = future.result()
            records.append(row)
            print(row, flush=True)
    sources = [Path(__file__), HERE.parent / "oracle" / "direct_guard.py"]
    sources += [SAF / n for n in ("apps.py", "runtime.py", "footprint.py", "analyze.py")]
    sources += [SAF / "results" / f"bench_final_s{s}.json" for s in range(3)]
    environment = dict(started_utc=start, ended_utc=datetime.now(timezone.utc).isoformat(),
                       platform=platform.platform(), processor=platform.processor(), python=sys.version,
                       numpy=np.__version__, blas=np.show_config(mode="dicts")["Build Dependencies"]["blas"],
                       workers=cfg.workers, blas_limits={k:os.environ[k] for k in LIMITS}, seeds=[0,1,2],
                       sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
                       cases=sorted(records, key=lambda r:(r["app"],r["seed"])))
    (cfg.out / "environment.json").write_text(json.dumps(environment, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
