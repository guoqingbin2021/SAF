"""Fit the same chronological customer-SKU model using NumPy and compiled scalar SGD."""
import argparse
from datetime import timedelta
import hashlib
import json
import mmap
import os
from pathlib import Path
import platform
import time

for variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMBA_NUM_THREADS"):
    os.environ[variable] = "1"
import numba
import numpy as np
import openpyxl
import psutil
from threadpoolctl import threadpool_info, threadpool_limits
from retail_data import EPOCH

HERE = Path(__file__).resolve().parent
WIDTH, PAGE = 64, 4096
RATE, REG = 0.015, 0.01


def train_numpy(table, buyers, items, target, trace=None):
    intercept = 0.0
    pred = np.empty(len(target))
    for idx, (buyer, item, actual) in enumerate(zip(buyers, items, target)):
        u, v = table[buyer], table[item]
        if trace is not None:
            # Rows are contiguous, 512 bytes wide, and never straddle a page.
            trace[2*idx] = (u.ctypes.data - table.ctypes.data) // PAGE
            trace[2*idx + 1] = (v.ctypes.data - table.ctypes.data) // PAGE
        est = intercept + u[0] + v[0] + np.dot(u[1:], v[1:])
        pred[idx] = est
        error = actual - est
        intercept += RATE * 0.2 * error
        u[0] += RATE * (error - REG * u[0])
        v[0] += RATE * (error - REG * v[0])
        old_u = u[1:].copy()
        u[1:] += RATE * (error * v[1:] - REG * u[1:])
        v[1:] += RATE * (error * old_u - REG * v[1:])
    return pred, intercept


@numba.njit(fastmath=False)
def train_numba(table, buyers, items, target):
    intercept = 0.0
    pred = np.empty(len(target))
    for idx in range(len(target)):
        u, v = table[buyers[idx]], table[items[idx]]
        dot = 0.0
        for k in range(1, table.shape[1]):
            dot += u[k] * v[k]
        est = intercept + u[0] + v[0] + dot
        pred[idx] = est
        error = target[idx] - est
        intercept += RATE * 0.2 * error
        u[0] += RATE * (error - REG * u[0])
        v[0] += RATE * (error - REG * v[0])
        for k in range(1, table.shape[1]):
            old_u, old_v = u[k], v[k]
            u[k] += RATE * (error * old_v - REG * old_u)
            v[k] += RATE * (error * old_u - REG * old_v)
    return pred, intercept


def aligned_copy(source):
    memory = mmap.mmap(-1, source.nbytes)
    table = np.ndarray(source.shape, dtype=np.float64, buffer=memory, order="C")
    table[:] = source
    assert table.ctypes.data % PAGE == 0 and table.strides == (512, 8)
    return table


def encode(train, test, offset):
    ids = {int(value): pos + offset for pos, value in enumerate(dict.fromkeys(train))}
    return (np.fromiter((ids[int(v)] for v in train), np.int64, count=len(train)),
            np.fromiter((ids.get(int(v), -1) for v in test), np.int64, count=len(test)),
            len(ids))


def predict(table, intercept, buyers, items):
    pred = np.full(len(buyers), intercept)
    for i, (u, v) in enumerate(zip(buyers, items)):
        if u >= 0:
            pred[i] += table[u, 0]
        if v >= 0:
            pred[i] += table[v, 0]
        if u >= 0 and v >= 0:
            pred[i] += np.dot(table[u, 1:], table[v, 1:])
    return pred


def metrics(y, pred):
    delta = pred - y
    return dict(rmse=float(np.sqrt(np.mean(delta * delta))), mae=float(np.mean(np.abs(delta))))


def boundary(times, nominal):
    if nominal == len(times):
        return nominal
    # Never split lines with the same recorded invoice timestamp.
    return int(np.searchsorted(times, times[nominal], side="left"))


