# Element-level footprint coverage and semantic replay

The experiment compares the archived planner with a separate observer of NumPy array consumption and writes. A second replay checks returned values and client states using the default runtime, a direct-field guard and immediate write-back. The original SAF files remain the source for each run.

## Reproduction

From the directory containing `SAF`, run these commands with Python 3.12 and NumPy 1.26. The recorded environment was Windows 11, Python 3.12.4 and NumPy 1.26.4.

```powershell
python -B SAF/extended/oracle/array_oracle.py --calls 20 --output SAF/extended/oracle/oracle_rerun.json
python -B SAF/extended/oracle/guard_bench.py --calls 20 --output SAF/extended/oracle/guard_rerun.json
```

The unmodified original robustness runner uses a fixed relative output path. The published local replay is in `replay/results/robust.json`. To reproduce it from a new directory, create a fresh work directory with a `results` subdirectory, change into it and run `python -B` followed by the absolute path to `SAF/robust.py`.

## Independent observation

The observer wraps the top-level one- and two-dimensional ndarray fields of each receiver, runs the original method and records root-relative element coordinates. A basic slice or alias keeps its mapping to the root array. A scalar read, fancy-index copy, arithmetic operation, reduction or explicit copy records the positions that operation consumes. In-place multiplication records reads and writes. Direct assignment records writes. The read-before-first-write mask excludes old values fully overwritten before their first read. For example, `write_then_read` overwrites 20 elements of a 30-element window before summing it. Ten old values are needed even though all 30 elements contribute to the sum. Shape and length queries carry no element reads.

The observer accepts the operations used by these methods and rejects unhandled implicit array conversion. It independently checks the instrumented return and complete state digest against ordinary NumPy execution on every one of the 840 calls. It does not track Python scalar fields, dictionary semantics, nested arrays, general third-party kernels, byte-level CPU reads or object identity. The original 12 methods come from the 15-method robustness suite. The three remaining methods emphasize dictionaries or nested objects and were excluded from this element audit.

The predicted sets are the unions of the original `Analyzer.plan` records after `runtime.units_of` resolves paths. For input we include reads, read-writes and inexact regions requiring old values. For output we include write and read-write regions. Set comparison occurs before transfer-block rounding, cache reuse and deferred write-back. Exact means both sets equal their respective observations. Strict superset means both cover their observations and either contains extra elements. A call with any missing observed element counts as a miss.

`oracle_results.json` records per-call counts, analyzed plans, source hashes and complete bitmaps for observed reads, required input, writes, predicted input and predicted writes. Each bitmap identifier indexes `mask_dictionary`. Decode its base64 `bits`, apply zlib decompression, use `numpy.unpackbits(..., bitorder="little")`, trim padding to the product of `shape`, then reshape. A field or channel omitted from a call has an empty mask.

## Coverage results

Each method has 20 successive calls for each of seeds 0, 1 and 2. Counts below describe pairs of input and output sets per call.

| Methods | Calls | Exact | Strict superset | With missing elements | Static fallback |
|---|---:|---:|---:|---:|---:|
| Twelve archived methods | 720 | 311 | 409 | 0 | 0 |
| New write-before-branch probe | 60 | 0 | 0 | 60 | 0 |
| New array-iteration fallback control | 60 | 0 | 60 | 0 | 60 |

Across the 720 original calls the observer recorded 324,527 required input elements and 115,704 written elements, counting each position once per call in each set. Predictions added 370,481 input elements and 2,940 output elements. For instance, the opaque index and index-of-index methods selected more input than execution consumed. In the helper-mutation method a single count was updated, but the planner marked the full count vector writable. On the iteration control the archived analyzer rejected iteration over a state container and covered the entire receiver.

The new probe flips `self.flag[k]` then uses its new value to choose between `self.v[k]` and `self.v[(k + 50) % 100]`. The generated plan records the store without applying it before evaluating the branch. Every invocation predicted the other array element. With a new cache-free mirror on each invocation, the archived runtime returned an incorrect value 60 times. All 60 physical client-state digests still matched and the runtime recorded zero faults.

## Direct-field guard and execution results

`direct_guard.py` scans the original method's AST. It finds receiver fields used by direct stores or deletes and fields mentioned directly in predicates of `if`, conditional expressions and `while`. When the sets overlap it chooses the packaged Full protocol for that method's entire session. The rule ignores statement order and does not resolve aliases, helper calls, indirect writes or implicit control. Methods outside these syntactic conditions can still miss input or return incorrect results. The guard selects the write-before-branch probe and selects none of the twelve original methods or ten main application methods.

`guard_results.json` contains a fresh semantic and footprint replay of the 12 originals and the write-before-branch probe, with the same seeds and 20-call sessions. The return value and logical client state are both compared with the independent reference on each call. The physical final state is checked after flushing each session. Immediate write-back uses the packaged `defer=False` option while retaining the server cache.

| Runtime | Original calls matching both / 720 | Original final states / 36 | Probe calls matching both / 60 | Probe final states / 3 |
|---|---:|---:|---:|---:|
| Archived default | 629 | 33 | 1 | 0 |
| Direct-field guard | 629 | 33 | 60 | 3 |
| Archived with immediate write-back | 720 | 36 | 31 | 3 |
| Guard with immediate write-back | 720 | 36 | 60 | 3 |

On the probe the archived default returned the expected value 21 times and produced a matching logical state four times. Both checks passed together once. The guard widened all 60 probe calls to whole-state transfer with no missing observed elements. Total accounted upload and download across the 60 calls rose from 5,529 bytes with the incorrect default to 112,866,954 bytes with Full. For the original twelve methods, the guard caused zero extra fallbacks and the region counts stayed identical. Disabling deferral increased total accounted transfer over the original 720 calls from 916,115 to 1,941,659 bytes. These are local runtime byte counts.

For the original methods, default-runtime failures concentrated in `alias_inplace` (3/60 matching returns and logical states) and `write_then_read` (26/60 matching returns and 60/60 matching logical states). The generated robustness wrapper calls another client-step function, and the packaged field analysis returns an empty set of locally visible fields for that wrapper. The runtime also skips an array's upload when any ownership entry exists for its path, including ownership of a subregion. In a cold session followed by another call, a newly required region can therefore contain stale or uninitialized values. Turning off deferral eliminated the observed failures on these 12 methods. It did not fix the independently observed write-before-branch omission.

The historical `SAF/results/robust.json` reports 900/900. Running the original `robust.py` unchanged in this environment produced 600/900 under its own check, which combines the returned value and the immediate physical client-state digest. Each of `alias_inplace`, `nested_write`, `helper_mutation`, `write_then_read` and `rebind_dict` scored 0/60 under that check. All other ten methods scored 60/60. The local replay recorded zero faults and zero static fallbacks. Immediate physical state can differ during a deliberately deferred session. The logical replay above also observed incorrect return values, which state deferral alone cannot excuse. The historical run configuration cannot be reconstructed from the archived robustness JSON.
