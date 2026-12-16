# Guarded immediate write-back on ten main applications

## Execution replay

`replay.py` combines the direct-field conflict check in `../oracle/direct_guard.py` with immediate write-back. A conflict selects the full-object strategy. All ten original offloaded methods passed the syntactic check, so all their calls used SAF with caching on and deferred write-back off. We used seeds 0, 1 and 2 and 30 successive calls per seed and application. Each local reference followed the same application initialization, step and argument-generation rules as the candidate.

All 900 returned values and logical post-call state digests matched their local references. After each of the 30 sessions the complete client-state digest matched. The runtime recorded zero faults. Six worker processes executed independent sessions on Windows 11 with Python 3.12.4 and NumPy 1.26.4. Each worker set its OpenBLAS, MKL and OpenMP thread limits to one before importing NumPy.

The per-session JSON files in `results/` contain concrete candidate and reference returns, per-call state digests, transfer accounting, archived byte counts, and local timing fields. The field `call_path_ns` measures the in-process runtime path on this machine. `reference_step_execution_digest_ns` includes client stepping, method execution and two state digests. Neither timing field is used for the LTE comparison. `results/environment.json` records source hashes and environment details.

## Byte comparison

A separate same-host replay instantiated the packaged `STRATEGIES["SAF-noDefer"]` strategy and independently regenerated the 900 calls. Its uplink bytes, downlink bytes, RTT counts, returned values and logical states matched the guarded candidate in all 900 calls. All 30 final states matched. Per-call checks are in `same_host_nodefer.json`.

Against the historical no-defer traces, both uplink and downlink bytes matched exactly on 460/900 calls and were within one byte in both directions on 824/900. Uplink matched on 551/900 and downlink on 716/900. The largest per-call differences were 1,118 bytes uplink (IntentAssistant) and one byte downlink. All 900 RTT counts matched. Across the ten applications, the replay recorded 259,184,641 uplink and 186,975,287 downlink bytes. The archives recorded 259,182,434 and 186,975,469. The archived file contains byte counts but does not identify the cause of the cross-environment differences.

## Same-archive LTE comparison

`archive_lte.py` calls the original `analyze.model` on every strategy's own archived trace. For each application and seed it averages 30 predicted call latencies under the original LTE profile (10 Mbps up, 40 Mbps down, 45 ms RTT). It takes the minimum of the five offloading baselines' mean latencies for that application and seed. The ratio divides the archived candidate mean by that minimum. Each of the eight partial-footprint workloads receives equal weight in the geometric mean of ratios. The reduction is one minus that geometric mean. No new-workstation execution or planning times enter this calculation. The no-defer archive supplies the performance estimate because the guard takes the no-defer path on all ten methods, as checked in the independent replay.

| Seed | Eager-write-back reduction | Archived default reduction |
|---:|---:|---:|
| 0 | 67.68% | 69.26% |
| 1 | 67.94% | 69.91% |
| 2 | 67.74% | 69.07% |
| Three-seed geometric aggregation | 67.79% | 69.42% |

All 24 partial-footprint app-by-seed cells favored the archived eager-write-back strategy. In the two controls, Delta was faster by about 0.02% on KeywordSpotter and 0.05% on HARClassifier. The full per-cell values and baseline names are in `archive_lte.json`. This is a profile-model comparison for the handcrafted benchmark suite, with five remote baselines and no local-execution alternative in the denominator.

## Reproduce

From the directory containing `SAF`, run the following commands with Python, NumPy and SciPy installed. The replay output should go into a fresh directory.

```powershell
python -B SAF/extended/guarded_main/replay.py --workers 6 --out SAF/extended/guarded_main/rerun
python -B SAF/extended/guarded_main/same_host_control.py --workers 6 --traces SAF/extended/guarded_main/rerun --out SAF/extended/guarded_main/control_rerun.json
python -B SAF/extended/guarded_main/archive_lte.py
```

The final command regenerates `archive_lte.json` from the three unchanged `bench_final_s*.json` files.
