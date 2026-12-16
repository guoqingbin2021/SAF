"""Replay the original records and audit the extended TCP receipts and page transfers."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean
import struct

from tcp_mutable import SAF, runtime
from workloads import DATASETS, HERE, PAGE, SEEDS, apply_edits, make_session


def field_pages(obj, fields):
    pages = {}
    for field in fields:
        data = getattr(obj, field["name"]).tobytes()
        if len(data) != field["nbytes"]:
            raise ValueError("Field length mismatch")
        for i in range(field["pages"]):
            pages[field["base_block"] + i] = data[i * PAGE : (i + 1) * PAGE]
    return pages


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(raw, binary=None):
    traces = json.loads((HERE / "demand_traces.json").read_text())["sessions"]
    protocols = raw["protocols"]
    finite = set(protocols) & {"FIFO", "LRU", "SIEVE", "3L", "S4FIFO"}
    all_sessions = {(d, s) for d in DATASETS for s in SEEDS}
    assert len(raw["sessions"]) == len(all_sessions)
    assert raw["client_pid"] != raw["worker_pid"]
    source_files = {
        p.name: p
        for p in [
            *HERE.glob("*.py"),
            HERE / "demand_traces.json",
            HERE.parent / "cache_policies" / "policy_native.cpp",
            HERE.parent / "cache_policies" / "audit.c",
            HERE.parent / "cache_policies" / "policy_worker.py",
            SAF / "runtime.py",
            SAF / "footprint.py",
            SAF / "extended/oracle/direct_guard.py",
            SAF / "extended/tcp/tcp_bench.py",
        ]
    }
    source_checks = {}
    if binary is not None:
        source_files["policy_native"] = binary
    for name, digest in raw["sha256"].items():
        if name == "policy_native" and binary is None:
            continue
        actual = sha(source_files[name])
        assert actual == digest, name
        source_checks[name] = actual
    for name, digest in raw["data_sha256"].items():
        assert sha(HERE / "data" / (name + ".zip")) == digest == DATASETS[name][1]
    verified_rows = 0
    cache = defaultdict(lambda: defaultdict(Counter))
    seeds = defaultdict(lambda: defaultdict(list))
    stats = defaultdict(lambda: defaultdict(list))
    for session in raw["sessions"]:
        d, s = session["dataset"], session["seed"]
        all_sessions.remove((d, s))
        trace = traces[f"{d}_s{s}"]
        obj, events = make_session(d, s)
        assert session["calls"] == len(events) == len(trace["calls"])
        assert not session["fallback"]
        residents = {p: {} for p in protocols}
        groups = defaultdict(list)
        for row in session["rows"]:
            groups[row["call"]].append(row)
        assert set(groups) == set(range(len(events)))
        per_protocol = defaultdict(list)
        for idx, (source, edits, args) in enumerate(events):
            apply_edits(obj, edits)
            before = field_pages(obj, trace["fields"])
            actual = obj.query(*args)
            expected_digest = runtime.digest(obj)
            after = field_pages(obj, trace["fields"])
            observed = set(trace["calls"][idx]["reads"])
            assert trace["calls"][idx]["source_row"] == source
            rows = groups[idx]
            assert Counter(r["protocol"] for r in rows) == Counter(protocols)
            assert sorted(r["order"] for r in rows) == list(range(len(protocols)))
            for r in rows:
                p = r["protocol"]
                assert r["route"] == p and r["ok"] and r["source"] == source
                assert list(actual) == r["actual"] == r["expected"]
                assert expected_digest == r["state_digest"] == r["reference_digest"]
                seq = idx * len(protocols) + r["order"]
                assert seq == r["sequence"]
                payload = struct.pack("<QQdq", seq, args[2], float(actual[1]), int(actual[2]))
                assert hashlib.blake2b(payload, digest_size=16).hexdigest() == r["receipt"]
                assert (
                    r["client_prepare_ns"] + r["exchange_ns"] + r["client_apply_verify_ns"]
                    == r["ns"]
                )
                assert 0 <= r["worker_policy_ns"] <= r["worker_reply_prepare_ns"]
                assert r["up_bytes"] > 0 and r["down_bytes"] > 0
                verified_rows += 1
                per_protocol[p].append(r)
                stats[d][p].append(r)
                if r["retention_changes"] is None:
                    continue
                counters = cache[d][p]
                plan = set(r["planned_page_ids"])
                assert len(plan) == len(r["planned_page_ids"]) and observed <= plan
                old = residents[p]
                new = plan - old.keys()
                stale = {pid for pid in plan & old.keys() if old[pid] != before[pid]}
                clean = plan - (new | stale)
                sent = r["wire_request_page_ids"]
                assert set(sent) == new | stale and len(sent) == len(set(sent))
                added, removed = (set(x) for x in r["retention_changes"])
                assert added <= new and removed <= old.keys()
                keep = (old.keys() - removed) | added
                assert len(keep) == r["retained_pages"]
                if p in finite:
                    assert len(keep) <= raw["capacity_pages"]
                if p == "GuardedColdEager4K":
                    assert not keep
                if p == "GuardedPlanEager4K":
                    assert keep == old.keys() | plan
                residents[p] = {pid: after[pid] if pid in plan else old[pid] for pid in keep}
                counters.update(
                    calls=1,
                    planned=len(plan),
                    observed=len(observed),
                    absent=len(new),
                    stale=len(stale),
                    clean=len(clean),
                    transmitted=len(sent),
                    payload_bytes=sum(len(before[pid]) for pid in sent),
                )
                counters["max_resident"] = max(counters["max_resident"], len(keep))
        for p, rows in per_protocol.items():
            seeds[d][p].append(mean(r["ns"] for r in rows) / 1e6)
    assert not all_sessions
    out = {}
    for d in DATASETS:
        out[d] = {}
        for p, rows in stats[d].items():
            ms = mean(r["ns"] for r in rows) / 1e6
            assert abs(ms - raw["summary"][d][p]["mean_ms"]) < 1e-10
            assert len(rows) == raw["summary"][d][p]["n"]
            cold = [r for r in rows if r["call"] == 0]
            warm = [r for r in rows if r["call"] != 0]
            out[d][p] = dict(
                rows=len(rows),
                mean_ms=ms,
                first_call_mean_ms=mean(r["ns"] for r in cold) / 1e6,
                remaining_mean_ms=mean(r["ns"] for r in warm) / 1e6,
                mean_ms_by_seed=seeds[d][p],
                cache_counts=dict(cache[d][p]),
            )
    return dict(
        verified_rows=verified_rows,
        source_sha256=source_checks,
        dataset_sha256=raw["data_sha256"],
        summary=out,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=HERE / "tcp_extended_results.json")
    ap.add_argument("--output", type=Path, default=HERE / "tcp_extended_verification.json")
    ap.add_argument(
        "--binary", type=Path, help="Check the native executable from the recording host."
    )
    cfg = ap.parse_args()
    if not __debug__:
        raise RuntimeError("Use Python without -O for verification")
    result = verify(json.loads(cfg.input.read_text()), cfg.binary)
    result["input_sha256"] = sha(cfg.input)
    cfg.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(
        result["verified_rows"],
        "records, receipts, transport consistency and source hashes verified",
    )
