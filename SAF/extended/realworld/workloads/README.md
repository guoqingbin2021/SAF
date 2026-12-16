# Mutable offloading over TCP on published observations

Two application kernels replay real records from distinct domains in their source order. A client and a separately spawned worker communicate over a single IPv4 loopback TCP connection with Nagle's algorithm disabled. The worker starts each session without application data. The ten sessions use five nonoverlapping windows per dataset and 96 observations per window. Each seed selects a window uniformly within a different fifth of the eligible source records. The clients process identical source records for a given seed. These are designed kernels over public observations. [Sources, attribution, licenses and checksums](DATA.md)

## Kernels and state

The digit workload stably sorts UCI training images by their sum of pixel intensities. Training quantiles define 32 density buckets. Each query compares the distances to training images in its own bucket and to the most recent labeled image in that bucket. The client updates the recent exemplar and label using the preceding real test record. The worker updates the bucket's cumulative error and query count and returns the prediction and the two running counters. The target label is used only to update the error counter after the prediction. Across all protocols the same records, distance computation, tie rule and counters apply.

The rental workload indexes the published hourly counts by date and hour. Absent observations remain NaN. The client initializes only counts before the chosen 2012 window and reveals the preceding observed count before each call. The predictor takes the median of the available lags at 1, 24, 48, 72, 96, 120, 144, 168, 336, 504, 672, 840, 1,008, 1,176 and 1,344 hours. It then uses the current observed count to update cumulative absolute error for that hour of the day and increments its query count. Future counts are absent from the receiver. The kernels measure offloading behavior; no model training is timed.

## Four-protocol pilot

`tcp_mutable.py` runs all four protocols in a deterministically shuffled order for each matched call. Its raw output is `tcp_results.json`. The first call of each session is measured cold. Protocols share in-band pickle protocol 5 and an eight-byte length prefix. The full application-frame counts include arguments, results, update descriptors and metadata. TCP/IP headers and handshakes are excluded.

* **FullRoundTrip** transmits the complete receiver and returns the complete updated receiver.
* **FullInputEager** transmits the complete receiver and returns the result and two updated scalar cells. This strong control uses the known output contract of each kernel. The protocol never consults the local reference or the numerical ground truth when selecting writes.
* **PageDelta4K** maintains a full replica after its first upload. Each call compares every local page against the client's shadow, transmits changed pages, then returns every page that differs across worker execution. The worker detects actual changes by scanning both versions. Full scans and local shadow updates occur within the timed interval.
* **GuardedPlanEager4K** runs the archived AST analyzer, resolver and the direct-field guard. Both workloads selected the sparse path. The digit plan repeats part of the distance computation to obtain its label index. Each call includes plan execution, region-to-linear-page conversion, stale-content comparison, data transfer and eager scalar write-back. The receiver is allocated on the worker and missing regions are initially poisoned. The adapter supports these top-level arrays, whole-row reads and exact scalar updates. Its communication uses actual 4,096-byte pages and pickle frames. The archived in-process SAF uses different array-block geometry. The client advances its page shadow using sent bytes and acknowledged updates. A static fallback routes to FullRoundTrip.

Latency starts before protocol preparation and stops after the reply updates are applied to the client. Opening the connection, static plan construction, client input generation, local reference work and external correctness checks are outside this timer. BLAS, OpenMP and MKL thread limits are one in both processes. A deterministic direct execution supplies the expected return and full post-call state digest. All 3,840 timed pilot invocations matched on both checks.

| Dataset | Protocol | Mean ms | Median ms | p95 ms | Mean upload B | Mean download B |
|---|---|---:|---:|---:|---:|---:|
| Digits | FullRoundTrip | 1.136 | 0.824 | 1.174 | 251,899 | 251,546 |
| Digits | FullInputEager | 0.858 | 0.590 | 0.898 | 251,900 | 215 |
| Digits | PageDelta4K | 0.788 | 0.766 | 1.019 | 5,162 | 328 |
| Digits | GuardedPlanEager4K | 0.718 | 0.692 | 0.947 | 5,071 | 215 |
| Bike | FullRoundTrip | 0.559 | 0.534 | 0.794 | 141,186 | 141,050 |
| Bike | FullInputEager | 0.462 | 0.436 | 0.662 | 141,187 | 229 |
| Bike | PageDelta4K | 0.550 | 0.520 | 0.760 | 5,779 | 459 |
| Bike | GuardedPlanEager4K | 0.503 | 0.482 | 0.709 | 4,491 | 229 |

Each row summarizes 480 calls. Against PageDelta4K the guarded path's mean latency was 8.88% lower for digits and 8.59% lower for rentals; all five paired session means showed this direction on each workload. FullInputEager was faster on rentals for every seed. For digits the guarded path had a lower overall mean than FullInputEager and a higher median, and only three of five seed means favored the guarded path. A single host and sub-millisecond kernel calls make the latency figures sensitive to scheduling.

## Demand trace and reproduction

