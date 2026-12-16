"""Time the original read-only workloads over an authenticated local two-process TCP session."""
import argparse
import hashlib
import json
import multiprocessing as mp
import os
import pickle
import platform
import random
import secrets
import socket
import struct
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BLAS_VARS = ("MKL_NUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS")
for name in BLAS_VARS:
    os.environ[name] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
sys.path.insert(0, str(SAF))
import apps
import footprint
import runtime

CLASSES = {cls.__name__: cls for cls in (apps.SensorAnomaly, apps.Planner)}
METHODS = ("FullRoundTrip", "FullInput", "PlanRead")
HEADER = struct.Struct("!Q")


def read_exact(conn, size):
    data = bytearray(size)
    view = memoryview(data)
    while view:
        count = conn.recv_into(view)
        if count == 0:
            raise EOFError("Peer closed a partial frame")
        view = view[count:]
    return data


def send_frame(conn, obj):
    payload = pickle.dumps(obj, protocol=5)
    conn.sendall(HEADER.pack(len(payload)))
    conn.sendall(payload)
    return HEADER.size + len(payload)


def receive_frame(conn):
    size, = HEADER.unpack(read_exact(conn, HEADER.size))
    return pickle.loads(read_exact(conn, size)), HEADER.size + size


def select_regions(analyzer, obj, args):
    """Encode direct scalar reads and basic-slice reads on top-level ndarray fields."""
    fields, arrays, seen = {}, {}, set()
    for path, mode in analyzer.plan(obj, args):
        if mode != "r" or not path or path[0][0] != "a" or len(path) > 2:
            raise ValueError(f"Outside read-only adapter scope: {path}, mode {mode}")
        name = path[0][1]
        value = getattr(obj, name)
        if len(path) == 1:
            fields[name] = value
            continue
        op, selection = path[1]
        components = selection if isinstance(selection, tuple) else (selection,)
        if (op != "s" or not isinstance(value, np.ndarray) or
                not all(index is None or isinstance(index, (slice, int, np.integer)) for index in components)):
            raise ValueError(f"Unsupported selection on {name}: {selection}")
        key = (name, repr(selection))
        if key in seen:
            continue
        seen.add(key)
        if name not in arrays:
            arrays[name] = (value.shape, value.dtype.str, [])
        arrays[name][2].append((selection, value[selection]))
    return fields, arrays


def restore_regions(cls, packed):
    obj = cls.__new__(cls)
    fields, arrays = packed
    obj.__dict__.update(fields)
    for name, (shape, dtype, pieces) in arrays.items():
        if name in fields:
            continue
        arr = np.zeros(shape, dtype=dtype)
        for selection, data in pieces:
            arr[selection] = data
        setattr(obj, name, arr)
    return obj


def worker(port, token):
    with socket.create_connection(("127.0.0.1", port), timeout=180) as conn:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.sendall(token)
        while True:
            request, _ = receive_frame(conn)
            if request is None:
                return
            method, app, args, state = request
            cls = CLASSES[app]
            obj = restore_regions(cls, state) if method == "PlanRead" else state
            result = getattr(obj, cls.OFFLOAD)(*args)
            send_frame(conn, (result, obj if method == "FullRoundTrip" else None))


def invoke(conn, method, app, obj, args, analyzer):
    start = time.perf_counter_ns()
    state = select_regions(analyzer, obj, args) if method == "PlanRead" else obj
    up = send_frame(conn, (method, app, args, state))
    (value, returned_state), down = receive_frame(conn)
    if method == "FullRoundTrip":
        obj.__dict__.update(returned_state.__dict__)
    elapsed = time.perf_counter_ns() - start
    return value, up, down, elapsed


