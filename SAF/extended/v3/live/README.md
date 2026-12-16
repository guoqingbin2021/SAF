# Windows loopback measurements and page-selector checks

Run the commands below from `SAF/extended/v3/live` in the complete experiment tree. The scripts reuse the SAF analyzer, runtime, guard, workload definitions and the two UCI archives in `../../realworld/workloads/data`. The data loader checks both archive hashes. The recorded environment used 64-bit Python 3.12.4, NumPy 1.26.4 and psutil 7.2.2 on Windows 11. The client ran on logical CPU 22 and its spawned worker on 24. Change those numbers for other hosts or pass `--client -1 --worker -1` to skip explicit pinning on systems with psutil affinity support. The measurement scripts set the OpenBLAS, OpenMP and MKL thread limits to one before importing NumPy.

## Verify the reported observations

```powershell
python -B report.py
python -B windows.py
python -B boundary.py
python -B audit_labels.py
```

These commands regenerate the summaries and the deterministic boundary test. They leave the raw TCP and label-width measurements intact. Preserve the archived sources and line endings for hash checks.

- `report.py` checks hashes, source windows, ordering, direct returns, complete post-call client digests, worker receipts, observed read coverage and agreement between page lists. It writes `report.csv` and `report.json`. The 62,400 primary transactions and 74,880 additional transactions passed these checks. `smoke.json` is an early eight-call functionality check and contributes no reported observations.
- `windows.py` checks the raw file hashes against the report and writes `windows.csv` and `windows_pooled.csv`. A window is a source stratum sampled with one seed. The three runs of that window are timing repeats. The raw files retain a legacy summary whose field `mean_ms_by_seed` lists one value per replay in execution order. The report recalculates the values from the raw rows and averages the three replays per seed.
- `boundary.py` writes `boundary.json`. It compares both selectors with NumPy byte-coordinate indexing for 9,680 valid selections. It also exercises field sizes around 4,096 bytes and records how the selectors handle several invalid inputs.
- `audit_labels.py` reads `label_width.json`, verifies method and data results, recomputes transferred pages from direct local execution, and writes all 6,240 cumulative observations to `label_width_prefix.csv`.

## Repeat the measurements

The measurement drivers refuse to overwrite existing raw outputs. Use fresh file names for any additional runs. The commands take a few minutes on the measurement host.

```powershell
python -B measure.py --calls 96 --repeats 3 --client 22 --worker 24 --out new96.json
python -B measure.py --calls 320 --repeats 3 --client 22 --worker 24 --out new320.json
python -B retest.py --calls 96 --repeats 3 --client 22 --worker 24 --out alt96.json
python -B retest.py --calls 320 --repeats 3 --client 22 --worker 24 --out alt320.json
python -B report.py new96.json new320.json alt96.json alt320.json --out new_report
python -B windows.py --report new_report.json --out new_windows
python -B label_width.py --client 22 --out other_width
python -B audit_labels.py other_width.json
```

The worker is a trusted local process. Each run connects over IPv4 loopback, verifies a random launch token and uses one persistent TCP connection with Nagle's algorithm disabled. The application protocol uses Python pickle protocol 5 and eight-byte frame lengths. Use only trusted peers. The measures include framing and exclude TCP/IP headers. Each protocol keeps a separate, initially empty mirror per window with no eviction. The worker allocates a full receiver shape on the first call. A lower byte count therefore need not reduce the worker's allocated memory.

## What changes between protocols

- `StaticFieldDelta4K` and `GuardedPlanEager4K` invoke the earlier implementations on Windows. Timing comparisons here pair protocols from the same run. Earlier WSL results used a different environment.
- `StaticCell4K` binds contiguous page views once and checks every statically identified field. It receives a hand-specified contract for two scalar writes. The two mutable kernels read all their fields across a session.
- `PersistentPlan4K` uses the same transport and arrays. It interprets the guarded plan, derives the write targets and checks only the required pages.
- `CompiledPlan4K` uses `lower.py` to convert that plan to page queries and scalar write targets. The label index of the nearest digit lies in a single-page array. The compiled selector can choose this page without computing distances on the client.
- The separate retest retains all five methods and adds `GroupedPlan4K`. Its specialized path converts indices to page numbers before deduplication and sorting for aligned gathers. Digit calls use its generic path. All three persistent methods and the additional grouped variant send only changed or missing page contents and return the two scalar writes immediately.

Each call includes request preparation, serialization, the worker computation and reply, client updates and receipt verification. Worker component timers are nested in exchange. Input edits, direct reference execution, full digest comparisons, connection setup and teardown are outside call time. The optional `with_setup_ms` column charges analyzer and guard construction once per session to both sides of a comparison, plus lowering for compiled methods. A warm-only row excludes those costs. This convention uses the common analyzer actually measured in the harness. A hand-coded static implementation might avoid the guard.

## Interpreting the data

For each dataset and length, seeds 0 through 4 select five disjoint contiguous windows. The windows for the two lengths have different starts and may overlap. Select `tcp320.json` and phase `prefix` to compare cumulative costs from identical starts. `first` denotes call 1 and `warm` denotes calls 2 through the final call. Call positions in the CSV files start at 1. In raw records they start at 0. Upstream and downstream bytes are per-call averages. Accumulated values sum calls in a window and then average the three replays.

A reduction is 100 times one minus the ratio to the matched StaticCell mean. A negative value denotes a larger cost. A win means a strictly smaller unrounded mean for a seed. Pooled ratios compare the two grand means. Paired ratios average the five percentage reductions. The windows and prefixes overlap across experiments, so the totals describe transactions and do not count independent applications.

In the primary 96- and 320-call runs, the compiled path reduced mean digit time by 9.05% and 8.71% relative to StaticCell. Rental time rose by 5.07% and 0.71%. Grouping lowered preparation time in the rental retest. The grouped protocol took 2.63% less time over 96 calls and 3.46% more over 320. This exploratory result does not support a consistent reduction in elapsed time.

## Supported inputs and representation checks

The selector assumes valid calls, trusted straight-line expressions, fixed contiguous numeric arrays and full-row access. It handles simple scalar indices, unit-step slices and one-dimensional integer gathers on the tested paths. No array changes shape or binding during the sessions. The ordinary gather path normalizes entries before checking their range. It can therefore accept an invalid vector. We checked all 31,200 actual rental indices along with the digit intervals and scalar writes. All were legal. The boundary experiment found no missing pages in its valid input set. It found 929 conservative overestimates on empty selections in single-page fields.

The label-width replay keeps the same 3,823 digit labels and varies only their unsigned integer representation. It measures selector costs and payload bytes without network traffic. Each wider representation made the ordinary compiler reject the indirect read. The two manual alternatives choose every label page or use the known bounds of the nearest-neighbor bucket. The latter rule relies on a nonempty bucket and an exact source check. Neither alternative changes the primary TCP implementation. Every 96-call window eventually touched every static label page. Temporary excess traffic is visible in the prefix file even though the final cumulative differences are zero.

See Section 1 of the supplement for the corresponding tables.
