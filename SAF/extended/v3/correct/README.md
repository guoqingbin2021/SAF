# Serial state-transfer replay and counterexamples

## Run from the artifact root

The root contains the `SAF` directory. Keep the source tree together. This experiment imports the unchanged files `SAF/apps.py`, `robust.py`, `runtime.py`, `footprint.py` and three modules under `SAF/extended/oracle/`. Python 3.12.4 and NumPy 1.26.4 were used on Windows. The drivers set OpenBLAS, MKL, OMP and NumExpr thread limits to one before importing NumPy. The default worker count is seven. There is no GPU dependency, data download, model training or network service.

To check the retained records without rerunning methods, use

```text
python -B SAF/extended/v3/correct/verify.py
```

The check verifies source hashes, seed schedules, call counts, closing charges, route counts and the numerical columns of the summaries. It checks the archived results, including failed configurations. A source checkout that changes line endings can change bytewise hashes. Use the supplied archive when verifying hashes.

The following commands regenerate the data in this directory. Run them in an extracted copy if the original outputs must be kept. Pass `--workers 2` on a memory-constrained machine. The primary suite takes the most time because the checker hashes large arrays at every step.

```text
python -B SAF/extended/v3/correct/experiment.py primary
python -B SAF/extended/v3/correct/experiment.py diagnostic
python -B SAF/extended/v3/correct/experiment.py other
python -B SAF/extended/v3/correct/experiment.py stress
python -B SAF/extended/v3/correct/audit.py before
python -B SAF/extended/v3/correct/audit.py after
python -B SAF/extended/v3/correct/audit.py before --module fresh
python -B SAF/extended/v3/correct/audit.py after --module fresh
python -B SAF/extended/v3/correct/verify.py
```

## What each experiment checks

All experiments start one receiver per method, implementation and seed. The seeds are 0 through 4. Each receiver uses the same random source for a given seed and step. Each implementation generates arguments from its own client state, so earlier errors can affect later arguments. A separate reference runs the original local method. A step passes only when its return and logical state agree with this reference. The logical state overlays the worker's pending writes on a copy of the client. The final check hashes the physical client after the last reply and closing transfer. These correlated steps describe the replay, with five independent seed sessions per method.

- `primary` runs ten constructed applications for 30 steps per seed. All three configurations match on 1,500 steps and 50 final clients. The original and revised versions both charge 569,589,444 bytes, compared with 743,589,804 for the eager reply. All savings come from OnlineLearner. TileEnhancer pays 18,080 extra bytes for descriptors when closing disjoint tiles. The other eight are unchanged.
- `diagnostic` runs the twelve original array methods and a write-before-branch probe for 20 steps per seed. A separate NumPy observer checks its return and digest against plain execution on the reference before comparing implementations. The archived implementation passes 1,046 of 1,300 steps. The direct guard plus eager write-back and the revised implementation each pass all 1,300. The two original failure modes are isolated by disabling the local field analysis and partial merging separately.
- `other` checks the remaining three dictionary and nested object methods for 20 steps per seed. The original, eager and revised configurations each match on all 300 steps.
- `stress` uses ten author-written methods in `stress.py` with 40 steps per seed. They include mixed ownership within a block, disjoint dirty blocks, a moving boundary, a two-dimensional tile, a short last block, random local indexing, overwritten inputs, overlapping reads, a condition through an alias and a newly written subscript. The original matches 1,229 of 2,000 steps. The direct guard with eager replies matches 1,693. The revised implementation matches 2,000, including 400 steps sent through the conservative field path. Its 1,597,242 bytes exceed the eager variant's 1,226,506. The eager variant has 307 incorrect results.
- `reviewset` covers twelve counterexamples written after saving `region_before.py`. We revised the algorithm using these results. Before revision, 512 of 1,200 steps and 50 of 60 final clients matched. After revision all matched, with 500 planned steps, 100 field covers, 300 whole receivers and 300 local executions. Passing a view of receiver state as an argument can change the argument during execution. The audit snapshots the local arguments before the reference call for this comparison.
- `fresh` uses ten two-dimensional methods written after freezing `region.py` at source hash prefix `93db9003cf73`. The saved build matched 700 of 1,000 steps and 45 of 50 final clients. The frozen build matched all 1,000 steps and 50 final clients, with 500 planned steps, 200 field covers, 100 whole receivers and 200 local executions. This set did not drive further changes. The same team designed both sets.

