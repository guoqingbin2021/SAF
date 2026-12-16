"""Run matched persistent two-process TCP sessions on public data."""
import os
for k in ('MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ[k] = '1'

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing as mp
from pathlib import Path
import platform
import random
import secrets
import socket
import sys
from time import perf_counter_ns as now

import numpy as np
import psutil

HERE = Path(__file__).resolve().parent
REAL = HERE.parents[1] / 'realworld' / 'workloads'
sys.path.insert(0, str(REAL))
import tcp_extended as legacy
from tcp_extended import (
    Analyzer, DATASETS, DirectGuard, Layout, PAGE, SAF, SEEDS, apply_edits,
    commit, make_session, ordered_plan, read_exact, receive_frame, runtime,
    schema, send_frame, skeleton,
)
from export_traces import ReadLog
from lower import PageSelector

STATIC, GUARDED, MATCHED, PERSIST, COMPILED = (
    'StaticFieldDelta4K', 'GuardedPlanEager4K', 'StaticCell4K', 'PersistentPlan4K',
    'CompiledPlan4K'
)
PROTOCOLS = [STATIC, GUARDED, MATCHED, PERSIST, COMPILED]


def bind(obj, layout):
    """Only for fixed-layout, non-rebound, contiguous numeric arrays."""
    arrays = {name: memoryview(a).cast('B') for name, a in vars(obj).items()}
    return [arrays[f][i*PAGE:(i+1)*PAGE] for f, i in layout.keys]


def pin(cpu):
    proc = psutil.Process()
    if cpu is not None and cpu >= 0:
        proc.cpu_affinity([cpu])
    return proc.cpu_affinity()


def worker(port, token, cpu):
    cpus = pin(cpu)
    with socket.create_connection(('127.0.0.1', port), timeout=180) as conn:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.sendall(token)
        while True:
            req, _ = receive_frame(conn)
            if req is None:
                break
            if req[0] == 'session':
                ds = req[1]
                old = legacy.WorkerState(ds, [], None, False)
                mirrors = {}
                send_frame(conn, cpus)
                continue
            if req[1] in (STATIC, GUARDED):
                send_frame(conn, old.call(req))
                continue
            episode, route, args, desc, changes, _, writes = req
            start = now()
            if desc is not None:
                layout = Layout(desc)
                obj = skeleton(ds, desc)
                mirrors[route] = obj, bind(obj, layout)
            obj, dest = mirrors[route]
            for pid, blob in changes:
                dest[pid][:] = blob
            ready = now()
            value = obj.query(*args)
            computed = now()
            updates = [(f, i, getattr(obj, f)[i]) for f, i in writes]
            receipt = commit(obj, args, episode)
            done = now()
            send_frame(conn, (episode, value, updates, None, receipt,
                              (ready-start, computed-ready, done-computed, 0)))


def invoke(conn, route, obj, args, guard, layout, local, call, sequence, lower):
    t0 = now()
    if route in (STATIC, GUARDED):
        return legacy.invoke(conn, route, obj, args, guard, layout, local, call, sequence)
    # The shape is stable, so page views are created only on each first request.
    if call == 0:
        local['views'] = bind(obj, layout)
        local['prev'] = {}
        if route == MATCHED:
            ast = guard.analyzer
            local['fields'] = layout.ids_for(ast.read_fields | ast.write_fields)
    views, prev = local['views'], local['prev']
    if route == MATCHED:
        pages = local['fields']
        writes = [('errors', int(args[2])), ('seen', int(args[2]))]
    elif route == PERSIST:
        pages, writes = ordered_plan(obj, guard, args, layout)
    else:
        pages, writes = lower(obj, args, layout)
    desc = layout.shape if call == 0 else None
    planned = now()
    changes = []
    for pid in pages:
        data = views[pid].tobytes()
        if prev.get(pid) != data:
            changes.append((pid, data))
    prepared = now()
    # Fixed-size integer routes on the three matched variants. No need to send
    # page ids already present in a worker with unbounded retention.
    up = send_frame(conn, (sequence, PROTOCOLS.index(route), args, desc, changes, None, writes))
    (seq, result, updates, _, receipt, times), down = receive_frame(conn)
    reply = now()
    if seq != sequence:
        raise RuntimeError('Invalid reply order')
    prev.update(changes)
    for name, row, val in updates:
        arr = getattr(obj, name)
        arr[row] = val
        pid = layout.bases[name] + (row * arr.itemsize) // PAGE
        # The two methods read every page they write. Their writes are eager.
        if pid not in prev:
            raise RuntimeError('Unknown write page')
        prev[pid] = views[pid].tobytes()
    if commit(obj, args, sequence) != receipt:
        raise RuntimeError('Incorrect write receipt')
    done = now()
    return result, dict(ns=done-t0, up_bytes=up, down_bytes=down, route=route,
        client_prepare_ns=prepared-t0, client_plan_bind_ns=planned-t0,
        client_compare_ns=prepared-planned, exchange_ns=reply-prepared,
        client_apply_verify_ns=done-reply, worker_prepare_ns=times[0],
        worker_kernel_ns=times[1], worker_reply_prepare_ns=times[2], worker_policy_ns=0,
        wire_request_page_ids=[pid for pid,_ in changes], planned_page_ids=pages,
        retained_pages=len(prev), sequence=sequence, receipt=receipt.hex())


def run_session(conn, ds, seed, length, rep):
    send_frame(conn, ('session', ds))
    worker_cpu, _ = receive_frame(conn)
    ref, events = make_session(ds, seed, length)
    layout = Layout(schema(ref))
    clients = {name: copy.deepcopy(ref) for name in PROTOCOLS}
    states = {name: {} for name in PROTOCOLS}
    reader, observed = copy.deepcopy(ref), {}
    for field, arr in vars(reader).items():
        setattr(reader, field, ReadLog(arr, layout.bases[field], observed))
    t = now()
    an = Analyzer(type(ref).query)
    guard = DirectGuard(type(ref).query, an)
    t2 = now()
    lower = PageSelector(ref, guard, layout)
    compile_ns = now()-t2
    rows, evidence = [], []
    for i, (src, edits, args) in enumerate(events):
        apply_edits(ref, edits)
        apply_edits(reader, edits)
        observed.clear()
        v = reader.query(*args)
        start = now()
        expected = ref.query(*args)
        local_ns = now()-start
        digest = runtime.digest(ref)
        if v != expected:
            raise RuntimeError('Independent read trace disagrees')
        ordering = list(PROTOCOLS)
        random.Random(f'rows/{ds}/{seed}/{rep}/{i}').shuffle(ordering)
        entries = {}
        for rank, p in enumerate(ordering):
            obj = clients[p]
            apply_edits(obj, edits)
            seq = i*len(PROTOCOLS)+rank
            actual, metrics = invoke(conn, p, obj, args, guard, layout, states[p], i, seq, lower)
            post = runtime.digest(obj)
            if not runtime.deep_equal(actual, expected) or post != digest:
                raise RuntimeError(f'wrong result/state: {ds}/{seed}/{rep}/{i}/{p}')
            rec = dict(call=i, source=src, order=rank, protocol=p, expected=expected,
                       actual=actual, state_digest=post, reference_digest=digest,
                       reference_kernel_ns=local_ns, ok=True, **metrics)
            entries[p] = rec
            rows.append(rec)
        a, b, c = [entries[x] for x in [GUARDED, PERSIST, COMPILED]]
        if not (a['planned_page_ids'] == b['planned_page_ids'] == c['planned_page_ids']
                and a['wire_request_page_ids'] == b['wire_request_page_ids'] == c['wire_request_page_ids']
                and set(observed).issubset(c['planned_page_ids'])):
            raise RuntimeError(f'Selection diverged or missed a read on {ds}/{seed}/{i}')
        if entries[STATIC]['wire_request_page_ids'] != entries[MATCHED]['wire_request_page_ids']:
            raise RuntimeError('Static page selection changed')
        evidence.append(list(observed))
    for name, arr in vars(ref).items():
        if not np.array_equal(arr, getattr(reader, name).array, equal_nan=True):
            raise RuntimeError('Observed final state differs')
    return dict(dataset=ds, seed=seed, rep=rep, calls=len(events), rows=rows, worker_cpu=worker_cpu,
                compiler_ns=t2-t, lowering_ns=compile_ns, plan_src=an.plan_src, elided=lower.elided,
                observed_reads=evidence, fallback=guard.fallback, read_fields=sorted(an.read_fields),
                write_fields=sorted(an.write_fields), final_reference_digest=digest)


def hashes():
    files = [HERE/'measure.py', HERE/'lower.py', REAL/'tcp_extended.py', REAL/'tcp_mutable.py',
             REAL/'workloads.py', REAL/'export_traces.py', SAF/'extended/oracle/direct_guard.py',
             SAF/'extended/tcp/tcp_bench.py', SAF/'runtime.py', SAF/'footprint.py']
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calls', type=int, default=96)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--client', type=int, default=22)
    parser.add_argument('--worker', type=int, default=24)
    parser.add_argument('--out', type=Path)
    cfg = parser.parse_args()
    target = cfg.out or HERE/f'tcp{cfg.calls}.json'
    if target.exists():
        raise FileExistsError(target)
    sessions = []
    stamp = lambda: datetime.now(timezone.utc).isoformat()
    before, started = hashes(), stamp()
    client_cpu = pin(cfg.client)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        listener.settimeout(180)
        token = secrets.token_bytes(32)
        proc = mp.get_context('spawn').Process(target=worker, args=(listener.getsockname()[1], token, cfg.worker))
        proc.start()
        try:
            conn, _ = listener.accept()
            with conn:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                conn.settimeout(180)
                if not secrets.compare_digest(token, read_exact(conn,len(token))):
                    raise RuntimeError('Unexpected local peer')
                for rep in range(cfg.repeats):
                    order = [(ds,sd) for ds in DATASETS for sd in SEEDS]
                    random.Random(f'sessions/{rep}/{cfg.calls}').shuffle(order)
                    for ds, sd in order:
                        s = run_session(conn, ds, sd, cfg.calls, rep)
                        sessions.append(s)
                        print(stamp(),ds,sd,rep,len(s['rows']),flush=True)
                send_frame(conn,None)
        finally:
            proc.join(10)
            if proc.is_alive():
                proc.terminate()
                proc.join()
    if proc.exitcode or hashes()!=before:
        raise RuntimeError('Worker exited unexpectedly or sources changed')
    output = dict(started_utc=started, ended_utc=stamp(), python=sys.version, numpy=np.__version__,
                  platform=platform.platform(), processor=platform.processor(), client_pid=os.getpid(),
                  worker_pid=proc.pid, client_cpu=client_cpu, psutil=psutil.__version__, blas_threads=1,
                  seeds=SEEDS, protocols=PROTOCOLS, calls=cfg.calls, repeats=cfg.repeats, block_bytes=PAGE,
                  data_sha256={ds:v[1] for ds,v in DATASETS.items()}, sha256=before,
                  sessions=sessions, summary=legacy.summary(sessions,PROTOCOLS))
    target.write_text(json.dumps(output, allow_nan=False, separators=(',',':'))+'\n',encoding='utf-8')
    for ds, ss in output['summary'].items():
        print(ds, [(k,round(v['mean_ms'],4)) for k,v in ss.items()])


if __name__ == '__main__':
    main()

