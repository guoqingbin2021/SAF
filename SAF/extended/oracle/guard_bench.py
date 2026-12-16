"""Replay the same deterministic array traces with and without the direct-guard routing rule."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

import array_oracle as oracle
import apps
import footprint
import robust
import runtime
from direct_guard import DirectGuard, conflicts


def get_args(obj, method, seed, i):
    values = obj.client_step(i, np.random.default_rng([seed, i]))
    return (values["data_branch"][0],) if method == "toggle_branch" else values


def coverage(obj, analyzer, args, events):
    reads, writes = oracle.planned(obj, analyzer, args)
    total = {kind: dict.fromkeys(("observed", "planned", "missed", "extra"), 0) for kind in ("input", "write")}
    for field, event in events.items():
        for kind, actual, pred in (("input", event.input, reads[field]), ("write", event.write, writes[field])):
            for stat, value in oracle.compare(actual, pred).items():
                total[kind][stat] += value
    return total


def run_session(cls, method, seed, n):
    fn = getattr(cls, method)
    analyzer = footprint.Analyzer(fn)
    guard = DirectGuard(fn, analyzer)
    runtimes = {"archive": runtime.SAF(cls, analyzer), "guard": guard.session(cls),
                "archive_no_defer": runtime.SAF(cls, analyzer, defer=False),
                "guard_no_defer": guard.session(cls, defer=False)}
    clients = {k: cls(np.random.default_rng(seed)) for k in runtimes}
    reference = cls(np.random.default_rng(seed))
    rows = []
    for i in range(n):
        args = get_args(reference, method, seed, i)
        value, digest, events = oracle.observe(reference, method, args)
        regions = {k: coverage(reference, an, args, events) for k, an in (("archive", analyzer), ("guard", guard))}
        expected = fn(reference, *args)
        if not runtime.deep_equal(expected, value) or runtime.digest(reference) != digest:
            raise ValueError(f"Oracle diverged on {method}/{seed}/{i}")
        for label, session in runtimes.items():
            obj = clients[label]
            call_args = get_args(obj, method, seed, i)
            run = session.call(obj, call_args)
            logical = session.logical_digest(obj) if hasattr(session, "logical_digest") else runtime.digest(obj)
            path = "guard" if label.startswith("guard") else "archive"
            row = dict(method=method, seed=seed, call=i, implementation=label, regions=regions[path],
                       guarded=path == "guard" and bool(guard.fields), up=run.up, down=run.down,
                       return_ok=bool(runtime.deep_equal(run.ret, expected)), logical_state_ok=logical == digest,
                       faults=run.faults)
            if i == n - 1:
                row["finish_bytes"] = session.finish(obj) if hasattr(session, "finish") else 0
                row["final_state_ok"] = runtime.digest(obj) == digest
            rows.append(row)
    return rows


def stats(rows):
    both = sum(r["return_ok"] and r["logical_state_ok"] for r in rows)
    missed = [sum(v["missed"] for v in r["regions"].values()) for r in rows]
    extra = [sum(v["extra"] for v in r["regions"].values()) for r in rows]
    return dict(calls=len(rows), return_ok=sum(r["return_ok"] for r in rows),
                logical_state_ok=sum(r["logical_state_ok"] for r in rows), both_ok=both,
                final_states_ok=sum(r.get("final_state_ok", False) for r in rows),
                sessions=sum("final_state_ok" in r for r in rows), faults=sum(r["faults"] for r in rows),
                guarded=sum(r["guarded"] for r in rows), exact=sum(m == 0 and e == 0 for m, e in zip(missed, extra)),
                strict_superset=sum(m == 0 and e > 0 for m, e in zip(missed, extra)),
                miss=sum(m > 0 for m in missed), up_bytes=sum(r["up"] for r in rows),
                down_bytes=sum(r["down"] + r.get("finish_bytes", 0) for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, default=20)
    parser.add_argument("--output", type=Path, default=oracle.HERE / "guard_results.json")
    cfg = parser.parse_args()
    if cfg.calls < 1:
        parser.error("Specify a positive number of calls")
    classes = {m: robust.make(m) for m in oracle.ORIGINAL}
    classes["toggle_branch"] = oracle.ToggleProbe
    fields = {m: conflicts(getattr(c, m)) for m, c in classes.items()}
    archive_apps = {app.__name__: conflicts(getattr(app, app.OFFLOAD)) for app in apps.APPS}
    rows = []
    for method, cls in classes.items():
        for seed in (0, 1, 2):
            rows.extend(run_session(cls, method, seed, cfg.calls))
        print(f"Replayed {method}", flush=True)
    summary = {}
    for label in ("archive", "guard", "archive_no_defer", "guard_no_defer"):
        for name, methods in (("original", oracle.ORIGINAL), ("toggle_branch", ["toggle_branch"])):
            summary[f"{label}_{name}"] = stats([r for r in rows if r["implementation"] == label and r["method"] in methods])
    sources = [oracle.HERE / f for f in ("array_oracle.py", "guard_bench.py", "direct_guard.py")]
    sources += [oracle.SAF / f for f in ("runtime.py", "footprint.py", "robust.py", "apps.py")]
    out = dict(python=sys.version, numpy=np.__version__, calls_per_seed=cfg.calls, seeds=[0, 1, 2],
               sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
               method_conflicts=fields, app_conflicts=archive_apps, summary=summary, rows=rows)
    cfg.output.write_text(json.dumps(out, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