`export_traces.py` wraps the original receiver arrays during ordinary execution and records the source pages consumed by actual subscriptions. Both kernels consume every element in each selection that the tracer observes. A call lists each needed page once, in first-access order. It excludes local edits, arguments, metadata and output writes. The guarded transport checked that its plan covered every observed demand page on each of the 960 distinct calls. These traces are inputs for separate finite-cache comparisons.

`demand_traces.json` uses `sessions[dataset_sN].reads` for the ordered concatenated page IDs. Each session also records individual calls, source record identifiers, field-specific base IDs and byte lengths. Pages start at the beginning of each field and are 4 KiB, including a possibly shorter final page per field. Page IDs are consistent across seeds within a dataset. The rental traces access only five or six unique read pages per session, so capacities above that working set reveal little about replacement. The digit traces access 60 to 64 distinct pages per session.

From the directory containing `SAF` run the following commands using Python 3.12 and NumPy 1.26 or later. The bundled source archives permit an entirely local replay.

```powershell
python -B SAF/extended/realworld/workloads/fetch_data.py
python -B SAF/extended/realworld/workloads/export_traces.py
python -B SAF/extended/realworld/workloads/tcp_mutable.py --output tcp_mutable_rerun.json
```

## Eleven-protocol mutable TCP experiment

`tcp_extended.py` runs eleven matched protocols over the same 960 source observations. Five finite policies share a 16-page (64 KiB) budget per protocol and session. FIFO, LRU, SIEVE, 3L-Cache and S4-FIFO all use libCacheSim through the same persistent subprocess, JSON pipe, residency queries and reply encoding. The receiver computes the current call before sending the planned page IDs to the policy. The next call uses the resulting resident set. Each method starts cold. Each session has a new policy process with its own history.

The adapter sends the full current call's required pages when the server lacks matching contents. A hit on a locally changed page still requires an upload. Retained pages carry their post-call bytes, and the reply describes additions and removals relative to the previous resident set. The budget counts persistent application data pages. It excludes transient per-call arrays, both peers' metadata and the policy engine's own memory. The guarded variants materialize a transient full-shape receiver filled with sentinel values, then restore its planned pages before calling the kernel. This costs time even when every page hits.

The six controls use the same transport and write receipts. **StaticFieldDelta4K** limits the PageDelta4K input scan to statically identified read and written fields, and it compares only written fields before and after execution on the server. Both kernels read every field and write `errors` and `seen`. **GuardedColdEager4K** retains no pages between calls. **GuardedPlanEager4K** can retain every planned page. **FullInputEager** sends the complete receiver and uses the known two-cell write contract. **FullRoundTrip** sends the complete receiver in both directions. **PageDelta4K** scans all fields on both sides. Each call uses the same application data and native result check. The guarded plans are generated online from the original method and call state. The independent subscription trace is consulted after a call to check coverage. The trace counts logical array subscriptions, with each page counted once per call.

Each request and response carries a sequence number. After the call, the worker hashes the sequence number, group index and actual bytes of the two updated scalar cells with BLAKE2b-128. The client applies the update and verifies the receipt inside the end-to-end timer. The recorded `client_prepare_ns`, `exchange_ns` and `client_apply_verify_ns` sum to elapsed client time. Exchange includes wire framing, serialization, socket I/O, worker preparation, execution, reply preparation and process scheduling. Worker timers are nested inside exchange. The finite policy timer is nested inside worker reply preparation and includes both directions of the local pipe plus resident-set queries. Raw row times use nanoseconds. The `components_ms` summary uses milliseconds. Reference execution, full-state digest comparisons, structural analyzer construction, process start and teardown, and native audit reporting are outside the per-call timers.

The measured setting is IPv4 loopback on one WSL host, Python 3.10.12 and NumPy 2.2.6. The Windows four-protocol pilot above used an earlier transport and worker allocation scheme. The four-page WSL preflight in `tcp_controls_results.json` used Python FIFO/LRU controls and eight protocols. Its component summary uses `_ns` field labels for values already converted to milliseconds. Use `tcp_extended_results.json` for the matched eleven-protocol comparison. It provides raw timings, frames, plan IDs, wire page IDs, residency changes, state digests, receipts, policy training counters, build fingerprints and per-seed means. No device radio, energy or deployed-application measurement is involved.

`verify_extended.py` replays the raw records, recalculates every native result and full-state digest, reconstructs each receipt using an independent binary layout, and checks every guarded upload against actual prior and current page bytes. It also verifies that planned inputs contain every observed page, finite caches respect their budgets, and recorded sources and dataset ZIPs match their hashes. Its output distinguishes absent pages from stale resident pages that required a new copy and clean resident pages that could be reused.

Build the pinned Linux policy adapter as described in the adjacent `cache_policies` directory. From the directory containing `SAF`, run:

```sh
python3 -B SAF/extended/realworld/workloads/tcp_extended.py --capacity 16 --output tcp_extended_rerun.json
python3 -B SAF/extended/realworld/workloads/verify_extended.py --input tcp_extended_rerun.json --output tcp_extended_rerun_verification.json
```

### Matched results

