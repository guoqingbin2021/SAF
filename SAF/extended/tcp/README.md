# Two-process TCP experiment

This experiment measures two read-only methods from the original SAF suite over a persistent IPv4 loopback connection. A client process prepares arguments and state. A separate worker process runs the original NumPy method and returns its result.

## Reproduce

From the directory containing `SAF`, use Python 3.12 with NumPy 1.26 or later. The published run used NumPy 1.26.4.

```powershell
python -B SAF/extended/tcp/tcp_bench.py --seeds 0 1 2 --calls 10 --output SAF/extended/tcp/tcp_rerun.json
```

`tcp_results.json` contains the 180 measured calls, analyzed plans, plan compilation times, file hashes, environment, protocol order and summary. `ns` is elapsed time in nanoseconds. `up_bytes` and `down_bytes` count serialized messages including the eight-byte frame prefix. These counts exclude TCP/IP headers and connection setup.

## Protocols

All three protocols use in-band pickle protocol 5 and execute the unmodified method on each invocation. The client and worker keep their TCP connection open across calls. The worker constructs a fresh application object for each request.

- **FullRoundTrip** uploads the complete object and arguments, then returns the result and complete object. The client applies the returned state.
- **FullInput** uploads the complete object and arguments, then returns only the result. Both selected methods leave their receiver unchanged. This baseline isolates the effect of selective upload when both protocols already avoid state write-back.
- **PlanRead** compiles `footprint.Analyzer` once and invokes its generated plan on each call. The adapter serializes the reported scalar fields and basic NumPy slices, deduplicating repeated reads of the same field and slice. The worker restores slices at their original coordinates in zero-initialized arrays of the original shape. It returns only the result. The adapter covers the read paths used by these two methods. Caching, general object graphs, state writes and deferred write-back remain outside its scope.

`SensorAnomaly.detect` computes over a rolling window from a 400,000-by-16 buffer and reads every eighth row of a reference matrix. `Planner.plan` searches a rectangle of a 3,000-by-3,000 occupancy grid. The applications, random inputs and client stepping rules come from `SAF/apps.py`.

## Measurement

Windows 11 ran both processes on a Xeon Platinum 8458P with Python 3.12.4 and NumPy 1.26.4. The benchmark set the OpenBLAS, MKL and OpenMP thread limits to one before importing NumPy. Each workload and seed began with one unreported warm-up call per protocol, followed by ten measured calls per protocol. Protocol order was deterministically shuffled for each workload, seed and call. All protocols received the same seed-specific sequence of inputs.

The client clock starts before preparing the protocol payload. It stops after receiving and deserializing the result and applying any returned state. This interval covers per-call plan execution, array selection, serialization, round-trip transmission, worker reconstruction and method execution. Connection establishment, one-time analysis, client stepping, and reference computation and verification occur outside the timed interval. Return values and full client-state digests matched the local reference after all 180 measured calls.

## Observations

Each row aggregates 30 measured calls across three seeds. Bytes are mean application-frame bytes per call. Latencies are milliseconds per call.

| Workload | Protocol | Upload bytes | Download bytes | Mean | Median | p95 |
|---|---|---:|---:|---:|---:|---:|
| SensorAnomaly | FullRoundTrip | 25,633,029 | 25,633,236 | 319.80 | 317.34 | 331.33 |
| SensorAnomaly | FullInput | 25,633,025 | 305 | 288.40 | 283.91 | 312.28 |
| SensorAnomaly | PlanRead | 135,571 | 305 | 254.01 | 251.21 | 265.26 |
| Planner | FullRoundTrip | 9,000,307 | 9,000,270 | 31.94 | 29.90 | 43.52 |
| Planner | FullInput | 9,000,303 | 25 | 19.09 | 17.45 | 28.15 |
| Planner | PlanRead | 23,771 | 25 | 7.10 | 6.35 | 15.43 |

Against FullInput, PlanRead reduced mean application-frame upload volume by 99.47% for SensorAnomaly and 99.74% for Planner. Mean call latency fell by 11.92% and 62.83%, respectively. Seed-specific mean latency reductions ranged from 11.21% to 13.14% for SensorAnomaly and from 62.07% to 63.28% for Planner. These measurements cover one machine, a loopback connection and two read-only workloads. They provide no device energy measurements.
