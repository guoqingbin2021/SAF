"""Reconstruct footprint and write-back examples from masks, code and archived traces.

Run with Python and NumPy. Input paths resolve relative to this script.
"""

import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import zlib

for var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[var] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
sys.path.insert(0, str(SAF))
import apps
import footprint
import runtime

ORACLE = HERE.parent / "oracle" / "oracle_results.json"
GUARD = HERE.parent / "oracle" / "guard_results.json"
ARCHIVE = SAF / "results" / "bench_final_s0.json"


def decode_masks(row, dictionary):
    fields = {}
    for name, channels in row["masks"].items():
        masks = {}
        for channel, identifier in channels.items():
            entry = dictionary[identifier]
            shape = tuple(entry["shape"])
            data = zlib.decompress(base64.b64decode(entry["bits"]))
            if hashlib.sha256(str(shape).encode() + data).hexdigest() != identifier:
                raise ValueError(f"Bitmap checksum mismatch: {identifier}")
            masks[channel] = (
                np.unpackbits(
                    np.frombuffer(data, "uint8"), bitorder="little", count=int(np.prod(shape))
                )
                .reshape(shape)
                .astype(bool)
            )
        for key in ("input", "planned_input", "write", "planned_write", "read"):
            if key not in masks:
                masks[key] = np.zeros_like(next(iter(masks.values())))
        fields[name] = masks
    return fields


def compare_field_masks(fields, channel):
    """Count elements once per field, retaining field identity across the receiver."""
    tally = dict(observed=0, planned=0, missed=0, extra=0)
    for masks in fields.values():
        actual = masks[channel]
        planned = masks["planned_" + channel]
        tally["observed"] += int(actual.sum())
        tally["planned"] += int(planned.sum())
        tally["missed"] += int((actual & ~planned).sum())
        tally["extra"] += int((planned & ~actual).sum())
    return tally


def check_oracle():
    source = json.loads(ORACLE.read_text())
    methods = {"opaque_index": [], "write_then_read": [], "toggle_branch": []}
    replay_regions = {
        (r["method"], r["seed"], r["call"]): r["regions"]
        for r in json.loads(GUARD.read_text())["rows"]
        if r["implementation"] == "archive"
    }
    for row in source["rows"]:
        method = row["method"]
        if method not in methods:
            continue
        fields = decode_masks(row, source["mask_dictionary"])
        result = {"seed": row["seed"], "call": row["call"]}
        for channel in ("input", "write"):
            result[channel] = compare_field_masks(fields, channel)
        if method == "opaque_index":
            y, z = fields["y"], fields["z"]
            selected_rows = np.flatnonzero(z["input"].any(axis=1))
            result.update(
                selected_z_rows=selected_rows.tolist(),
                expected_pattern=bool(
                    y["input"].all()
                    and y["planned_input"].all()
                    and z["planned_input"].all()
                    and len(selected_rows) == 1
                    and z["input"][selected_rows].all()
                    and result["input"] == dict(observed=1056, planned=3072, missed=0, extra=2016)
                    and result["write"]["planned"] == result["write"]["observed"] == 0
                ),
            )
        elif method == "write_then_read":
            buf = fields["buf"]
            result.update(
                read_elements=int(buf["read"].sum()),
                write_indices=np.flatnonzero(buf["write"]).tolist(),
            )
            result["expected_pattern"] = bool(
                result["read_elements"] == 30
                and result["input"] == dict(observed=10, planned=30, missed=0, extra=20)
                and result["write"] == dict(observed=20, planned=20, missed=0, extra=0)
                and np.array_equal(buf["input"], buf["read"] & ~buf["write"])
            )
        else:
            v, flag = fields["v"], fields["flag"]
            k = np.flatnonzero(flag["input"]).tolist()
            actual = np.flatnonzero(v["input"]).tolist()
            pred = np.flatnonzero(v["planned_input"]).tolist()
            result.update(
                flag=k,
                actual_v_rows=actual,
                planned_v_rows=pred,
                expected_pattern=bool(
                    len(k) == len(actual) == len(pred) == 1
                    and {actual[0], pred[0]} == {k[0], (k[0] + 50) % 100}
                    and actual != pred
                    and result["input"] == dict(observed=2, planned=2, missed=1, extra=1)
                    and result["write"] == dict(observed=1, planned=1, missed=0, extra=0)
                ),
            )
        recorded = replay_regions[(method, row["seed"], row["call"])]
        result["matches_guard_archive_replay"] = all(
            result[k] == recorded[k] for k in ("input", "write")
        )
        methods[method].append(result)
    return {
        m: dict(
            calls=len(rows),
            verified=sum(r["expected_pattern"] and r["matches_guard_archive_replay"] for r in rows),
            rows=rows,
        )
        for m, rows in methods.items()
    }


