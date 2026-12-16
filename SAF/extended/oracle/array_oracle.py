"""Compare independently observed NumPy element sets with the packaged access-plan units."""
import argparse
import base64
import copy
import hashlib
import json
import platform
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
sys.path.insert(0, str(SAF))
import footprint
import robust
import runtime

ORIGINAL = ("alias_chain", "alias_inplace", "opaque_index", "index_of_index", "data_branch",
            "while_scan", "helper_mutation", "neg_step_slice", "write_then_read", "meta_len",
            "tuple_unpack", "early_break")


class ToggleProbe(robust.Robust):
    OFFLOAD = "toggle_branch"

    def toggle_branch(self, k):
        self.flag[k] = not self.flag[k]
        if self.flag[k]:
            value = self.v[k]
        else:
            value = self.v[(k + 50) % 100]
        return float(value)


class IterateProbe(robust.Robust):
    def iterate_fallback(self):
        for item in self.v:
            if item > 0:
                return float(item)
        return -1.0


class Events:
    def __init__(self, shape):
        self.read = np.zeros(shape, bool)
        self.write = np.zeros(shape, bool)
        self.input = np.zeros(shape, bool)

    def reading(self, ids):
        ids = np.asarray(ids).ravel()
        self.read.flat[ids] = True
        old = ~self.write.flat[ids]
        self.input.flat[ids[old]] = True


class Watched:
    """Trace only supported NumPy operations. Refuse unhandled coercion to a plain array."""
    def __init__(self, data, ids, events):
        self.data, self.ids, self.events = data, ids, events

    @property
    def shape(self):
        return self.data.shape

    def __len__(self):
        return len(self.data)

    def __array__(self, *args, **kwargs):
        raise TypeError("Untraced array conversion")

    def __getitem__(self, key):
        value, ids = self.data[key], self.ids[key]
        if isinstance(value, np.ndarray) and np.shares_memory(value, self.data):
            return Watched(value, ids, self.events)
        self.events.reading(ids)
        return value

    def __setitem__(self, key, value):
        self.data[key] = value
        self.events.write.flat[np.asarray(self.ids[key]).ravel()] = True

    def __matmul__(self, other):
        self.events.reading(self.ids)
        return self.data @ other

    def __imul__(self, other):
        self.events.reading(self.ids)
        self.data *= other
        self.events.write.flat[self.ids.ravel()] = True
        return self

    def copy(self):
        self.events.reading(self.ids)
        return self.data.copy()

    def sum(self, *args):
        self.events.reading(self.ids)
        return self.data.sum(*args)

    def mean(self, *args):
        self.events.reading(self.ids)
        return self.data.mean(*args)


def observe(obj, method, args):
    observed = copy.deepcopy(obj)
    all_events = {}
    for name, data in vars(observed).copy().items():
        if not isinstance(data, np.ndarray):
            continue
        events = Events(data.shape)
        all_events[name] = events
        coords = np.arange(data.size).reshape(data.shape)
        setattr(observed, name, Watched(data, coords, events))
    result = getattr(observed, method)(*args)
    for name in all_events:
        setattr(observed, name, getattr(observed, name).data)
    return result, runtime.digest(observed), all_events


def planned(obj, analyzer, args):
    arrays = {k: v for k, v in vars(obj).items() if isinstance(v, np.ndarray)}
    read = {k: np.zeros(v.shape, bool) for k, v in arrays.items()}
    write = {k: np.zeros(v.shape, bool) for k, v in arrays.items()}
    units = runtime.units_of(obj, analyzer.plan(obj, args))
    for unit in units:
        if unit.kind != "arr" or unit.mode == "m" or len(unit.lp) != 1:
            continue
        name = unit.lp[0][1]
        a = getattr(obj, name)
        if a.ndim not in (1, 2):
            raise TypeError("Only 1D and 2D arrays are audited")
        rows = np.arange(a.shape[0]) if unit.rows is None else unit.rows
        if a.ndim == 1:
            ix = rows
        else:
            cols = np.arange(a.shape[1]) if unit.cols is None else unit.cols
            ix = np.ix_(rows, cols)
        if unit.mode in ("r", "rw") or not unit.exact:
            read[name][ix] = True
        if unit.mode in ("w", "rw"):
            write[name][ix] = True
    return read, write


def pack_mask(mask, dictionary):
    if not mask.any():
        return None
    data = np.packbits(mask.ravel(), bitorder="little").tobytes()
    digest = hashlib.sha256(str(mask.shape).encode() + data).hexdigest()
    if digest not in dictionary:
        dictionary[digest] = dict(shape=list(mask.shape),
                                  bits=base64.b64encode(zlib.compress(data)).decode("ascii"))
    return digest


def compare(truth, pred):
    return dict(observed=int(np.count_nonzero(truth)), planned=int(np.count_nonzero(pred)),
                missed=int(np.count_nonzero(truth & ~pred)), extra=int(np.count_nonzero(pred & ~truth)))


