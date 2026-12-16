# Reach of the two source screens in installed package tests

## Question and scope

A static screen weights all eligible definitions equally. A library test can enter a few methods thousands of times and leave most methods untouched. This check counts both definitions and entries during the test body. The test selection in `design.md` was fixed after inspecting test sources for dependencies and file operations and before running them. Selection deliberately includes two libraries with previously examined updates. No production usage or speed benefit can be inferred from this sample.

We used installed, unchanged NetworkX 3.4.2 tests for utilities, graph classes and shortest paths and SciPy 1.13.1 tests for disjoint sets. We excluded NetworkX utility modules that exercise file writing, backends or configuration. The installed NLTK distribution lacked a standalone probability test module in the search. This study did not exercise an NLTK-specific suite. The file list and test hashes are in `test_files.csv`. It contains 27 test modules and the NetworkX test configuration.

## Counts

All 1,594 NetworkX and 21 SciPy test items passed on each of five runs. There were 1,395 items that entered an eligible method and 771 items that entered at least one definition on the expanded screen. This includes calls made inside other library functions.

| Test group | Items | Distinct eligible methods entered | Direct candidates entered | Expanded candidates entered | Entries into eligible methods | Entries into expanded candidates |
|---|---:|---:|---:|---:|---:|---:|
| NetworkX utilities | 91 | 29 | 3 | 6 | 1,964 | 657 |
| NetworkX classes | 1,368 | 104 | 26 | 26 | 37,108 to 37,246 | 15,684 to 15,804 |
| NetworkX shortest paths | 135 | 31 | 5 | 5 | 5,582 | 1,895 |
| NetworkX combined | 1,594 | 120 | 27 | 30 | 44,654 to 44,792 | 18,236 to 18,356 |
| SciPy disjoint sets | 21 | 7 | 5 | 5 | 72,866 | 71,149 |
| All groups | 1,615 | 127 | 32 | 35 | 117,520 to 117,658 | 89,385 to 89,505 |

The 13-package census has 10,627 eligible definitions. Of these, 262 come from NetworkX and 619 from SciPy. The selected tests entered 120 and seven respectively. Across all runs the union reached 32 of the original 282 candidates and 35 of the expanded 332 candidates. The same 35 account for 27.56% of the 127 reached definitions.

Per run the expanded screen accounted for 40.84% to 40.98% of eligible entries in NetworkX and 97.64% in SciPy. The pooled share of 76.06% to 76.07% is sensitive to the suite mix. SciPy's DisjointSet.__getitem__ alone accounts for 60,193 entries in every run. A method entry is neither a possible decision to offload nor a measure of its computational cost. Nested calls are counted and results from the five runs are not independent samples of production behavior.

## Checks on the three previously analyzed updates

During a call to one of the three methods, we applied the restricted contract from `../effects`. The unmodified method always ran within its local test, including rejected cases. For each approved call we recorded the base and repaired write sets, let the original code finish, and used each write set to reconstruct its poststate on a separate copy starting from the true prestate. This is a local, per-call check. The persistent client experiment is separate.

- BinaryHeap.insert ran 562 times per run. The guard accepted 549. Of these, 349 changed the logical state. The original plan missed all 349 changes and the revised plan reconstructed all 549 states. The guard declined 13 calls. In six of those cases the arguments had exact integer and Boolean types, but the receiver still held incompatible values.
- DisjointSet.add ran 2,187 times per run. The guard declined every one of these calls. The arguments were 1,702 tuples, 191 NumPy int32 values, 146 strings, 136 NumPy float64 values and 12 None values. None was an exact Python integer.
- MutableProbDist.update had no calls in these suites. The two zero counts for missed changes in the last two cases have no admitted observations behind them.

## Recheck the records

Use a fresh extraction of the archive. From this directory run the following command with assertions enabled.

~~~text
python -B verify.py
~~~

The verifier uses the standard library. It reads `trace_*.json`, joins the observations to the original V4 census, validates test status and method counts, then writes four tables. The original definition number in `methods.csv` is zero-based after the CSV header. It is also the key in each per-test event map. The table preserves all 10,627 rows, including zero counts. `counts.csv` gives totals for each seed and test group. `shadow.csv` gives admission and reconstruction results. The raw traces retain test items and per-call decisions. The verifier checks those recorded decisions and cannot independently execute the source from the trace alone.

## Run the package tests again

Use CPython 3.12.4, pytest 9.1.1 and the pinned package releases in `../../v3/openapps/requirements.txt`. The script uses the existing V4 source manifest and V6 guard code. The recorded run used one logical processor, selected by setting the optional environment variable `SAF_REACH_CPUS` to 4 with psutil installed. The command replaces the raw traces.

~~~text
python -B collect.py
python -B verify.py
~~~

Each run starts a fresh interpreter with a Python hash seed and Python and NumPy random seeds of 11, 23, 37, 53 or 71. The tests keep their own internal seeds and any unseeded generators. Counts can therefore vary slightly. Third-party pytest plugin autoload and the pytest cache are disabled. NetworkX loads its normal package conftest. SciPy's global conftest imports Hypothesis, unavailable on the study host. We used the standalone disjoint-set module with pytest's built-in parametrization and disabled SciPy conftest loading.

An initial instrumentation attempt blocked NumPy's optional local CPU-feature query when it imported numpy.testing. Six NetworkX tests failed at that import. We moved the import to initialization before the test-only subprocess block and reran the entire selection. No tests were removed for this reason. The five recorded runs use the corrected initialization.

We observe CPython PY_START events only during pytest's call phase. Setup, teardown, collection and generator resumes are excluded. The lookup checks package source paths and SHA-256 digests, qualified defining class and method names, and the first executable source line, accounting for decorators. The method number therefore follows the defining class even for an inherited method. A decorator that never enters the original body, a C implementation or a dynamically generated wrapper without a matching source position does not count as an observed definition. This procedure measures entry to selected Python bodies and does not imply statement coverage, a safe transfer plan or a faster implementation.