class GatherLog:
    """Record every selected row while returning exactly the native ndarray result."""

    def __init__(self, array):
        self.array = array
        self.rows = []

    def __getitem__(self, index):
        self.rows.extend(np.asarray(index).ravel().tolist())
        return self.array[index]


def armap_example():
    obj = apps.ARMap(np.random.default_rng(0))
    args = obj.client_step(0, np.random.default_rng([0, 0]))
    fn = apps.ARMap.localize
    candidate = set(np.concatenate([obj.cells[c] for c in args[1]]).tolist())
    analyzer = footprint.Analyzer(fn)
    units = runtime.units_of(obj, analyzer.plan(obj, args))
    plans = {}
    for name in ("desc", "xyz"):
        selected = set()
        matched = [
            u for u in units if u.lp == (("a", name),) and u.kind == "arr" and u.mode in ("r", "rw")
        ]
        for u in matched:
            if u.cols is not None:
                raise ValueError(f"Unexpected partial column selection for {name}")
            selected.update(
                range(getattr(obj, name).shape[0]) if u.rows is None else u.rows.tolist()
            )
        plans[name] = (selected, [bool(u.exact) for u in matched])
    shadow = copy.copy(obj)
    shadow.desc, shadow.xyz = GatherLog(obj.desc), GatherLog(obj.xyz)
    result = fn(shadow, *args)
    original = fn(obj, *args)
    observed = set(shadow.xyz.rows)
    pred, flags = plans["xyz"]
    return dict(
        seed=0,
        zero_based_call=0,
        cell_ids=args[1],
        declared_xyz_shape=list(obj.xyz.shape),
        unique_candidates=len(candidate),
        observed_xyz_lookups=len(shadow.xyz.rows),
        unique_observed_xyz=len(observed),
        unique_planned_xyz=len(pred),
        missing_xyz_rows=sorted(observed - pred),
        extra_xyz_rows=len(pred - observed),
        candidate_equals_planned_xyz=candidate == pred,
        descriptor_rows_match=(set(shadow.desc.rows) == candidate == plans["desc"][0]),
        xyz_unit_exact_flags=flags,
        return_equal=bool(runtime.deep_equal(result, original)),
        return_values=result.tolist(),
        plan=analyzer.plan_src,
        sorted_candidates=sorted(candidate),
        observed_xyz_rows_in_order=shadow.xyz.rows,
        sorted_planned_xyz=sorted(pred),
    )


def count_true_runs(mask):
    """Number of contiguous true segments in the C-order flattened runtime mask."""
    flat = np.asarray(mask, dtype=bool).ravel()
    if not flat.size:
        return 0
    return int(flat[0]) + int(np.count_nonzero(flat[1:] & ~flat[:-1]))


