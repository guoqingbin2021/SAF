# Mixed-key reconstruction for SciPy DisjointSet.add

## What this check measures

The original guard in `../effects` admits exact Python integers on the disjoint-set path. It declined all 2,187 entries observed in the selected SciPy module in `../reach`. We inspected those argument types before designing this additional adapter. This is a post hoc test on the same suite. It changes admission for one reviewed method and leaves the original compiler, static screens and five-method adapter intact.

We ran the unchanged SciPy 1.13.1 module `cluster/tests/test_disjoint_set.py` using CPython 3.12.4, NumPy 1.26.4 and pytest 9.1.1. A fresh interpreter sets Python's hash seed, Python's random seed and NumPy's random seed to 11, 23, 37, 53 or 71. The module creates its own seeded random generators. All five runs produced the same sequence of calls, arguments and states. There are 2,187 entries per run, 1,025 distinct encoded arguments, and 1,125 distinct pairs of prestate and encoded argument. These runs provide a repeatability check, with no claim of independent input samples.

All 21 tests passed on each run. The original guard declined all 2,187 calls again. The typed adapter accepted all of them. The original return, the serial worker replay and the reconstructed client agreed at every step. Each return was None. The following counts describe a single run.

| Exact argument type | Calls | Insertions | Existing keys |
|---|---:|---:|---:|
| NumPy int32 | 191 | 175 | 16 |
| NumPy float64 | 136 | 126 | 10 |
| str | 146 | 137 | 9 |
| NoneType | 12 | 11 | 1 |
| tuple | 1,702 | 1,628 | 74 |
| Total | 2,187 | 2,077 | 110 |

## Guard and representation

The added path calls the same Effects implementation and verifies the pinned DisjointSet.add source, code identity, class binding and built-in len. It requires exactly the same generated plan as the restricted adapter. The four dictionary entries indexed by the argument and the component count form the five candidate writes. The typed encoder checks that all five locations appear before emitting a single row patch. The representation is specific to the reviewed source and cannot authorize an arbitrary method.

The adapter requires an exact receiver, an ordinary instance dictionary with the expected field names only, and four distinct exact dictionaries. All four must contain the same key representatives in the same insertion order. Index values must be exact integers giving their positions. Sizes and the component count are bounded integers. Each parent and neighbor value must refer to an actual stored representative. An alias among the four mutable maps fails admission. As in the original effects experiment, the model assumes serial normal completion, unchanged trusted bindings, sufficient memory, no external writers and no external observation of object identity. The abstraction includes order within each dictionary and the key type and representation. It excludes alias identity between independent immutable scalar values.

Keys can be None, an exact Python string of at most 1,024 UTF-8 bytes, an exact Python int or float, a NumPy int32 or float64 scalar, or an exact pair of two such scalars. Strings must encode strictly. Numeric values must be finite with absolute value at most 2^53 minus one. This keeps integer values in the range that binary64 represents exactly when comparing mixed numeric keys. Subclasses, booleans, nested tuples and unrecognized types are declined. The new path limits the prestate to fewer than 4,096 rows and checks the 1 MiB frame bound with room for the new row. It is a separate restricted path, so the previous guard's larger Python integer domain is unchanged.

Type tags distinguish Python and NumPy scalars. Float values retain their binary64 bits, including the sign of zero. The ordered row image stores each key once and records its size, parent position, neighbor position and index. Decoding creates the representative once and uses it in all four dictionaries. The sender reads the row at the stored index, preserving the first representative even if an equal query has a different type. The receiver looks up that representative and keeps its position. Fresh entries append one row. The patch also carries the final component count. Thus an equal key returns immediately and rewriting its unchanged row preserves the original type and order. A fresh key appends the same five changes as the source method. This argument assumes the admitted type domain and complete starting image. It makes no claim about general Python equality or externally visible object identity.

## Trace collection and reconstruction

The collector registers local CPython PY_START and PY_RETURN events for the original method during the pytest call phase only. At entry both guards see the actual receiver and argument. The new plan validates the write locations and captures an independent encoded prestate and argument. At return the collector restores a separate worker from the prestate, decodes the argument, runs the original library method on that worker, and applies the encoded row patch to a separate client. It compares the complete ordered binary images with the real poststate. The local test call always executes unchanged. Both copies run serially on one host without a network connection. We measured no transfer savings or latency.

Each call starts from the live prestate. Lookups and merges may modify the receiver between additions. To limit trace size, each record stores a full reset image only when the prestate differs from the preceding poststate, including at the beginning. There are 23 reset records per run. The next prestate can therefore be independently reconstructed from a reset or the previous result. The byte-level oracle in `verify.py` uses an independent decoder. It compares scalar values by their numeric or string meaning while retaining the exact bytes for each first representative. It rebuilds the expected row, verifies the returned patch and checks all prestate, reference, worker and client hashes. It also compares the original reach trace's test name, argument type and decision at each position. The earlier trace recorded types and decisions only. The new collector records actual values and applies both guards to the same live calls.

There are 39 additional calls in eight small fixtures. They cover 1 and 1.0 in different scalar types, signed zeros in both orders, equal pair keys, None and strings, the accepted numeric limits and additions following a merge and lookup. A further 25 guard cases check refusals, including NaNs, infinities, out-of-range values, user subclasses, unsupported shapes, a custom dictionary, mutable aliasing, missing keys, inconsistent representatives and the row limit. The offline check verifies the recorded outcomes. Rerun the collector to execute these guard tests.

## Reproduction

From `SAF/extended/v6/typed`, run the following command with Python assertions enabled. It uses only the standard library and the archived effects and reach files. Preserve the original source bytes for the digest checks.

~~~powershell
python -B verify.py
~~~

To regenerate the traces in a working copy, use the same versions and dependencies as the reach study. As in that study, disable the SciPy package conftest, third-party pytest plugin autoload and the pytest cache. The collector sets those options itself. The optional environment variable below selects five available logical processors and requires psutil. Omit it to let the OS choose.

~~~powershell
$env:SAF_TYPED_CPUS='20,22,24,26,28'
python -B collect.py
python -B verify.py
~~~

The collector writes one JSON trace per run plus `boundary.json`. The verifier regenerates `summary.csv` and `kinds.csv`. The five files each describe the same upstream workload and should never be pooled as distinct test cases.
