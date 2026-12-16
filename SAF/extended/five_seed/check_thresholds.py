"""Verify four local/offload threshold decisions on the 50 same-host raw sessions."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "trace"))
import model_checks as checks


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_inputs():
    profiles = checks.analyze
    strategies = [*profiles.BASE, "SAF", *profiles.ABL]
    files = sorted((HERE / "results").glob("*_s[0-4].json"))
    hashes = {}
    sessions = set()
    records = []
    for path in files:
        source = path.read_bytes()
        run = json.loads(source)
        app, seed = run["app"], run["seed"]
        if path.stem != f"{app}_s{seed}" or set(run["strategies"]) != set(strategies):
            raise ValueError(f"Unexpected raw session identity or strategies: {path}")
        hashes[path.name] = hashlib.sha256(source).hexdigest()
        sessions.add((app, seed))
        for strategy in strategies:
            fields = run["strategies"][strategy]
            records.append([*[fields[k] for k in checks.KEYS], run["exec"]])

    apps = sorted({app for app, _ in sessions})
    if len(apps) != 10 or sessions != {(app, seed) for app in apps for seed in range(5)}:
        raise ValueError("Expected five raw sessions per workload and ten workloads")
    # One row per workload/seed/strategy. Closing bytes are already in its last downlink.
    matrix = np.asarray(records, dtype=float)
    if matrix.shape != (500, 5, 30) or not np.isfinite(matrix).all():
        raise ValueError("Expected five finite model inputs for each of 30 calls")
    return matrix.transpose(1, 0, 2), hashes


def audit():
    raw, hashes = load_inputs()
    calls = [v.reshape(-1) for v in raw]
    means = [v.mean(axis=1) for v in raw]
    run = {"exec": calls[-1], "strategies": {"candidate": dict(zip(checks.KEYS, calls[:4]))}}
    counts, maxima = {}, {}
    for net, (up, down, rtt) in checks.analyze.NETS.copy().items():
        rate, ratio = up * 1e6, down / up
        for delta in (3.0, 10.0):
            with patch.object(checks.analyze, "DEV", delta):
                direct = checks.analyze.model(run, "candidate", net)
            for level, inputs in (("calls", calls), ("means", means)):
                modeled = checks.model(inputs, delta, rate, ratio, rtt)
                for i, metric in enumerate(("T", "E")):
                    reference = direct[i]
                    if level == "means":
                        reference = reference.reshape(-1, 30).mean(axis=1)
                    checks.maximum(
                        maxima, f"{level}_{metric}_vs_named_model", modeled[i] - reference
                    )
                    if not np.allclose(modeled[i], reference, atol=checks.TOL, rtol=checks.TOL):
                        raise ValueError(
                            f"Named cost model differs: {net}/{delta}/{level}/{metric}"
                        )
                    for axis in ("delta", "B"):
                        key = f"{level}_{metric}_{axis}"
                        if key not in counts:
                            counts[key] = checks.counts()
                        checks.test_axis(
                            inputs,
                            metric,
                            axis,
                            delta,
                            rate,
                            ratio,
                            rtt,
                            modeled[i],
                            counts[key],
                            maxima,
                        )

    totals = {
        k: sum(v[k] for v in counts.values())
        for k in (
            "points",
            "raw_disagreements",
            "disagreements_outside_tolerance",
            "denominator_positive",
            "denominator_zero",
            "denominator_negative",
            "boundary_failures",
            "side_checks",
            "side_disagreements",
        )
    }
    return dict(
        inputs="50 raw workload-seed records, 10 strategies, 30 calls per session",
        profile_Mbps_Mbps_s=checks.analyze.NETS,
        slowdowns=[3, 10],
        comparison="T=latency, E=device energy; delta=device/host slowdown, B=uplink bit/s. For B, downlink/uplink and RTT are fixed at the profile values.",
        call_points=counts["calls_T_delta"]["points"],
        session_mean_points=counts["means_T_delta"]["points"],
        strict_test="remote < local; equality is a tie",
        tolerance=checks.TOL,
        relative_boundary_displacement=checks.SIDE,
        overall=totals,
        by_level_metric_axis=counts,
        absolute_error_maxima=maxima,
        source_sha256={
            p.name: sha(p)
            for p in (Path(__file__), Path(checks.__file__), Path(checks.analyze.__file__))
        },
        raw_sha256=hashes,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "threshold_checks.json")
    output = parser.parse_args().output
    results = audit()
    output.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(results["overall"]))
    errors = ("raw_disagreements", "boundary_failures", "side_disagreements")
    raise SystemExit(int(any(results["overall"][key] for key in errors)))
