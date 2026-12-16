"""Replay array diagnostics, guarded primary workloads and mutation tests on matched seeds."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"
sys.path[:0] = [str(SAF), str(SAF / "extended" / "oracle")]
import numpy as np
import apps
import array_oracle as oracle
import footprint
import guard_bench
import mutants
import robust
import runtime
from direct_guard import DirectGuard


def check_guards(seed):
    rows = []
    for name in (*oracle.ORIGINAL, "toggle_branch"):
        cls = oracle.ToggleProbe if name == "toggle_branch" else robust.make(name)
        rows.extend(guard_bench.run_session(cls, name, seed, 20))
    return rows


def check_primary(seed):
    rows = []
    for cls in apps.APPS:
        method = getattr(cls, cls.OFFLOAD)
        analyzer = footprint.Analyzer(method)
        guard = DirectGuard(method, analyzer)
        session = guard.session(cls, defer=False)
        reference = cls(np.random.default_rng(seed))
        client = cls(np.random.default_rng(seed))
        for call in range(30):
            args = reference.client_step(call, np.random.default_rng([seed, call]))
            call_args = client.client_step(call, np.random.default_rng([seed, call]))
            expected = method(reference, *args)
            observed = session.call(client, call_args)
            expected_digest = runtime.digest(reference)
            digest = session.logical_digest(client) if hasattr(session, "logical_digest") else runtime.digest(client)
            row = dict(app=cls.__name__, seed=seed, call=call, guard_fields=guard.fields,
                       result_ok=bool(runtime.deep_equal(observed.ret, expected)), state_ok=digest==expected_digest,
                       up=int(observed.up), down=int(observed.down), faults=int(observed.faults))
            if call == 29:
                row["finish_bytes"] = session.finish(client) if hasattr(session, "finish") else 0
                row["final_ok"] = runtime.digest(client)==expected_digest
            rows.append(row)
    return rows


def check_mutants(seed):
    subjects = [(cls, cls, cls.__name__) for cls in apps.APPS]
    subjects.extend((robust.make(name), robust.Robust, name) for name in robust.METHODS)
    rows = []
    for name in mutants.MUTANTS:
        for cls, owner, label in subjects:
            changed, detected = mutants.run_subject(cls, owner, name, n=10, seed=seed)
            rows.append(dict(seed=seed, subject=label, mutation=name, changed=bool(changed), detected=bool(detected)))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("guards", "primary", "mutants"))
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    suite = {"guards":check_guards,"primary":check_primary,"mutants":check_mutants}[args.suite]
    seeds = list(range(5))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        groups = list(pool.map(suite, seeds))
    out = HERE / (args.suite + ".json")
    record = dict(seeds=seeds, python=sys.version, numpy=np.__version__, rows=[r for g in groups for r in g])
    out.write_text(json.dumps(record, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(out.name, len(record["rows"]), flush=True)
