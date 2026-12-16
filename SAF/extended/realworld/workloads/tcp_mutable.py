"""Measure mutable real-record sessions using a client and a separate empty TCP worker."""

import argparse
import base64
import copy
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import pickle
import platform
import random
import secrets
import socket
import sys
import time

for var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[var] = "1"
import numpy as np
from workloads import CALLS, CLASSES, DATASETS, HERE, PAGE, SEEDS, apply_edits, make_session, schema

SAF = HERE.parents[2]
sys.path[:0] = [str(SAF), str(SAF / "extended" / "oracle"), str(SAF / "extended" / "tcp")]
from direct_guard import DirectGuard
from footprint import Analyzer
import runtime
from tcp_bench import read_exact, receive_frame, send_frame

PROTOCOLS = ("FullRoundTrip", "FullInputEager", "PageDelta4K", "GuardedPlanEager4K")


def buffer(obj, name):
    return getattr(obj, name).reshape(-1).view(np.uint8)


def all_pages(obj):
    for field, array in sorted(vars(obj).items()):
        for idx in range((array.nbytes + PAGE - 1) // PAGE):
            yield field, idx


def get_bytes(obj, name, idx):
    return buffer(obj, name)[idx * PAGE : (idx + 1) * PAGE].tobytes()


def put_bytes(obj, name, idx, payload):
    buffer(obj, name)[idx * PAGE : (idx + 1) * PAGE] = np.frombuffer(payload, np.uint8)


def select(obj, guard, args):
    """These kernels use row reads and exact scalar writes to top-level array fields."""
    pages, writes = set(), set()
    for u in runtime.units_of(obj, guard.plan(obj, args)):
        if u.kind != "arr" or len(u.lp) != 1 or u.cols is not None:
            raise ValueError(f"Unsupported plan entry {u.kind}, {u.lp}")
        field = u.lp[0][1]
        arr = getattr(obj, field)
        rows = range(arr.shape[0]) if u.rows is None else u.rows
        if u.mode in ("r", "rw") or not u.exact:
            row_bytes = arr.strides[0]
            for row in rows:
                start = int(row) * row_bytes
                pages.update(
                    (field, i) for i in range(start // PAGE, (start + row_bytes - 1) // PAGE + 1)
                )
        if u.mode in ("w", "rw"):
            if not u.exact or arr.ndim != 1:
                raise ValueError("This adapter supports exact scalar vector write-back")
            writes.update((field, int(row)) for row in rows)
    return sorted(pages), sorted(writes)


def skeleton(dataset, shape):
    # The worker has never seen any array values on this route. Poison unfilled memory.
    obj = CLASSES[dataset]()
    for name, (dims, dtype) in shape.items():
        dt = np.dtype(dtype)
        default = np.nan if dt.kind == "f" else np.iinfo(dt).max
        setattr(obj, name, np.full(dims, default, dtype=dt))
    return obj


def worker(port, token):
    with socket.create_connection(("127.0.0.1", port), timeout=120) as conn:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.sendall(token)
        mirrors = {}
        while True:
            request, _ = receive_frame(conn)
            if request is None:
                return
            if request == "reset":
                mirrors.clear()
                send_frame(conn, "reset")
                continue
            method, dataset, args, state, samples, writes = request
            if method in ("FullRoundTrip", "FullInputEager"):
                obj = state
            else:
                if state is not None:
                    mirrors[method] = skeleton(dataset, state)
                obj = mirrors[method]
                for field, idx, payload in samples:
                    put_bytes(obj, field, idx, payload)
            if method == "PageDelta4K":
                before = {(f, i): get_bytes(obj, f, i) for f, i in all_pages(obj)}
            value = obj.query(*args)
            if method == "FullRoundTrip":
                updates = obj
            elif method == "PageDelta4K":
                updates = []
                for (field, idx), old in before.items():
                    payload = get_bytes(obj, field, idx)
                    if old != payload:
                        updates.append((field, idx, payload))
            else:
                if method == "FullInputEager":
                    # Strong input-only baseline knows these two kernels' output contract.
                    group = args[2]
                    writes = [("errors", group), ("seen", group)]
                updates = [(f, i, getattr(obj, f)[i]) for f, i in writes]
            send_frame(conn, (value, updates))


def invoke(conn, method, dataset, obj, args, guard, shadow, first):
    start = time.perf_counter_ns()
    state, samples, writes = None, [], []
    planned = None
    route = method
    if method == "GuardedPlanEager4K" and guard.fallback:
        route = "FullRoundTrip"
    if route in ("FullRoundTrip", "FullInputEager"):
        state = obj
    else:
        if first:
            state = schema(obj)
        if route == "GuardedPlanEager4K":
            planned, writes = select(obj, guard, args)
            needed = planned
        else:
            needed = all_pages(obj)
        for field, idx in needed:
            new = get_bytes(obj, field, idx)
            if shadow.get((field, idx)) != new:
                samples.append((field, idx, new))
                shadow[field, idx] = new
    up = send_frame(conn, (route, dataset, args, state, samples, writes))
    (value, updates), down = receive_frame(conn)
    if route == "FullRoundTrip":
        obj.__dict__.update(vars(updates))
    elif route == "PageDelta4K":
        for field, idx, payload in updates:
            put_bytes(obj, field, idx, payload)
            shadow[field, idx] = payload
    else:
        for field, row, new in updates:
            arr = getattr(obj, field)
            arr[row] = new
            if route == "GuardedPlanEager4K":
                offset = row * arr.itemsize
                key = (field, offset // PAGE)
                if key in shadow:
                    current = bytearray(shadow[key])
                    within = offset % PAGE
                    current[within : within + arr.itemsize] = arr[row : row + 1].tobytes()
                    shadow[key] = bytes(current)
    elapsed = time.perf_counter_ns() - start
    return (
        value,
        dict(
            ns=elapsed,
            up_bytes=up,
            down_bytes=down,
            route=route,
            sent_page_payload_bytes=sum(len(s[2]) for s in samples),
            sent_pages=len(samples),
        ),
        planned,
    )


def run_session(conn, dataset, seed, trace):
    send_frame(conn, "reset")
    assert receive_frame(conn)[0] == "reset"
    ref, events = make_session(dataset, seed)
    clients = {m: copy.deepcopy(ref) for m in PROTOCOLS}
    shadows = {m: {} for m in PROTOCOLS}
    start = time.perf_counter_ns()
    analyzer = Analyzer(CLASSES[dataset].query)
    guard = DirectGuard(CLASSES[dataset].query, analyzer)
    setup_ns = time.perf_counter_ns() - start
    bases = {f["name"]: f["base_block"] for f in trace["fields"]}
    rows = []
    for i, (source, edits, args) in enumerate(events):
        apply_edits(ref, edits)
        t = time.perf_counter_ns()
        expected = ref.query(*args)
        reference_ns = time.perf_counter_ns() - t
        digest = runtime.digest(ref)
        order = list(PROTOCOLS)
        random.Random(f"{dataset}/{seed}/{i}").shuffle(order)
        for rank, m in enumerate(order):
            obj = clients[m]
            apply_edits(obj, edits)
            result, metrics, planned = invoke(
                conn, m, dataset, obj, args, guard, shadows[m], i == 0
            )
            current = runtime.digest(obj)
            true_reads = trace["calls"][i]
            assert true_reads["source_row"] == source
            missing = (
                None
                if planned is None
                else sorted(set(true_reads["reads"]) - {bases[f] + idx for f, idx in planned})
            )
            ok = runtime.deep_equal(result, expected) and current == digest and not missing
            rows.append(
                dict(
                    call=i,
                    source=source,
                    protocol=m,
                    order=rank,
                    expected=expected,
                    actual=result,
                    reference_kernel_ns=reference_ns,
                    reference_digest=digest,
                    client_digest=current,
                    ok=bool(ok),
                    missing_observed_pages=missing,
                    **metrics,
                )
            )
            if not ok:
                raise ValueError(
                    f"{dataset}/{seed}/{i}/{m} mismatch: {expected}, {result}, {missing}, {current==digest}"
                )
    return dict(
        dataset=dataset,
        seed=seed,
        calls=len(events),
        compile_and_guard_ns=setup_ns,
        plan=analyzer.plan_src,
        fallback=guard.fallback,
        conflicts=guard.fields,
        rows=rows,
    )


def summarize(sessions):
    output = {}
    for dataset in DATASETS:
        subset = [s for s in sessions if s["dataset"] == dataset]
        entries = {}
        for m in PROTOCOLS:
            groups = [[r for r in s["rows"] if r["protocol"] == m] for s in subset]
            rows = [r for g in groups for r in g]
            ns = np.array([r["ns"] for r in rows])
            entries[m] = dict(
                n=len(rows),
                ok=sum(r["ok"] for r in rows),
                mean_ms=ns.mean() / 1e6,
                p50_ms=np.percentile(ns, 50) / 1e6,
                p95_ms=np.percentile(ns, 95) / 1e6,
                mean_up_B=float(np.mean([r["up_bytes"] for r in rows])),
                mean_down_B=float(np.mean([r["down_bytes"] for r in rows])),
                per_seed_mean_ms=[np.mean([r["ns"] for r in g]) / 1e6 for g in groups],
            )
        output[dataset] = entries
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "tcp_results.json")
    args = parser.parse_args()
    traces = json.loads((HERE / "demand_traces.json").read_text())["sessions"]
    sessions = []
    start = datetime.now(timezone.utc).isoformat()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(120)
        token = secrets.token_bytes(32)
        process = mp.get_context("spawn").Process(
            target=worker, args=(server.getsockname()[1], token)
        )
        process.start()
        try:
            conn, _ = server.accept()
            with conn:
                conn.settimeout(120)
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                if not secrets.compare_digest(read_exact(conn, len(token)), token):
                    raise ValueError("Unexpected local peer")
                for d in DATASETS:
                    for s in SEEDS:
                        session = run_session(conn, d, s, traces[f"{d}_s{s}"])
                        sessions.append(session)
                        print(d, s, len(session["rows"]), "matched", flush=True)
                send_frame(conn, None)
        finally:
            process.join(5)
            if process.is_alive():
                process.terminate()
                process.join()
    if process.exitcode:
        raise RuntimeError("Worker failed")
    summary = summarize(sessions)
    files = [
        Path(__file__),
        HERE / "export_traces.py",
        HERE / "workloads.py",
        HERE / "demand_traces.json",
        SAF / "runtime.py",
        SAF / "footprint.py",
        SAF / "extended/oracle/direct_guard.py",
        SAF / "extended/tcp/tcp_bench.py",
    ]
    results = dict(
        started_utc=start,
        ended_utc=datetime.now(timezone.utc).isoformat(),
        platform=platform.platform(),
        processor=platform.processor(),
        cpu_count=os.cpu_count(),
        python=sys.version,
        numpy=np.__version__,
        seed_ids=SEEDS,
        calls=CALLS,
        page_bytes=PAGE,
        client_pid=os.getpid(),
        server_pid=process.pid,
        blas_build=np.show_config(mode="dicts")["Build Dependencies"]["blas"],
        blas_threads=1,
        data_sha256={k: v[1] for k, v in DATASETS.items()},
        sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        sessions=sessions,
        summary=summary,
    )
    args.output.write_text(
        json.dumps(results, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
