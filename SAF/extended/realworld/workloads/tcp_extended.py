"""Run matched mutable TCP sessions with component timings and optional online admission policies."""

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import random
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import tcp_mutable as pilot
from tcp_mutable import (
    Analyzer,
    DirectGuard,
    PAGE,
    SAF,
    get_bytes,
    put_bytes,
    read_exact,
    receive_frame,
    runtime,
    send_frame,
    skeleton,
)
from workloads import CALLS, DATASETS, HERE, SEEDS, apply_edits, make_session, schema
import numpy as np

BASE = (
    "FullRoundTrip",
    "FullInputEager",
    "PageDelta4K",
    "StaticFieldDelta4K",
    "GuardedPlanEager4K",
    "GuardedColdEager4K",
)
POLICIES = ("FIFO", "LRU", "SIEVE", "3L", "S4FIFO")
NATIVE = HERE.parent / "cache_policies" / "policy_worker.py"
clock = time.perf_counter_ns


class Layout:
    """Use the same deterministic field-relative numbering on both sides of the socket."""

    def __init__(self, shape):
        self.shape = shape
        self.keys = []
        self.bases = {}
        for name, (dims, dtype) in shape.items():
            self.bases[name] = len(self.keys)
            nbytes = int(np.prod(dims)) * np.dtype(dtype).itemsize
            self.keys.extend((name, i) for i in range((nbytes + PAGE - 1) // PAGE))

    def ids_for(self, names):
        return [i for i, (field, _) in enumerate(self.keys) if field in names]


class Advisor:
    def __init__(self, name, capacity, python_controls):
        script = (
            HERE / "policy_controls.py" if python_controls and name in ("FIFO", "LRU") else NATIVE
        )
        self.native = script == NATIVE
        self.log = tempfile.TemporaryFile(mode="w+t")
        self.process = subprocess.Popen(
            [sys.executable, "-B", "-u", str(script), name, str(capacity)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.log,
            text=True,
            bufsize=1,
        )
        self.capacity = capacity
        # This untimed handshake launches the engine with an empty initial history.
        if self.update([]):
            raise ValueError("Unexpected nonempty initial cache")

    def update(self, pages):
        self.process.stdin.write(json.dumps(pages, separators=(",", ":")) + "\n")
        self.process.stdin.flush()
        response = self.process.stdout.readline()
        if not response:
            raise RuntimeError(f"Policy engine stopped: {self.process.poll()}")
        items = json.loads(response)
        if (
            not isinstance(items, list)
            or len(items) > self.capacity
            or len(set(items)) != len(items)
        ):
            raise ValueError(f"Invalid policy output: {items}")
        return set(items)

    def close(self):
        self.process.stdin.close()
        try:
            code = self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            code = self.process.wait(5)
        self.log.seek(0)
        report = self.log.read()
        self.log.close()
        if code:
            raise RuntimeError(f"Policy exit code {code}: {report}")
        if self.native:
            # The adapter records successful LightGBM booster creation and S4 model calls.
            for line in report.splitlines():
                if "SAF_POLICY_AUDIT " in line:
                    values = list(map(int, line.partition("SAF_POLICY_AUDIT ")[2].split()))
                    if len(values) == 3:
                        return dict(
                            zip(("s4_attempts", "s4_predictions", "boosters_created"), values)
                        )
            raise RuntimeError(f"Upstream audit counters missing: {report}")


def ordered_plan(obj, analysis, args, layout):
    # Deduplicate touching the same page within a call, retaining planned access order.
    required, writes = {}, {}
    for unit in runtime.units_of(obj, analysis.plan(obj, args)):
        field = unit.lp[0][1]
        array = getattr(obj, field)
        if unit.kind != "arr" or len(unit.lp) != 1 or unit.cols is not None:
            raise ValueError("Kernel uses a region unsupported by this adapter")
        rows = range(len(array)) if unit.rows is None else unit.rows
        if unit.mode in ("r", "rw") or not unit.exact:
            for row in rows:
                offset = int(row) * array.strides[0]
                for idx in range(offset // PAGE, (offset + array.strides[0] - 1) // PAGE + 1):
                    required.setdefault(layout.bases[field] + idx, None)
        if unit.mode in ("w", "rw"):
            if not unit.exact or array.ndim != 1:
                raise ValueError("Expected exact scalar writes")
            for row in rows:
                writes.setdefault((field, int(row)), None)
    return list(required), list(writes)


def commit(obj, args, seq):
    """Receipt for the two post-call scalar cells; independent of transport write selection."""
    group = args[2]
    digest = hashlib.blake2b(digest_size=16)
    digest.update(int(seq).to_bytes(8, "little"))
    digest.update(int(group).to_bytes(8, "little"))
    for name in ("errors", "seen"):
        digest.update(getattr(obj, name)[group : group + 1].tobytes())
    return digest.digest()


def page_blob(obj, layout, pid):
    return get_bytes(obj, *layout.keys[pid])


def restore_page(obj, layout, pid, blob):
    field, idx = layout.keys[pid]
    put_bytes(obj, field, idx, blob)


class WorkerState:
    def __init__(self, dataset, protocols, capacity, python_controls):
        self.dataset = dataset
        self.by_method = {}
        self.layouts = {}
        self.advisors = {
            p: Advisor(p, capacity, python_controls) for p in protocols if p in POLICIES
        }
        self.capacity = capacity

    def close(self):
        return {method: advisor.close() for method, advisor in self.advisors.items()}

    def call(self, req):
        seq, method, args, descriptor, changed, needed, writes = req
        ts = clock()
        policy_ns = 0
        before = None
        if method in ("FullRoundTrip", "FullInputEager"):
            obj = descriptor
        else:
            if descriptor is not None:
                self.layouts[method] = Layout(descriptor)
            layout = self.layouts[method]
            if method in ("PageDelta4K", "StaticFieldDelta4K"):
                if method not in self.by_method:
                    self.by_method[method] = skeleton(self.dataset, layout.shape)
                obj = self.by_method[method]
                for pid, blob in changed:
                    restore_page(obj, layout, pid, blob)
                watched = range(len(layout.keys)) if method == "PageDelta4K" else writes
                before = {pid: page_blob(obj, layout, pid) for pid in watched}
            else:
                cache = self.by_method.setdefault(method, {})
                supplied = dict(changed)
                obj = skeleton(self.dataset, layout.shape)
                for pid in needed:
                    blob = supplied[pid] if pid in supplied else cache[pid]
                    restore_page(obj, layout, pid, blob)
        ready = clock()
        result = obj.query(*args)
        done = clock()
        retained = None
        if method == "FullRoundTrip":
            updates = obj
        elif before is not None:
            updates = []
            for pid, old in before.items():
                fresh = page_blob(obj, layout, pid)
                if fresh != old:
                    updates.append((pid, fresh))
        else:
            if method == "FullInputEager":
                writes = [("errors", args[2]), ("seen", args[2])]
            updates = [(f, i, getattr(obj, f)[i]) for f, i in writes]
            if method != "FullInputEager":
                if method in self.advisors:
                    t = clock()
                    after = self.advisors[method].update(needed)
                    policy_ns = clock() - t
                elif method == "GuardedColdEager4K":
                    after = set()
                else:
                    after = set(cache).union(needed)
                old = set(cache)
                if not after.issubset(old.union(needed)):
                    raise RuntimeError("Policy retained a page never supplied")
                for pid in old - after:
                    del cache[pid]
                for pid in after.intersection(needed):
                    cache[pid] = page_blob(obj, layout, pid)
                retained = (sorted(after - old), sorted(old - after))
        receipt = commit(obj, args, seq)
        out = clock()
        return (
            seq,
            result,
            updates,
            retained,
            receipt,
            (ready - ts, done - ready, out - done, policy_ns),
        )


def worker(port, token):
    state = None
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=120) as conn:
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            conn.sendall(token)
            while True:
                req, _ = receive_frame(conn)
                if req is None:
                    break
                if req[0] == "session":
                    if state is not None:
                        state.close()
                    state = WorkerState(*req[1:])
                    send_frame(conn, "ready")
                elif req[0] == "finish":
                    audits = state.close()
                    state = None
                    send_frame(conn, audits)
                else:
                    send_frame(conn, state.call(req))
    finally:
        if state is not None:
            state.close()


def patch_shadow(shadow, layout, obj, field, row):
    array = getattr(obj, field)
    offset = int(row) * array.itemsize
    pid = layout.bases[field] + offset // PAGE
    if pid in shadow:
        blob = bytearray(shadow[pid])
        within = offset % PAGE
        blob[within : within + array.itemsize] = array[row : row + 1].tobytes()
        shadow[pid] = bytes(blob)


def invoke(conn, method, obj, args, guard, layout, shadow, call, sequence):
    ts = clock()
    changed = []
    needed = []
    writes = []
    descriptor = None
    route = method
    if method not in BASE[:4] and guard.fallback:
        route = "FullRoundTrip"
    if route in ("FullRoundTrip", "FullInputEager"):
        descriptor = obj
    else:
        if call == 0:
            descriptor = layout.shape
        if route == "PageDelta4K":
            scan = range(len(layout.keys))
        elif route == "StaticFieldDelta4K":
            ast = guard.analyzer
            scan = layout.ids_for(ast.read_fields | ast.write_fields)
            writes = layout.ids_for(ast.write_fields)
        else:
            needed, writes = ordered_plan(obj, guard, args, layout)
            scan = needed
        for pid in scan:
            fresh = page_blob(obj, layout, pid)
            if shadow.get(pid) != fresh:
                changed.append((pid, fresh))
    prepared = clock()
    up = send_frame(conn, (sequence, route, args, descriptor, changed, needed, writes))
    (version, value, updates, retained, receipt, worker_times), down = receive_frame(conn)
    received = clock()
    if version != sequence:
        raise RuntimeError("Out-of-order response")
    if route == "FullRoundTrip":
        obj.__dict__.update(vars(updates))
    elif route in ("PageDelta4K", "StaticFieldDelta4K"):
        shadow.update(changed)
        for pid, blob in updates:
            restore_page(obj, layout, pid, blob)
            shadow[pid] = blob
    else:
        if retained is not None:
            added, removed = retained
            for pid in removed:
                del shadow[pid]
            keep = set(shadow).union(added)
            shadow.update((pid, blob) for pid, blob in changed if pid in keep)
            if set(shadow) != keep:
                raise RuntimeError("Retained data diverged across the peers")
        for field, row, new in updates:
            getattr(obj, field)[row] = new
            if retained is not None:
                patch_shadow(shadow, layout, obj, field, row)
    if commit(obj, args, sequence) != receipt:
        raise RuntimeError("Server write receipt did not match the applied client cells")
    completed = clock()
    return value, dict(
        ns=completed - ts,
        client_prepare_ns=prepared - ts,
        exchange_ns=received - prepared,
        client_apply_verify_ns=completed - received,
        worker_prepare_ns=worker_times[0],
        worker_kernel_ns=worker_times[1],
        worker_reply_prepare_ns=worker_times[2],
        worker_policy_ns=worker_times[3],
        up_bytes=up,
        down_bytes=down,
        receipt=receipt.hex(),
        sequence=sequence,
        route=route,
        wire_request_page_ids=[pid for pid, _ in changed],
        planned_page_ids=needed,
        retained_pages=len(shadow),
        retention_changes=retained,
    )


def run_session(conn, dataset, seed, protocols, capacity, observed, python_controls):
    send_frame(conn, ("session", dataset, protocols, capacity, python_controls))
    if receive_frame(conn)[0] != "ready":
        raise RuntimeError("Session failed to reset")
    ref, events = make_session(dataset, seed)
    layout = Layout(schema(ref))
    clients = {p: copy.deepcopy(ref) for p in protocols}
    shadows = {p: {} for p in protocols}
    t = clock()
    analyzer = Analyzer(type(ref).query)
    guard = DirectGuard(type(ref).query, analyzer)
    compile_ns = clock() - t
    records = []
    for i, (source, edits, args) in enumerate(events):
        apply_edits(ref, edits)
        t = clock()
        expected = ref.query(*args)
        reference_ns = clock() - t
        digest = runtime.digest(ref)
        order = list(protocols)
        random.Random(f"extended/{dataset}/{seed}/{i}").shuffle(order)
        assert observed["calls"][i]["source_row"] == source
        for rank, p in enumerate(order):
            obj = clients[p]
            apply_edits(obj, edits)
            seq = i * len(protocols) + rank
            value, row = invoke(conn, p, obj, args, guard, layout, shadows[p], i, seq)
            current = runtime.digest(obj)
            if p not in BASE[:4] and not guard.fallback:
                if not set(observed["calls"][i]["reads"]).issubset(row["planned_page_ids"]):
                    raise RuntimeError("Observed input page omitted")
            if not runtime.deep_equal(value, expected) or current != digest:
                raise RuntimeError(f"State/return mismatch in {dataset}/{seed}/{i}/{p}")
            records.append(
                dict(
                    call=i,
                    source=source,
                    order=rank,
                    protocol=p,
                    expected=expected,
                    actual=value,
                    state_digest=current,
                    reference_digest=digest,
                    reference_kernel_ns=reference_ns,
                    ok=True,
                    **row,
                )
            )
    send_frame(conn, ("finish",))
    policy_audits, _ = receive_frame(conn)
    return dict(
        dataset=dataset,
        seed=seed,
        calls=len(events),
        rows=records,
        compiler_ns=compile_ns,
        fallback=guard.fallback,
        read_fields=sorted(analyzer.read_fields),
        write_fields=sorted(analyzer.write_fields),
        policy_engine_audits=policy_audits,
        final_reference_digest=digest,
    )


def summary(sessions, protocols):
    output = {}
    for dataset in DATASETS:
        entries = {}
        for p in protocols:
            groups = [
                [r for r in s["rows"] if r["protocol"] == p]
                for s in sessions
                if s["dataset"] == dataset
            ]
            rows = [r for g in groups for r in g]
            elapsed = np.array([r["ns"] for r in rows]) / 1e6
            timings = {
                key.removesuffix("_ns") + "_ms": float(np.mean([r[key] for r in rows]) / 1e6)
                for key in (
                    "client_prepare_ns",
                    "exchange_ns",
                    "client_apply_verify_ns",
                    "worker_prepare_ns",
                    "worker_kernel_ns",
                    "worker_reply_prepare_ns",
                    "worker_policy_ns",
                    "reference_kernel_ns",
                )
            }
            entries[p] = dict(
                n=len(rows),
                mean_ms=float(elapsed.mean()),
                median_ms=float(np.median(elapsed)),
                p95_ms=float(np.percentile(elapsed, 95)),
                mean_up_bytes=np.mean([r["up_bytes"] for r in rows]),
                mean_down_bytes=np.mean([r["down_bytes"] for r in rows]),
                components_ms=timings,
                mean_ms_by_seed=[np.mean([r["ns"] for r in g]) / 1e6 for g in groups],
            )
        output[dataset] = entries
    return output


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policies", nargs="*", choices=POLICIES, default=list(POLICIES))
    ap.add_argument("--capacity", type=int, default=16)
    ap.add_argument(
        "--python-controls",
        action="store_true",
        help="Use the Python FIFO/LRU controls from the four-page preflight.",
    )
    ap.add_argument("--output", type=Path, default=HERE / "tcp_extended_results.json")
    cfg = ap.parse_args()
    if cfg.capacity <= 0 or len(set(cfg.policies)) != len(cfg.policies):
        ap.error("Positive cache capacity and distinct policy names required")
    protocols = BASE + tuple(cfg.policies)
    sources = [
        Path(__file__),
        HERE / "policy_controls.py",
        HERE / "tcp_mutable.py",
        HERE / "workloads.py",
        HERE / "export_traces.py",
        HERE / "demand_traces.json",
        SAF / "runtime.py",
        SAF / "footprint.py",
        SAF / "extended/oracle/direct_guard.py",
        SAF / "extended/tcp/tcp_bench.py",
    ]
    if any(not cfg.python_controls or p not in ("LRU", "FIFO") for p in cfg.policies):
        sources.extend([NATIVE, NATIVE.with_name("policy_native.cpp"), NATIVE.with_name("audit.c")])
        if os.name != "nt":
            binary = Path(
                os.environ.get(
                    "SAF_CACHE_POLICY_BINARY",
                    Path.home() / ".cache/saf-libcachesim-9fb64eff/policy_native",
                )
            )
            sources.append(binary)
    initial_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    observed = json.loads((HERE / "demand_traces.json").read_text())["sessions"]
    sessions = []
    started = datetime.now(timezone.utc).isoformat()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(120)
        token = secrets.token_bytes(32)
        proc = mp.get_context("spawn").Process(
            target=worker, args=(listener.getsockname()[1], token)
        )
        proc.start()
        try:
            conn, _ = listener.accept()
            with conn:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                conn.settimeout(120)
                if not secrets.compare_digest(token, read_exact(conn, len(token))):
                    raise RuntimeError("Unexpected TCP peer")
                for d in DATASETS:
                    for seed in SEEDS:
                        s = run_session(
                            conn,
                            d,
                            seed,
                            protocols,
                            cfg.capacity,
                            observed[f"{d}_s{seed}"],
                            cfg.python_controls,
                        )
                        sessions.append(s)
                        print(d, seed, len(s["rows"]), "calls verified", flush=True)
                send_frame(conn, None)
        finally:
            proc.join(10)
            if proc.is_alive():
                proc.terminate()
                proc.join()
    if proc.exitcode:
        raise RuntimeError(f"Worker exit status {proc.exitcode}")
    if initial_hashes != {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}:
        raise RuntimeError("Benchmark sources or policy binary changed during a measurement")
    results = dict(
        started_utc=started,
        ended_utc=datetime.now(timezone.utc).isoformat(),
        platform=platform.platform(),
        python=sys.version,
        numpy=np.__version__,
        client_pid=os.getpid(),
        worker_pid=proc.pid,
        processors=os.cpu_count(),
        blas=np.show_config(mode="dicts")["Build Dependencies"]["blas"],
        protocols=protocols,
        capacity_pages=cfg.capacity,
        python_fifo_lru=cfg.python_controls,
        block_bytes=PAGE,
        calls=CALLS,
        seeds=SEEDS,
        sha256=initial_hashes,
        data_sha256={k: v[1] for k, v in DATASETS.items()},
        sessions=sessions,
        summary=summary(sessions, protocols),
    )
    cfg.output.write_text(
        json.dumps(results, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    for d, entries in results["summary"].items():
        print(d, [(p, round(r["mean_ms"], 3)) for p, r in entries.items()])


if __name__ == "__main__":
    main()