def trial(obj, method, args, analyzer, dictionary):
    pred_read, pred_write = planned(obj, analyzer, args)
    value, digest, events = observe(obj, method, args)
    # Probe the packaged runtime on a fresh, cold mirror to test semantic impact of a missed index.
    cold = None
    if method == ToggleProbe.OFFLOAD:
        client = copy.deepcopy(obj)
        run = runtime.SAF(ToggleProbe, analyzer, cache=False, defer=False).call(client, args)
        cold = dict(return_ok=bool(runtime.deep_equal(run.ret, value)),
                    state_ok=runtime.digest(client) == digest, faults=run.faults)
    original = getattr(obj, method)(*args)
    if not runtime.deep_equal(value, original) or digest != runtime.digest(obj):
        raise ValueError(f"Instrumented execution diverged on {method}")
    totals = {kind: dict.fromkeys(("observed", "planned", "missed", "extra"), 0)
              for kind in ("input", "write")}
    masks, read_count = {}, 0
    for field, ev in events.items():
        read_count += int(np.count_nonzero(ev.read))
        for name, truth, pred in (("input", ev.input, pred_read[field]), ("write", ev.write, pred_write[field])):
            for stat, value in compare(truth, pred).items():
                totals[name][stat] += value
        fields = dict(read=ev.read, input=ev.input, write=ev.write,
                      planned_input=pred_read[field], planned_write=pred_write[field])
        ids = {k: pack_mask(mask, dictionary) for k, mask in fields.items()}
        if any(ids.values()):
            masks[field] = {k: v for k, v in ids.items() if v is not None}
    misses = totals["input"]["missed"] + totals["write"]["missed"]
    extras = totals["input"]["extra"] + totals["write"]["extra"]
    relation = "miss" if misses else "strict superset" if extras else "exact"
    row = dict(input=totals["input"], write=totals["write"], all_read_count=read_count,
               fallback=analyzer.fallback, relation=relation, masks=masks, instrumented_equal=True,
               cold_runtime=cold)
    return row, original


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, default=20)
    parser.add_argument("--output", type=Path, default=HERE / "oracle_results.json")
    cfg = parser.parse_args()
    if cfg.calls < 1:
        parser.error("Specify a positive number of calls")
    subjects = {m: robust.Robust for m in ORIGINAL}
    subjects.update(toggle_branch=ToggleProbe, iterate_fallback=IterateProbe)
    dictionary, plans, rows, summary = {}, {}, [], {}
    for method, cls in subjects.items():
        analyzer = footprint.Analyzer(getattr(cls, method))
        plans[method] = dict(code=analyzer.plan_src, fallback=analyzer.fallback,
                             fallback_reason=getattr(analyzer, "fallback_reason", None))
        for seed in (0, 1, 2):
            obj = cls(np.random.default_rng(seed))
            if method == ToggleProbe.OFFLOAD:
                default_client = cls(np.random.default_rng(seed))
                default_runtime = runtime.SAF(cls, analyzer)
            for i in range(cfg.calls):
                generated = obj.client_step(i, np.random.default_rng([seed, i]))
                if method in ORIGINAL:
                    args = generated[method]
                elif method == "toggle_branch":
                    args = (generated["data_branch"][0],)
                else:
                    args = ()
                row, reference_result = trial(obj, method, args, analyzer, dictionary)
                if method == ToggleProbe.OFFLOAD:
                    other = default_client.client_step(i, np.random.default_rng([seed, i]))
                    assert other["data_branch"][0] == args[0]
                    run = default_runtime.call(default_client, args)
                    checks = dict(return_ok=bool(runtime.deep_equal(run.ret, reference_result)),
                                  logical_state_ok=default_runtime.logical_digest(default_client) == runtime.digest(obj),
                                  faults=run.faults)
                    if i == cfg.calls - 1:
                        default_runtime.finish(default_client)
                        checks["final_state_ok"] = runtime.digest(default_client) == runtime.digest(obj)
                    row["default_runtime"] = checks
                rows.append(dict(method=method, seed=seed, call=i, **row))
        group = [r for r in rows if r["method"] == method]
        counts = {k: sum(r["relation"] == k for r in group) for k in ("exact", "strict superset", "miss")}
        totals = {k: {stat: sum(r[k][stat] for r in group) for stat in group[0][k]} for k in ("input", "write")}
        summary[method] = dict(n=len(group), fallback=sum(r["fallback"] for r in group), **counts, **totals)
        print(method, counts, "fallback", summary[method]["fallback"], flush=True)
    sources = (Path(__file__), SAF / "robust.py", SAF / "runtime.py", SAF / "footprint.py")
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    out = dict(versions=dict(python=sys.version, numpy=np.__version__, platform=platform.platform()), seeds=[0,1,2],
               calls_per_seed=cfg.calls, original=ORIGINAL, plans=plans, summary=summary, rows=rows,
               mask_dictionary=dictionary, sha256=hashes)
    cfg.output.write_text(json.dumps(out, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