Across these six suites, the revised build ran 5,600 normal plans, 800 conservative field covers, 400 whole-object transfers and 500 local steps. All 6,800 worker executions matched the reference, as did the 500 local steps. The 290 closing checks include 50 local sessions. Reporting the two types separately prevents local fallback from appearing as a communication gain.

## Variants and counters

`original` is the unchanged deferred implementation. `v2_guard` adds a guard on direct writes to fields used in conditions. `v2_eager` adds eager write-back to that guard. `v3` is the revised implementation in `region.py`. The remaining variants change one aspect of the latter.

- `no_merge` skips an array as soon as any element has pending writes.
- `no_local` restores the archived local field summary, which misses the explicit forwarding wrapper.
- `no_guard` bypasses the conflict check.
- `field_local` recognizes the forwarding wrapper but makes each locally used field visible as a whole.
- `no_order` ignores overwrites at the start of a method.
- `object_guard` sends the whole receiver for a detected conflict.

Each run produces a per-step CSV, a summary CSV and a JSON record with source hashes and environment information. The `ALL` summary is a sum. The `ORIGINAL12` row excludes the branch probe. The following fields distinguish correctness from cost.

- `args_ok`, `return_ok` and `logical_ok` are per-step indicators. `both_ok` requires the last two. `final_ok` has a value only on the closing step. Digest equality checks flattened paths and values, including array dtype, shape and bytes. It does not compare alias graphs.
- `up` includes the arguments. `reply` includes the result. `finish` records the closing transfer. When present, `down` equals `reply + finish`. The two-way total is `up + reply + finish`. The counters use the in-process mirror, pickle protocol 5, metadata and eight-byte run descriptors. They exclude TCP headers, elapsed time and the CPU and memory cost of masks. They are unsuitable for inferring wire latency.
- `routed` identifies a conservative route. `whole_object` identifies the subset using whole-object transfer. `fallback` also includes runtime recovery. `faults` counts errors caught by the original mirror. The two audit drivers report the route and reason explicitly. A local step has zero transport cost and is excluded from offloading comparisons.
- `deferred` records pending ownership before closing. `partial_merges` counts array upload decisions involving a partial owner. `mixed_blocks` counts stale blocks with both worker-owned and transferable cells. `kill_units` counts the elements of recognized leading overwrites when input demand is present. `partial_pulls` counts fields with a nonempty write-back mask for the next local step, including masks widened to the whole field. `pulled_bytes` includes their run descriptors. No counter is a wall-clock measurement.

## Supported cases and limitations

The model uses deterministic serial calls, one local step per call starting at zero, stable array layouts and no concurrent writers. The next local slice can be computed for direct integer and slice expressions over the step number. Reassigning that number or using an unresolved selector forces visibility of the relevant field. The analysis of local forwarding recognizes an explicit unbound method on a class in the receiver's method resolution order.

In a stale block, the revised upload preserves pending worker cells and skips cells overwritten by unconditional initial direct assignments from a literal or a separate argument. It transfers the remaining cells in contiguous runs. Dependency propagation checks condition inputs, subscripts and iteration sources against potential writes. A closed body that references fields explicitly and uses only supported scalar calls can conservatively treat each referenced field as read and written. A receiver escape, a receiver call or an unsupported conflict can trigger whole-object serialization.

The array overlap check inspects direct array fields and array arguments in ordinary tuple, list and dictionary-value containers. Repeated references to one array object use a whole-object round trip. Potential overlap between distinct views or between state and arguments requires local execution because serialization can lose shared storage. Noncontiguous direct state arrays and object-dtype arrays also stay local. A downgrade lasts to the end of the session.

These rules cover the tested patterns. They do not resolve arbitrary nested aliases, reflective calls, dynamic dispatch, custom descriptors, concurrency, impure external code or network failures. The implementation rejects a mirror fault with outstanding deferred writes. The checker tests values and state at the recorded observation points. General Python equivalence and end-to-end performance require other evidence.