def run_trace(conn, app, seed, count):
    cls = CLASSES[app]
    analyzer = footprint.Analyzer(getattr(cls, cls.OFFLOAD))
    if analyzer.fallback:
        raise ValueError("Selected workload requires fallback")
    reference = cls(np.random.default_rng(seed))
    clients = {m: cls(np.random.default_rng(seed)) for m in METHODS}
    rows = []
    # Each seed starts with one separate, unreported call, then the measured sequence.
    for i in range(count + 1):
        args = reference.client_step(i, np.random.default_rng([seed, i]))
        expected = getattr(reference, cls.OFFLOAD)(*args)
        expected_digest = runtime.digest(reference)
        order = list(METHODS)
        random.Random(f"{app}/{seed}/{i}").shuffle(order)
        for ordinal, method in enumerate(order):
            obj = clients[method]
            local_args = obj.client_step(i, np.random.default_rng([seed, i]))
            result, up, down, elapsed = invoke(conn, method, app, obj, local_args, analyzer)
            value_ok = bool(runtime.deep_equal(result, expected))
            state_ok = runtime.digest(obj) == expected_digest
            if not (value_ok and state_ok):
                raise ValueError(f"Divergence on {app}/{seed}/{i}/{method}")
            if i:
                rows.append(dict(app=app, seed=seed, call=i, order=ordinal, method=method,
                                 ns=elapsed, up_bytes=up, down_bytes=down,
                                 return_ok=value_ok, client_state_ok=state_ok))
    return rows, analyzer.plan_src, analyzer.analysis_time


def summarize(rows):
    summary = []
    for app in CLASSES:
        for method in METHODS:
            sample = [r for r in rows if r["app"] == app and r["method"] == method]
            ms = np.array([r["ns"] for r in sample]) * 1e-6
            seeds = sorted({r["seed"] for r in sample})
            summary.append(dict(app=app, method=method, n=len(sample), mean_ms=float(ms.mean()),
                                p50_ms=float(np.median(ms)), p95_ms=float(np.percentile(ms, 95)),
                                mean_up_bytes=float(np.mean([r["up_bytes"] for r in sample])),
                                mean_down_bytes=float(np.mean([r["down_bytes"] for r in sample])),
                                mean_ms_by_seed={s: float(np.mean([r["ns"] for r in sample
                                                                 if r["seed"] == s])) / 1e6 for s in seeds}))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, default=10)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    parser.add_argument("--output", type=Path, default=HERE / "tcp_results.json")
    cfg = parser.parse_args()
    if cfg.calls <= 0 or not cfg.seeds or len(set(cfg.seeds)) != len(cfg.seeds):
        parser.error("Specify positive calls and distinct seeds")
    rows, plans, plan_build_ms = [], {}, {}
    start_utc = datetime.now(timezone.utc).isoformat()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(180)
        token = secrets.token_bytes(32)
        proc = mp.get_context("spawn").Process(target=worker, args=(listener.getsockname()[1], token))
        proc.start()
        try:
            conn, _ = listener.accept()
            with conn:
                conn.settimeout(180)
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                if not secrets.compare_digest(token, read_exact(conn, len(token))):
                    raise ValueError("Unexpected TCP peer")
                for app in CLASSES:
                    for seed in cfg.seeds:
                        trace, plan, duration = run_trace(conn, app, seed, cfg.calls)
                        rows.extend(trace)
                        plans[app] = plan
                        plan_build_ms.setdefault(app, []).append(duration * 1000)
                        print(f"{app}, seed {seed}: {len(trace)} verified calls", flush=True)
                send_frame(conn, None)
        finally:
            proc.join(10)
            if proc.is_alive():
                proc.terminate()
                proc.join()
    if proc.exitcode != 0:
        raise RuntimeError(f"Worker exited with status {proc.exitcode}")
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
              (Path(__file__), SAF / "apps.py", SAF / "footprint.py", SAF / "runtime.py")}
    summary = summarize(rows)
    cpu_name = platform.processor()
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu_name = winreg.QueryValueEx(key, "ProcessorNameString")[0]
    output = dict(started_utc=start_utc, ended_utc=datetime.now(timezone.utc).isoformat(),
                  platform=platform.platform(), processor=cpu_name, python=sys.version,
                  executable=sys.executable, numpy=np.__version__, cpu_count=os.cpu_count(),
                  thread_settings={v: os.environ[v] for v in BLAS_VARS},
                  blas_build=np.show_config(mode="dicts")["Build Dependencies"]["blas"],
                  calls_per_seed=cfg.calls, seeds=cfg.seeds, warmup_calls_per_seed=1,
                  pickle_protocol=5, header_bytes=HEADER.size, plans=plans, plan_build_ms=plan_build_ms,
                  sha256=hashes, rows=rows, summary=summary)
    cfg.output.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    for entry in summary:
        print(entry)


if __name__ == "__main__":
    main()
