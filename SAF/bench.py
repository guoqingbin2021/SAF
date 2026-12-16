"""Run every strategy on every app; record per-call bytes / RTTs / plan time / exec time and verify
semantic equivalence (return value + full client-state digest) against local execution."""
import json
import sys
import time

import numpy as np

import apps
import footprint
import runtime

N_CALLS = 30


def run_app(A, strategies, seed=0, n=N_CALLS, verbose=True):
    an = footprint.Analyzer(getattr(A, A.OFFLOAD))
    # ---- reference (local execution)
    ref = A(np.random.default_rng(seed))
    REF = []
    for i in range(n):
        args = ref.client_step(i, np.random.default_rng([seed, i]))
        t0 = time.perf_counter()
        ret = getattr(A, A.OFFLOAD)(ref, *args)
        dt = time.perf_counter() - t0
        REF.append((ret, runtime.digest(ref), dt))
    state_mb = sum(v.nbytes if isinstance(v, np.ndarray) else runtime.psize(v)
                   for _, v in runtime.flatten(ref)) / 1e6
    out = {"app": A.__name__, "analysis_ms": an.analysis_time * 1e3, "fallback": an.fallback,
           "state_mb": state_mb, "exec": [r[2] for r in REF], "strategies": {}}
    for sname in strategies:
        cli = A(np.random.default_rng(seed))
        st = runtime.STRATEGIES[sname](A, an)
        rec = {"up": [], "down": [], "rtt": [], "t_plan": [], "faults": 0, "ok": 0, "wall": 0.0}
        t_all = time.perf_counter()
        for i in range(n):
            args = cli.client_step(i, np.random.default_rng([seed, i]))
            r = st.call(cli, args)
            dg = st.logical_digest(cli) if hasattr(st, "logical_digest") else runtime.digest(cli)
            ok = runtime.deep_equal(r.ret, REF[i][0]) and dg == REF[i][1]
            rec["ok"] += int(ok)
            rec["faults"] += r.faults
            rec["up"].append(r.up)
            rec["down"].append(r.down)
            rec["rtt"].append(r.rtt)
            rec["t_plan"].append(r.t_plan)
        if hasattr(st, "finish"):                       # session end: deferred results come home
            rec["down"][-1] += st.finish(cli)
        rec["final_ok"] = runtime.digest(cli) == REF[-1][1]
        rec["wall"] = time.perf_counter() - t_all
        out["strategies"][sname] = rec
        if verbose:
            print(f"  {A.__name__:16s} {sname:15s} up {np.mean(rec['up'])/1e6:9.3f} MB  down "
                  f"{np.mean(rec['down'])/1e6:8.3f} MB  rtt {np.mean(rec['rtt']):6.1f}  ok {rec['ok']}/{n}"
                  f"  faults {rec['faults']} final {rec['final_ok']} ({rec['wall']:.1f}s)", flush=True)
    return out


if __name__ == "__main__":
    names = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] != "all" else [A.__name__ for A in apps.APPS]
    strategies = sys.argv[2].split(",") if len(sys.argv) > 2 else list(runtime.STRATEGIES)
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    tag = sys.argv[4] if len(sys.argv) > 4 else "main"
    res = []
    for A in apps.APPS:
        if A.__name__ in names:
            res.append(run_app(A, strategies, seed=seed))
            json.dump(res, open(f"results/bench_{tag}_s{seed}.json", "w"))