def writeback_example(cls, archive):
    """Reconstruct these kernels' per-call writes, then charge the union at session close."""
    obj = cls(np.random.default_rng(0))
    fn = getattr(cls, cls.OFFLOAD)
    analyzer = footprint.Analyzer(fn)
    deferred_union = {}
    rows = []
    eager, default = (archive["strategies"][m] for m in ("SAF-noDefer", "SAF"))
    for i in range(len(eager["down"])):
        args = obj.client_step(i, np.random.default_rng([0, i]))
        units = runtime.units_of(obj, analyzer.plan(obj, args))
        payload = 0
        descriptor_bytes = 0
        seen = set()
        for u in units:
            if u.mode not in ("w", "rw"):
                continue
            if u.kind != "arr" or len(u.lp) != 1:
                raise ValueError(f"Unsupported example write: {u.kind} at {u.lp}")
            field = u.lp[0][1]
            array = getattr(obj, field)
            key = (
                field,
                None if u.rows is None else u.rows.tobytes(),
                None if u.cols is None else u.cols.tobytes(),
            )
            if key in seen:
                continue
            seen.add(key)
            if u.rows is None and u.cols is None:
                payload += array.nbytes
                # Immediate whole-array write-back charges data only. The eventual
                # whole-array flush charges a single additional descriptor.
                deferred_union[field] = "whole"
            else:
                if u.rows is None or u.cols is None:
                    raise ValueError(
                        "Example requires a whole array or an explicit row-column rectangle"
                    )
                if field not in deferred_union:
                    deferred_union[field] = np.zeros(array.shape[:2], bool)
                deferred_union[field][np.ix_(u.rows, u.cols)] = True
                cell_bytes = array.itemsize * int(np.prod(array.shape[2:]))
                payload += int(len(u.rows) * len(u.cols) * cell_bytes)
                # The eager rectangle charge uses one base descriptor plus true
                # runs in the adjacency of its row IDs. A contiguous 512-row
                # tile has one adjacency run, hence two 8-byte descriptors.
                descriptor_bytes += runtime.RUN_B * (1 + count_true_runs(np.diff(u.rows) == 1))
        returned = runtime.psize(fn(obj, *args))
        rows.append(
            dict(
                call=i,
                unique_write_descriptors=len(seen),
                ideal_session_unmerged_call_payload=payload,
                eager_descriptors=descriptor_bytes,
                return_bytes=returned,
                archive_eager_down=eager["down"][i],
                archive_deferred_down=default["down"][i],
            )
        )
    flush_payload = flush_desc = 0
    fields = {}
    for name, mask in deferred_union.items():
        array = getattr(obj, name)
        if isinstance(mask, str):
            payload, runs = array.nbytes, 1
        else:
            payload = int(mask.sum()) * array.itemsize * int(np.prod(array.shape[2:]))
            # The partial-array flush counts runs in the entire flattened 2-D
            # ownership mask, a different quantity from eager row adjacency.
            runs = count_true_runs(mask)
        fields[name] = dict(
            shape=list(array.shape),
            dtype=str(array.dtype),
            ideal_union_bytes=payload,
            flush_runs=runs,
        )
        flush_payload += payload
        flush_desc += runtime.RUN_B * runs
    for row in rows:
        row["reconstructed_eager_down"] = (
            row["return_bytes"]
            + row["ideal_session_unmerged_call_payload"]
            + row["eager_descriptors"]
        )
        row["reconstructed_deferred_down"] = row["return_bytes"]
    rows[-1]["reconstructed_deferred_down"] += flush_payload + flush_desc
    return dict(
        seed=0,
        calls=len(rows),
        fields=fields,
        ideal_separate_payload=sum(r["ideal_session_unmerged_call_payload"] for r in rows),
        ideal_union_payload=flush_payload,
        union_flush_descriptors=flush_desc,
        eager_descriptors=sum(r["eager_descriptors"] for r in rows),
        return_bytes=sum(r["return_bytes"] for r in rows),
        archive_eager_down=sum(eager["down"]),
        archive_deferred_down=sum(default["down"]),
        archive_eager_up=sum(eager["up"]),
        archive_deferred_up=sum(default["up"]),
        matching_eager_calls=sum(
            r["archive_eager_down"] == r["reconstructed_eager_down"] for r in rows
        ),
        matching_deferred_calls=sum(
            r["archive_deferred_down"] == r["reconstructed_deferred_down"] for r in rows
        ),
        rows=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "footprint_examples.json")
    cfg = parser.parse_args()
    examples = check_oracle()
    ar = armap_example()
    archive = {r["app"]: r for r in json.loads(ARCHIVE.read_text())}
    write = {
        cls.__name__: writeback_example(cls, archive[cls.__name__])
        for cls in (apps.OnlineLearner, apps.TileEnhancer)
    }
    files = [Path(__file__), ORACLE, GUARD, ARCHIVE] + [
        SAF / name for name in ("apps.py", "footprint.py", "runtime.py")
    ]
    ok = (
        all(e["calls"] == e["verified"] == 60 for e in examples.values())
        and ar["return_equal"]
        and not ar["missing_xyz_rows"]
        and ar["candidate_equals_planned_xyz"]
        and ar["descriptor_rows_match"]
        and all(
            r["matching_eager_calls"] == r["matching_deferred_calls"] == r["calls"] == 30
            for r in write.values()
        )
    )
    result = dict(
        verified=ok,
        numpy=np.__version__,
        python=sys.version,
        decoded_oracle=examples,
        armap=ar,
        writeback=write,
        sha256={f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
    )
    cfg.output.write_text(
        json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8"
    )
    print({m: (e["verified"], e["calls"]) for m, e in examples.items()})
    print(
        "ARMap (candidate, unique observed, missing):",
        ar["unique_candidates"],
        ar["unique_observed_xyz"],
        ar["missing_xyz_rows"],
    )
    for m, r in write.items():
        print(
            m,
            "archive (eager/deferred):",
            r["archive_eager_down"],
            r["archive_deferred_down"],
            "matching calls:",
            r["matching_eager_calls"],
            r["matching_deferred_calls"],
        )
    return int(not ok)


if __name__ == "__main__":
    raise SystemExit(main())
