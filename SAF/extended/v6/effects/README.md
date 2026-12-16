# Checking helper mutations on a persistent worker

## Reproduce the checks

From the extracted archive, change to `SAF/extended/v6/effects`. Run this command before any regeneration of the library traces.

~~~text
python -B verify.py
~~~

The offline verifier uses only Python's standard library. It reads the prior records under `../../v4/scope`, checks inputs, base events and changed paths on the original 640 calls, then rebuilds the client from the recorded patches. It checks the independent reference image, result, client and worker digests and closing image. It also compares the guard traces, the old direct-argument census and the new syntax categories. It regenerates `by_seed.csv`, `summary.csv` and `screen_summary.csv`. The regeneration scripts below replace their outputs, so run them in a working copy.

To execute the methods, use Python 3.12.4 with the pinned releases in `../../v3/openapps/requirements.txt`. The primary packages are NumPy 1.26.4, SciPy 1.13.1, NetworkX 3.4.2, NLTK 3.8.1 and Matplotlib 3.8.4. The census also checks hashes across the original 13 installed packages. The run needs loopback TCP, the archived UCI Bike Sharing file, and a writable cache directory for Matplotlib. No dataset download is necessary. Leave Python assertions enabled. The optional environment variable `SAF_EFFECT_CPUS` takes a comma-separated list of logical processor numbers and requires psutil. We used `4,5` for the execution and screening scripts. These checks do not report timing.

~~~text
python -B screen.py
python -B study.py
python -B guards.py
python -B verify.py
~~~

## What changed in the analyzer

The archived compiler in `../../../footprint.py` remains unchanged so that the base comparison is reproducible. The extension in `summary.py` subclasses its Analyzer. The supported transport entry is `compile_guarded(fn)` followed by `plan(obj,args)`. The adapter admits five reviewed, source-pinned methods. Their source digests, argument checks and receiver contracts are in `profiles.py`. A new method requires its own reviewed contract. The syntax scan alone cannot grant admission.

The extension resolves helper bindings in the defining function and checks them again before running the plan. It follows simple single-assignment aliases. For supported Python forwarding helpers it substitutes the actual field for each formal parameter, checks local aliases and recursively collects nested effects. It rejects cycles, chains deeper than eight wrappers and unresolved expressions. The two-wrapper experiment is a separate fixture. None of the five library methods requires that extra wrapper chain.

For an exact list, a heap push may read and change the entire first argument. Advancing an exact integer counter reads and writes its state. Looking up a scalar in an exact integer dictionary or taking its length does not mutate the dictionary. The existing recorder handles the set insertion in the path buffer. The new pass takes the union of nested effects and adds read-write records inside the enclosing plan branch. Repeated paths are deduplicated before transport. The generated plan never pushes or advances the original object. The compiler refuses an effectful call that would itself execute during plan evaluation or whose recording site it cannot establish.

An unknown source, changed callee, unsupported type, possible escape or unrecognized helper triggers a local route. The client must hold a current copy before switching to local execution. The worker's copy then becomes invalid. The next accepted call initializes a fresh worker image from the client. A refusal receives no credit as a successful remote prediction.

## Why the restricted write-back rule works

The argument assumes serial normal completion, deterministic library code and matching runtimes, stable trusted class definitions and bindings, no external writers, and no externally observed identity or alias of a mutable field. Distinct owned fields cannot share mutable storage. The tested arguments contain only scalar values or immutable pairs of integers. The profile checks the concrete receiver, field shapes, mutable-field identities and argument types. External alias freedom and the absence of concurrent changes remain assumptions. Checking complete containers can be expensive. A receiver must have an ordinary dictionary with exact string keys. All four disjoint-set maps must have the same keys. Every counter starts each admitted step at an exact nonnegative integer strictly below sys.maxsize minus one and advances by at most one. The guard rejects failures to inspect the counter state and integers wider than 2,048 bits. The test assumes JSON-encodable inputs, sufficient memory, frames under 1 MiB and successful delivery.

Let the worker and client start a step with the same abstract state. For the five reviewed sources the plan evaluates the branch predicates that choose the affected fields using that state and the same arguments. For the disjoint set, ignoring an early return merely adds possible writes. For each helper expression, a native summary covers its direct effects. Substitution transfers a summary from a non-escaping wrapper parameter to the bound field. Taking the union over nested calls covers each location that any one of those calls changes. The summary records a write without running a mutator. This reasoning requires that prior writes cannot invalidate a later branch or index used by the plan.

For the heap, a rejected priority change touches no stored value. A successful insertion changes the dictionary entry at the key, advances the counter once and updates the heap list. The ordinary plan already records the dictionary entry. The two new records cover the entire counter and list, including any reordering. The path buffer also inserts the path into its set. The axes stack changes the counter and one mapping entry only when the key is new. The distribution changes one array element at its dictionary-derived index. The disjoint set adds four entries and increments the component count on a fresh key.