def fit(data, seed, left, split, right, reps):
    buyer, test_b, n_b = encode(data["buyer"][left:split], data["buyer"][split:right], 0)
    item, test_i, n_i = encode(data["sku"][left:split], data["sku"][split:right], n_b)
    y, test_y = (np.log1p(data["quantity"][part].astype(np.float64))
                 for part in (slice(left, split), slice(split, right)))
    init = np.random.default_rng(seed).normal(0.0, 0.01, (n_b+n_i, WIDTH))
    init[:, 0] = 0.0
    # The additional instrumented execution records the pages of actual views.
    trace = np.empty(2 * len(y), dtype=np.int64)
    reference = aligned_copy(init)
    expected, intercept = train_numpy(reference, buyer, item, y, trace)
    expected_test = predict(reference, intercept, test_b, test_i)
    timings = {"numpy": [], "numba": []}
    max_delta = dict(step_predictions=0.0, intercept=0.0, table=0.0, test_predictions=0.0)
    for rep in range(reps):
        order = [("numpy", train_numpy), ("numba", train_numba)]
        if (seed + rep) % 2: order.reverse()
        for name, engine in order:
            measured = aligned_copy(init)
            start = time.perf_counter_ns()
            observed, end_intercept = engine(measured, buyer, item, y)
            elapsed_ns = time.perf_counter_ns() - start
            timings[name].append(elapsed_ns)
            heldout = predict(measured, end_intercept, test_b, test_i)
            pairs = dict(step_predictions=(observed, expected), table=(measured, reference),
                         intercept=(end_intercept, intercept), test_predictions=(heldout, expected_test))
            for quantity, (a, b) in pairs.items():
                if not np.allclose(a, b, rtol=1e-11, atol=1e-12):
                    raise ValueError(f"{seed}/{name}: {quantity} differs")
                max_delta[quantity] = max(max_delta[quantity], float(np.max(np.abs(np.subtract(a, b)))))
    med = {key: float(np.median(values))/1e9 for key, values in timings.items()}
    dt = lambda pos: (EPOCH + timedelta(seconds=int(data["timestamp"][pos]))).isoformat()
    row = dict(seed=seed, train=len(y), test=len(test_y), train_start=dt(left), train_stop=dt(split-1),
               test_start=dt(split), test_stop=dt(right-1), sorted_offsets=[left,split,right],
               train_customers=n_b, train_skus=n_i, unknown_test_customer=int(sum(test_b < 0)),
               unknown_test_sku=int(sum(test_i < 0)), model=metrics(test_y, expected_test),
               train_mean=metrics(test_y, np.mean(y)), train_mean_log_quantity=float(np.mean(y)),
               prediction_sha256=hashlib.sha256(expected_test.tobytes()).hexdigest(),
               final_numpy_state_sha256=hashlib.sha256(reference.tobytes()+np.float64(intercept).tobytes()).hexdigest(),
               max_absolute_discrepancy=max_delta, train_ns=timings, median_train_seconds=med,
               median_training_lines_per_second={k:len(y)/seconds for k,seconds in med.items()},
               throughput_speedup=med["numpy"]/med["numba"], rows_of_512_bytes=n_b+n_i,
               distinct_pages=int(len(np.unique(trace))), page_references=len(trace))
    return row, dict(dataset="retail", seed=seed, block_bytes=PAGE, reads=trace.tolist())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("traces", type=Path)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    proc = psutil.Process()
    core = proc.cpu_affinity()[0]
    proc.cpu_affinity([core])
    with np.load(args.data, allow_pickle=False) as archive:
        data = {key: archive[key] for key in archive.files}
    # Both kernels see a tiny call before any measured training pass.
    dummy = np.arange(4, dtype=np.int64)
    warm = np.zeros((8, WIDTH))
    warm_start = time.perf_counter_ns()
    train_numba(aligned_copy(warm), dummy, dummy+4, np.zeros(4))
    warm_ns = time.perf_counter_ns() - warm_start
    train_numpy(aligned_copy(warm), dummy, dummy+4, np.zeros(4))
    times = data["timestamp"]
    cuts = [boundary(times, k * len(times)//5) for k in range(6)]
    rows, sessions = [], {}
    with threadpool_limits(limits=1):
        backend = threadpool_info()
        for seed, (left,right) in enumerate(zip(cuts,cuts[1:])):
            split = boundary(times, left + (right-left)*4//5)
            assert times[split-1] < times[split]
            row, session = fit(data, seed, left, split, right, args.repetitions)
            rows.append(row)
            sessions[f"retail_s{seed}"] = session
            print(seed,row["train"],row["model"],row["throughput_speedup"], flush=True)
    args.traces.write_text(json.dumps(dict(block_bytes=PAGE,sessions=sessions),
                                      separators=(",", ":"))+"\n", encoding="utf-8")
    summary = dict(data=json.loads(str(data["metadata"])), seeds=list(range(5)), dimensions=WIDTH,
                   page_bytes=PAGE, scalar="float64", sgd_rate=RATE, l2=REG,
                   global_intercept_rate_ratio=0.2, chronological_epochs=1, repetitions=args.repetitions,
                   python=platform.python_version(), platform=platform.platform(), cpu=platform.processor(),
                   numpy=np.__version__, numba=numba.__version__, openpyxl=openpyxl.__version__,
                   cpu_affinity=[core], blas=backend, jit_warmup_ns=warm_ns,
                   traces_sha256=hashlib.sha256(args.traces.read_bytes()).hexdigest(), rows=rows)
    (HERE/"training_results.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