All 10,560 calls matched independent direct execution on their return value and entire client state, and all 10,560 write receipts checked. The 960 distinct inputs covered both kernels with zero guard fallbacks. Every table entry for a single domain summarizes 480 calls. Frame sizes include the protocol identifier, sequence number, pickle metadata and application reply. A shorter policy name can change the encoded length even when two policies upload identical pages.

| Protocol | Digits mean / median / p95 (ms) | Digits mean up / down (B) | Rentals mean / median / p95 (ms) | Rentals mean up / down (B) |
|---|---:|---:|---:|---:|
| FullRoundTrip | 28.147 / 22.953 / 80.203 | 251,893 / 251,587 | 0.748 / 0.733 / 0.905 | 141,240 / 141,090 |
| FullInputEager | 14.937 / 11.646 / 43.944 | 251,894 / 256 | 0.538 / 0.529 / 0.672 | 141,207 / 269 |
| PageDelta4K | 0.839 / 0.672 / 0.928 | 5,125 / 363 | 0.488 / 0.464 / 0.636 | 5,823 / 482 |
| StaticFieldDelta4K | 0.725 / 0.477 / 0.736 | 5,138 / 359 | 0.388 / 0.361 / 0.510 | 5,836 / 481 |
| GuardedPlanEager4K | 0.740 / 0.670 / 1.073 | 5,049 / 262 | 0.499 / 0.478 / 0.656 | 4,549 / 273 |
| GuardedColdEager4K | 0.720 / 0.654 / 1.063 | 18,479 / 260 | 0.496 / 0.473 / 0.635 | 15,645 / 273 |
| FIFO | 0.859 / 0.796 / 1.248 | 11,635 / 277 | 0.583 / 0.553 / 0.740 | 4,535 / 278 |
| LRU | 0.843 / 0.790 / 1.152 | 11,582 / 277 | 0.583 / 0.557 / 0.755 | 4,534 / 278 |
| SIEVE | 0.843 / 0.781 / 1.182 | 11,556 / 276 | 0.578 / 0.554 / 0.735 | 4,536 / 278 |
| 3L-Cache | 0.857 / 0.796 / 1.224 | 11,581 / 277 | 0.579 / 0.558 / 0.750 | 4,533 / 278 |
| S4-FIFO | 0.858 / 0.808 / 1.227 | 11,386 / 276 | 0.755 / 0.551 / 0.744 | 4,537 / 278 |

On digits, GuardedPlanEager4K reduced mean latency by 11.81% against PageDelta4K. Four of five windows had this ordering. StaticFieldDelta4K was 0.015 ms faster than the guarded path overall. Full-page replication incurs an initial transfer. For PageDelta4K, the first calls of the five digit sessions averaged 13.975 ms, and the other 475 calls averaged 0.701 ms. StaticFieldDelta4K averaged 21.330 and 0.508 ms for these same groups. GuardedPlanEager4K averaged 0.748 and 0.740 ms.

On rentals, GuardedPlanEager4K used fewer upload bytes than either delta method, but took 2.35% longer on average than PageDelta4K and 28.58% longer than StaticFieldDelta4K. The cold guarded variant used more upload bytes than the unbounded version in both domains and had slightly lower mean latency on this loopback host. S4-FIFO served the very first rental call in the experiment. The call took 86.079 ms, including 84.825 ms in the shared rental kernel and 0.199 ms in the policy bridge. The full table includes it. Across the 475 rental calls after each session's first, S4-FIFO averaged 0.575 ms, SIEVE 0.575 ms and 3L-Cache 0.576 ms.

The digit plans contained 3,750 per-call page references and covered the 3,292 observed references. Here an absent page is one the worker lacks before each call. A stale page is resident but the client's current bytes have changed. The figures below sum over all five initially cold digit sessions.

| Retention policy | Absent pages | Stale pages | Clean hits | Page payload uploaded (B) |
|---|---:|---:|---:|---:|
| No retention | 3,750 | 0 | 0 | 8,601,184 |
| Unbounded | 310 | 870 | 2,570 | 2,180,523 |
| FIFO | 1,082 | 870 | 1,798 | 5,340,459 |
| LRU | 1,076 | 870 | 1,804 | 5,315,883 |
| SIEVE | 1,073 | 870 | 1,807 | 5,302,507 |
| 3L-Cache | 1,076 | 870 | 1,804 | 5,315,883 |
| S4-FIFO | 1,053 | 870 | 1,827 | 5,220,587 |

On rentals, all five finite policies fit each window's five or six pages. Each had 29 absent pages, 473 stale pages and 2,201 clean hits over the five sessions. The finite policies and unbounded retention each uploaded 2,017,152 application-page bytes, across 502 sent pages. Transferring every planned page used 7,323,648 bytes. The native policy bridge took 0.104–0.109 ms per call across the five finite digit policies and 0.073–0.075 ms on rentals. These timings include the adapter and its IPC.

The native audit counted zero 3L-Cache booster creations and zero S4-FIFO model predictions on all ten short sessions. The finite comparisons therefore exercise startup configurations. S4-FIFO in the live adapter received its default 10,000-request feature collection window for an unknown-length stream. The figures above describe 96-call sessions and 16-page retention on these two workloads. A separate longer stream is required to exercise learned behavior.