Write back the final values at all predicted locations. Each covered location now equals its worker counterpart. Every other location is unchanged by the write-coverage premise, so its pre-call client value still agrees. The return comes from the original method on the worker. Induction over calls gives equality of the abstract states and returns, including the last step. A local step starts the induction again at the next full initialization. This proof is conditional on the stated contracts. It leaves open helper behavior outside the summaries, arbitrary Python aliasing, incomplete input selection, deferred ownership, exceptions and concurrent execution.

## What the records establish

The original three methods use the same five seeds 11, 23, 37, 53 and 71 and 32 UCI Bike Sharing rows per seed as the V4 diagnostic. NLTK uses two calls per row. We selected two more unmodified methods after inspecting similar call sites outside the original 332 candidates. The NetworkX path buffer receives a trip count as cost and the pair of adjacent hours as an immutable path. Matplotlib's internal axes stack receives integer handles derived from the hour. These are targeted method probes with controlled arguments. They do not exercise real plots or end-to-end graph applications.

| Method | Calls | Calls with changes | Original missed calls | Repaired missed calls | Repaired calls with extra predicted paths |
|---|---:|---:|---:|---:|---:|
| BinaryHeap.insert | 160 | 141 | 141 | 0 | 0 |
| DisjointSet.add | 160 | 90 | 0 | 0 | 70 |
| MutableProbDist.update | 320 | 320 | 0 | 0 | 0 |
| PathBuffer.push | 160 | 90 | 90 | 0 | 0 |
| _AxesStack.add | 160 | 90 | 90 | 0 | 0 |

Each of the 25 sessions opened with a complete logical receiver. Subsequent requests sent arguments and predicted write paths. The persistent worker returned the method result, a patch and an audit digest. The client applied only the patch. A separate local reference ran from the same initial state. The closing full image was compared after all calls and never used to correct an omission. All 960 calls were admitted. The test isolates write-back. It cannot establish selective read coverage or a speedup.

The logical image preserves dictionary insertion order, array values, heap order, sets of integer pairs and the next integer of a unit-step counter. Lists, sets and counters are whole fields. Maps and probability arrays use individual entries. Original misses and summary omissions are calculated one step at a time from the true prestate. Removing either new heap effect from the recorded write sets causes 141 missed calls in BinaryHeap and 90 in PathBuffer. Removing the counter effect also causes 90 misses in the axes stack. These are projections of the logs. The repaired client alone is carried across the uninterrupted TCP session.

The separate guard experiment checks 15 initial rejections and a test-only two-layer forwarding helper. A subsequent review exposed two missing preconditions. An incomplete disjoint set could return without initializing predicted keys. A counter at a machine-integer boundary could fail during state inspection. We added 15 refusal checks covering inconsistent maps, receiver mapping and name subclasses, counter values, step sizes, integer encoding limits and a native binding replaced before compilation. Both processes verify native bindings for the registered methods. One additional positive boundary case accepts a final safe increment and then refuses a second call. The five methods' execution records were unchanged after the guards were strengthened. The wrapper fixture uses 160 local calls across seeds 101, 103, 107, 109 and 113. Five separate 32-step TCP sessions use the same new seeds. On step 16, the heap receives the integer 1 where the contract requires an exact Boolean. The original implementation accepts this input. A fresh key guarantees a local change. The test confirms that the old worker is stale, rejects its reuse and sends a full current image before step 17. Across those sessions the local path ran five times and the remote path 155 times. The records verify the result and full logical state at each step.

## Reading the 332-candidate sensitivity check

We replayed the previous direct-argument exclusion on the same source hashes. It excluded 51 of 332 definitions. If the screen gives a second look to calls shaped like len, next and heappush with a direct field, 16 of those 51 pass this syntax check. That leaves 297 instead of 281. This count ignores other calls. Looking at all explicit calls in the immediate body and also recognizing simple get, add, tuple and math.log forms leaves 104 definitions without an unrecognized call form. Of those, 95 have no explicit calls at all. Five of the 51 original exclusions pass the broader check. A matching name cannot establish dynamic binding or runtime types. Implicit operations can also invoke user code. None of these counts measures the number of safe or faster methods. Only the three original methods in the table were exercised under contracts from the 332 candidates.

## Data files

- `sessions.json` stores the five methods' initial images, calls, events, patches, results, digests, reference poststates and closing images. `plans.json` contains both versions of the plans and the pinned method digests.
- `guards.json` records refusal reasons, the synthetic forwarding test and the five separate sessions with one local call each.
- `screen.csv` records each method identity and explicit call forms. `screen_summary.csv` separates direct, extended and previously rejected candidates.
- `by_seed.csv` and `summary.csv` count missing paths and affected calls separately. The omission columns remove only the candidate summary's newly added writes.
